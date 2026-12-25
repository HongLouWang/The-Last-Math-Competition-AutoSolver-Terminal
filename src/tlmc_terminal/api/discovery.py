"""Smart IP:Port (80/443 & HTTP/HTTPS) endpoint candidate generation and /healthz pre-flight probing."""

from __future__ import annotations

import asyncio
import ssl
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx

from tlmc_terminal.api.tls import (
    PeerCertInfo,
    TlsPinMismatchError,
    TlsPolicy,
    build_httpx_transport,
    fetch_unverified_peer_cert,
)
from tlmc_terminal.types import HealthPayload

EXPECTED_SERVICE_NAME = "tlmc-autoresolver-dashboard-server"


@dataclass(frozen=True)
class TlsUntrustedCertChallenge:
    """Returned when an HTTPS probe encounters an untrusted or rotated certificate."""

    candidate_url: str
    cert_info: PeerCertInfo
    remaining_candidates: list[str]
    is_pin_mismatch: bool = False
    previous_pin_sha256: str | None = None


@dataclass
class ProbeOutcome:
    """Result of unauthenticated /healthz endpoint discovery."""

    resolved_base_url: str | None = None
    health: HealthPayload | None = None
    tls_challenge: TlsUntrustedCertChallenge | None = None
    attempt_errors: list[tuple[str, str]] = field(default_factory=list)


def _format_host(hostname: str) -> str:
    if ":" in hostname and not hostname.startswith("["):
        return f"[{hostname}]"
    return hostname


def canonicalize_base_url(url: str) -> str:
    """Normalize scheme, host, default ports (80/443), and trailing slashes."""
    parsed = urlsplit(url.strip())
    scheme = parsed.scheme.lower()
    hostname = parsed.hostname or ""
    if not scheme or not hostname:
        return url.strip().rstrip("/")
    host_fmt = _format_host(hostname)
    port = parsed.port
    if (scheme == "https" and port in (None, 443)) or (scheme == "http" and port in (None, 80)):
        netloc = host_fmt
    else:
        netloc = f"{host_fmt}:{port}"
    path = parsed.path.rstrip("/")
    return f"{scheme}://{netloc}{path}"


def build_probe_candidates(raw_input: str) -> list[str]:
    """Generate ordered candidate base URLs supporting bare IP, IP:Port, IPv6, and explicit URLs."""
    text = raw_input.strip()
    if not text:
        return []

    has_scheme = "://" in text
    parsed = urlsplit(text if has_scheme else f"//{text}")
    hostname = parsed.hostname
    if not hostname:
        return []

    host_fmt = _format_host(hostname)
    port = parsed.port
    path = parsed.path.rstrip("/")

    def _mk(scheme: str, p: int | None) -> str:
        if (scheme == "https" and p in (None, 443)) or (scheme == "http" and p in (None, 80)):
            return f"{scheme}://{host_fmt}{path}"
        return f"{scheme}://{host_fmt}:{p}{path}"

    raw_candidates: list[str] = []
    if has_scheme:
        scheme = parsed.scheme.lower()
        if scheme not in ("http", "https"):
            return []
        raw_candidates.append(_mk(scheme, port))
    elif port is not None:
        if port == 443:
            raw_candidates.extend([_mk("https", 443), _mk("http", 443)])
        elif port == 80:
            raw_candidates.extend([_mk("http", 80), _mk("https", 80)])
        else:
            raw_candidates.extend([_mk("https", port), _mk("http", port)])
    else:
        raw_candidates.extend(
            [
                _mk("https", 443),
                _mk("http", 80),
                _mk("https", 80),
                _mk("http", 443),
            ]
        )

    deduped: list[str] = []
    seen: set[str] = set()
    for c in raw_candidates:
        canon = canonicalize_base_url(c)
        if canon not in seen:
            seen.add(canon)
            deduped.append(canon)
    return deduped


