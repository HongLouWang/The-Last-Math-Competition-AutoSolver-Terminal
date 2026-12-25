"""Async Dashboard Server HTTP client with single-flight 401 auto-relogin and PDF streaming."""

from __future__ import annotations

import asyncio
import hashlib
import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

from tlmc_terminal.api.discovery import canonicalize_base_url
from tlmc_terminal.api.tls import TlsPolicy, build_httpx_transport
from tlmc_terminal.auth.keyring_store import CredentialStore, StoredSession
from tlmc_terminal.types import AuthSessionsPayload, HealthPayload


class ApiError(Exception):
    """Structured error returned by Dashboard Server or transport layer."""

    def __init__(
        self,
        status: int,
        code: str,
        detail: str = "",
        *,
        retry_after: int | None = None,
    ) -> None:
        self.status = status
        self.code = code
        self.detail = detail
        self.retry_after = retry_after
        super().__init__(detail or code)


def _parse_retry_after(resp: httpx.Response) -> int | None:
    raw = resp.headers.get("Retry-After")
    if not raw:
        return None
    try:
        return max(0, int(raw.strip()))
    except ValueError:
        return None


def _parse_api_error(resp: httpx.Response) -> ApiError:
    retry_after = _parse_retry_after(resp)
    try:
        data = resp.json()
        if isinstance(data, dict):
            code = str(data.get("error") or f"http_{resp.status_code}")
            detail = str(data.get("detail") or "")
            return ApiError(resp.status_code, code, detail, retry_after=retry_after)
    except ValueError:
        pass
    return ApiError(resp.status_code, f"http_{resp.status_code}", resp.reason_phrase or "", retry_after=retry_after)


