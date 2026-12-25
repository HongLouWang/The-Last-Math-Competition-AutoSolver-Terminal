"""Deterministic OS keyring backend binding with safe headless memory fallback.

Native OS mapping:
- macOS (`darwin`): macOS Keychain (`keyring.backends.macOS.Keyring`)
- Windows (`win32`): Windows Credential Manager (`keyring.backends.Windows.WinVaultKeyring`)
- Ubuntu/Linux (`linux`): GNOME Keyring / SecretService (`keyring.backends.SecretService.Keyring`)
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from typing import Any

from keyring.backend import KeyringBackend
from keyring.errors import KeyringError, PasswordDeleteError

SERVICE_NAME = "tlmc-autoresolver-terminal"
_PROBE_USERNAME = "__tlmc_terminal_probe__"


@dataclass(frozen=True)
class StoredSession:
    """Persisted Bearer session token and optional ISO-8601 expiration."""

    token: str
    expires_at: str | None = None


class EphemeralMemoryBackend(KeyringBackend):
    """Process-local in-memory backend used when native OS keyring is unavailable."""

    priority = 0

    def __init__(self) -> None:
        self._data: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        return self._data.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self._data[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        if (service, username) not in self._data:
            raise PasswordDeleteError("Password not found")
        del self._data[(service, username)]


def _normalize_url_key(base_url: str) -> str:
    return base_url.strip().rstrip("/")


def select_native_backend(platform_name: str | None = None) -> tuple[KeyringBackend, str]:
    """Instantiate the explicit native OS keyring backend for the given platform."""
    plat = (platform_name or sys.platform).lower()
    if plat == "darwin":
        from keyring.backends.macOS import Keyring as MacOSKeyring

        return MacOSKeyring(), "macOS Keychain"
    if plat.startswith("win"):
        from keyring.backends.Windows import WinVaultKeyring

        return WinVaultKeyring(), "Windows Credential Manager"
    if plat.startswith("linux"):
        from keyring.backends.SecretService import Keyring as SecretServiceKeyring

        return SecretServiceKeyring(), "GNOME Keyring / SecretService"
    return EphemeralMemoryBackend(), "Memory-Only Session (Unsupported OS)"


class CredentialStore:
    """High-level credential vault isolating session tokens and optional access keys per server."""

    def __init__(
        self,
        backend: KeyringBackend | None = None,
        *,
        backend_label: str = "",
        is_persistent: bool = True,
        service_name: str = SERVICE_NAME,
    ) -> None:
        self._service = service_name
        if backend is None:
            resolved = self.create_default(service_name=service_name)
            self._backend = resolved._backend
            self._backend_label = resolved._backend_label
            self._is_persistent = resolved._is_persistent
        else:
            self._backend = backend
            self._backend_label = backend_label or type(backend).__name__
            self._is_persistent = is_persistent

    @classmethod
    def from_backend_with_probe(
        cls,
        backend: KeyringBackend,
        label: str,
        *,
        service_name: str = SERVICE_NAME,
    ) -> CredentialStore:
        """Probe a candidate backend read-only and fall back to memory if unavailable."""
        if isinstance(backend, EphemeralMemoryBackend):
            return cls(
                backend=backend,
                backend_label=label,
                is_persistent=False,
                service_name=service_name,
            )
        try:
            backend.get_password(service_name, _PROBE_USERNAME)
            return cls(
                backend=backend,
                backend_label=label,
                is_persistent=True,
                service_name=service_name,
            )
        except Exception:
            return cls(
                backend=EphemeralMemoryBackend(),
                backend_label="Memory-Only Session (Keyring Unavailable)",
                is_persistent=False,
                service_name=service_name,
            )

    @classmethod
    def create_default(
        cls,
        *,
        platform_name: str | None = None,
        service_name: str = SERVICE_NAME,
    ) -> CredentialStore:
        """Create a CredentialStore bound to the host OS native vault with safe fallback."""
        try:
            backend, label = select_native_backend(platform_name)
        except Exception:
            return cls(
                backend=EphemeralMemoryBackend(),
                backend_label="Memory-Only Session (Keyring Unavailable)",
                is_persistent=False,
                service_name=service_name,
            )
        return cls.from_backend_with_probe(backend, label, service_name=service_name)

    @property
    def backend_label(self) -> str:
        return self._backend_label

    @property
    def is_persistent(self) -> bool:
        return self._is_persistent

    def _fallback_to_memory(self) -> None:
        if not isinstance(self._backend, EphemeralMemoryBackend):
            self._backend = EphemeralMemoryBackend()
            self._backend_label = "Memory-Only Session (Keyring Unavailable)"
            self._is_persistent = False

    def _get(self, username: str) -> str | None:
        try:
            return self._backend.get_password(self._service, username)
        except (KeyringError, Exception):
            self._fallback_to_memory()
            return self._backend.get_password(self._service, username)

    def _set(self, username: str, value: str) -> None:
        try:
            self._backend.set_password(self._service, username, value)
        except (KeyringError, Exception):
            self._fallback_to_memory()
            self._backend.set_password(self._service, username, value)

    def _delete(self, username: str) -> None:
        try:
            self._backend.delete_password(self._service, username)
        except PasswordDeleteError:
            return
        except (KeyringError, Exception):
            self._fallback_to_memory()
            try:
                self._backend.delete_password(self._service, username)
            except PasswordDeleteError:
                return

    @staticmethod
    def _session_user(base_url: str) -> str:
        return f"session::{_normalize_url_key(base_url)}"

    @staticmethod
    def _key_user(base_url: str) -> str:
        return f"access_key::{_normalize_url_key(base_url)}"

    def save_session(self, base_url: str, token: str, expires_at: str | None = None) -> None:
        payload: dict[str, Any] = {"token": token, "expires_at": expires_at}
        self._set(self._session_user(base_url), json.dumps(payload, separators=(",", ":")))

    def load_session(self, base_url: str) -> StoredSession | None:
        raw = self._get(self._session_user(base_url))
        if not raw:
            return None
        try:
            data = json.loads(raw)
            if isinstance(data, dict) and isinstance(data.get("token"), str) and data["token"]:
                exp = data.get("expires_at")
                return StoredSession(token=data["token"], expires_at=str(exp) if exp else None)
        except ValueError:
            return StoredSession(token=raw, expires_at=None)
        return None

    def clear_session(self, base_url: str) -> None:
        self._delete(self._session_user(base_url))

    def save_access_key(self, base_url: str, key: str) -> None:
        self._set(self._key_user(base_url), key)

    def load_access_key(self, base_url: str) -> str | None:
        val = self._get(self._key_user(base_url))
        return val if val else None

    def clear_access_key(self, base_url: str) -> None:
        self._delete(self._key_user(base_url))

    def purge_server(self, base_url: str) -> None:
        self.clear_session(base_url)
        self.clear_access_key(base_url)