def _extract_ssl_error(exc: BaseException) -> tuple[bool, bool]:
    """Return (is_cert_verification_error, is_pin_mismatch) walking exception chains."""
    cur: BaseException | None = exc
    visited: set[int] = set()
    while cur is not None and id(cur) not in visited:
        visited.add(id(cur))
        if isinstance(cur, TlsPinMismatchError):
            return True, True
        if isinstance(cur, ssl.SSLCertVerificationError):
            return True, False
        msg = str(cur).lower()
        if any(
            marker in msg
            for marker in (
                "certificate_verify_failed",
                "certificate verify failed",
                "self-signed certificate",
                "self signed certificate",
            )
        ):
            return True, False
        cur = cur.__cause__ or cur.__context__
    return False, False


def _is_tlmc_healthz_payload(data: object) -> bool:
    if not isinstance(data, dict):
        return False
    if data.get("service") == EXPECTED_SERVICE_NAME:
        return True
    return isinstance(data.get("status"), str) and isinstance(data.get("timestamp_utc"), str)


async def probe_candidates(
    candidates: list[str],
    *,
    tls_policy: TlsPolicy | None = None,
    timeout_s: float = 3.0,
    transport_factory: Callable[[TlsPolicy], httpx.AsyncBaseTransport] | None = None,
) -> ProbeOutcome:
    """Probe ordered candidate base URLs using unauthenticated GET /healthz only."""
    policy = tls_policy or TlsPolicy()
    outcome = ProbeOutcome()
    timeout = httpx.Timeout(timeout_s, connect=timeout_s)

    for idx, candidate in enumerate(candidates):
        url = f"{candidate}/healthz"
        transport = transport_factory(policy) if transport_factory is not None else build_httpx_transport(policy)
        try:
            async with httpx.AsyncClient(transport=transport, timeout=timeout, follow_redirects=False) as client:
                resp = await client.get(url, headers={"Accept": "application/json"})
        except Exception as exc:
            is_cert_err, is_pin_mismatch = _extract_ssl_error(exc)
            if is_cert_err and candidate.startswith("https://"):
                parsed = urlsplit(candidate)
                host = parsed.hostname or ""
                port = parsed.port or 443
                try:
                    cert_info = await asyncio.to_thread(fetch_unverified_peer_cert, host, port, timeout_s)
                except Exception:
                    cert_info = PeerCertInfo(sha256_hex="", subject=f"host={host}", issuer="Unverified")
                outcome.tls_challenge = TlsUntrustedCertChallenge(
                    candidate_url=candidate,
                    cert_info=cert_info,
                    remaining_candidates=candidates[idx + 1 :],
                    is_pin_mismatch=is_pin_mismatch,
                    previous_pin_sha256=policy.pin_sha256 if is_pin_mismatch else None,
                )
                return outcome
            outcome.attempt_errors.append((candidate, str(exc)))
            continue

        if resp.status_code in (200, 503):
            try:
                payload = resp.json()
            except ValueError:
                outcome.attempt_errors.append((candidate, f"HTTP {resp.status_code} non-JSON response"))
                continue
            if _is_tlmc_healthz_payload(payload):
                outcome.resolved_base_url = candidate
                outcome.health = payload  # type: ignore[assignment]
                return outcome
            outcome.attempt_errors.append((candidate, "JSON /healthz does not match TLMC Dashboard Server"))
        else:
            outcome.attempt_errors.append((candidate, f"HTTP {resp.status_code}"))

    return outcome


async def discover_endpoint(
    raw_input: str,
    *,
    tls_policy: TlsPolicy | None = None,
    timeout_s: float = 3.0,
    transport_factory: Callable[[TlsPolicy], httpx.AsyncBaseTransport] | None = None,
) -> ProbeOutcome:
    """Parse raw user input and probe ordered HTTP/HTTPS 80/443 candidates via /healthz."""
    candidates = build_probe_candidates(raw_input)
    if not candidates:
        return ProbeOutcome(attempt_errors=[(raw_input, "Invalid server address")])
    return await probe_candidates(
        candidates,
        tls_policy=tls_policy,
        timeout_s=timeout_s,
        transport_factory=transport_factory,
    )