class TlmcApiClient:
    """Connection-pooled async client for /healthz, /api/auth/*, and /api/v1/*."""

    def __init__(
        self,
        base_url: str,
        credential_store: CredentialStore,
        *,
        tls_policy: TlsPolicy | None = None,
        on_unauthorized: Callable[[], None] | None = None,
        timeout_s: float = 35.0,
        env_token: str | None = None,
        env_access_key: str | None = None,
    ) -> None:
        self.base_url = canonicalize_base_url(base_url)
        self._vault = credential_store
        self._tls_policy = tls_policy or TlsPolicy()
        self._on_unauthorized = on_unauthorized
        self._env_token = env_token
        self._env_access_key = env_access_key
        self._relogin_lock = asyncio.Lock()
        self._client = httpx.AsyncClient(
            transport=build_httpx_transport(self._tls_policy),
            timeout=httpx.Timeout(timeout_s, connect=10.0),
            follow_redirects=False,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    def _build_url(self, path: str) -> str:
        norm = path if path.startswith("/") else f"/{path}"
        return f"{self.base_url}{norm}"

    def _current_token(self) -> str | None:
        sess = self._vault.load_session(self.base_url)
        if sess is not None and sess.token:
            return sess.token
        return self._env_token

    def _remembered_access_key(self) -> str | None:
        stored = self._vault.load_access_key(self.base_url)
        if stored:
            return stored
        return self._env_access_key

    async def fetch_healthz(self) -> HealthPayload:
        try:
            resp = await self._client.get(self._build_url("/healthz"), headers={"Accept": "application/json"})
        except httpx.HTTPError as exc:
            raise ApiError(0, "network_error", str(exc)) from exc
        if resp.status_code not in (200, 503):
            raise _parse_api_error(resp)
        try:
            data = resp.json()
            if isinstance(data, dict):
                return data  # type: ignore[return-value]
        except ValueError as exc:
            raise ApiError(resp.status_code, "bad_json", str(exc)) from exc
        raise ApiError(resp.status_code, "bad_json", "Unexpected /healthz payload")

    async def login(self, key: str, *, remember_key: bool = False) -> StoredSession:
        try:
            resp = await self._client.post(
                self._build_url("/api/auth/login"),
                headers={"Content-Type": "application/json", "Accept": "application/json"},
                json={"key": key},
            )
        except httpx.HTTPError as exc:
            raise ApiError(0, "network_error", str(exc)) from exc
        if not resp.is_success:
            raise _parse_api_error(resp)
        data = resp.json()
        token = str(data["token"])
        expires_at = str(data["expires_at"]) if data.get("expires_at") else None
        self._vault.save_session(self.base_url, token, expires_at)
        if remember_key:
            self._vault.save_access_key(self.base_url, key)
        else:
            self._vault.clear_access_key(self.base_url)
        return StoredSession(token=token, expires_at=expires_at)

    async def logout(self, *, forget_key: bool = True) -> None:
        token = self._current_token()
        try:
            if token:
                await self._client.post(
                    self._build_url("/api/auth/logout"),
                    headers={"Authorization": f"Bearer {token}"},
                )
        except httpx.HTTPError:
            pass
        finally:
            self._vault.clear_session(self.base_url)
            if forget_key:
                self._vault.clear_access_key(self.base_url)

    async def check_session(self) -> bool:
        token = self._current_token()
        if not token:
            return False
        try:
            resp = await self._client.get(
                self._build_url("/api/auth/me"),
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            )
        except httpx.HTTPError as exc:
            raise ApiError(0, "network_error", str(exc)) from exc
        if resp.status_code == 401:
            self._vault.clear_session(self.base_url)
            return False
        return resp.is_success

    async def _try_single_flight_relogin(self, failed_token: str | None) -> bool:
        async with self._relogin_lock:
            current = self._current_token()
            if current and current != failed_token:
                return True
            key = self._remembered_access_key()
            if not key:
                return False
            try:
                await self.login(key, remember_key=self._vault.load_access_key(self.base_url) is not None)
                return True
            except ApiError:
                return False

    async def _authorized_request(
        self,
        method: str,
        full_path: str,
        *,
        body: dict[str, Any] | None = None,
        accept: str = "application/json",
    ) -> httpx.Response:
        for attempt in range(2):
            token = self._current_token()
            headers: dict[str, str] = {"Accept": accept}
            if token:
                headers["Authorization"] = f"Bearer {token}"
            kwargs: dict[str, Any] = {"headers": headers}
            if body is not None and method.upper() != "GET":
                headers["Content-Type"] = "application/json"
                kwargs["json"] = body
            try:
                resp = await self._client.request(method.upper(), self._build_url(full_path), **kwargs)
            except httpx.HTTPError as exc:
                raise ApiError(0, "network_error", str(exc)) from exc

            if resp.status_code == 401:
                if attempt == 0 and await self._try_single_flight_relogin(token):
                    continue
                self._vault.clear_session(self.base_url)
                if self._on_unauthorized is not None:
                    self._on_unauthorized()
                raise ApiError(401, "unauthorized", "Session expired")

            if not resp.is_success:
                raise _parse_api_error(resp)
            return resp
        raise ApiError(401, "unauthorized", "Session expired")

    async def api_json(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        clean = path.lstrip("/")
        resp = await self._authorized_request(method, f"/api/v1/{clean}", body=body)
        return resp.json()

    async def auth_json(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        clean = path.lstrip("/")
        resp = await self._authorized_request(method, f"/api/auth/{clean}", body=body)
        return resp.json()

    async def fetch_sessions(self) -> AuthSessionsPayload:
        return await self.auth_json("GET", "sessions")

    async def revoke_session(self, session_id: int) -> dict[str, Any]:
        return await self.auth_json("POST", f"sessions/{session_id}/revoke", {})

    async def revoke_other_sessions(self) -> dict[str, Any]:
        return await self.auth_json("POST", "sessions/revoke-others", {})

    async def download_task_pdf(
        self,
        task_id: str,
        dest_path: Path,
        *,
        source: str = "workspace",
    ) -> tuple[Path, int, str]:
        """Download report.pdf into dest_path atomically, returning (path, size_bytes, sha256_hex)."""
        from urllib.parse import quote

        full_path = f"/api/v1/tasks/{task_id}/artifacts/pdf?source={quote(source, safe='')}"
        resp = await self._authorized_request("GET", full_path, accept="application/pdf")
        data = resp.content
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".tlmc-pdf-", suffix=".tmp", dir=str(dest_path.parent))
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
                fh.flush()
            os.replace(tmp_name, dest_path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
        digest = hashlib.sha256(data).hexdigest()
        return dest_path, len(data), digest
