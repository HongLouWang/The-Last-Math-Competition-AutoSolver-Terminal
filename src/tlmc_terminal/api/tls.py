"""TOFU SHA-256 leaf certificate pinning and custom CA TLS transport for httpx."""

from __future__ import annotations

import hashlib
import hmac
import socket
import ssl
from dataclasses import dataclass
from typing import Any

import certifi
import httpcore
import httpx

from tlmc_terminal.types import TlsMode


@dataclass(frozen=True)
class PeerCertInfo:
    """Human-readable X.509 leaf certificate metadata and SHA-256 digest."""

    sha256_hex: str
    subject: str
    issuer: str
    not_before: str | None = None
    not_after: str | None = None

    @property
    def formatted_fingerprint(self) -> str:
        raw = self.sha256_hex.upper()
        return ":".join(raw[i : i + 2] for i in range(0, len(raw), 2))


@dataclass(frozen=True)
class TlsPolicy:
    """Per-server TLS verification configuration."""

    mode: TlsMode = "strict"
    pin_sha256: str | None = None
    ca_bundle_path: str | None = None


class TlsPinMismatchError(ssl.SSLError):
    """Raised when a pinned server presents a leaf certificate with a different SHA-256 digest."""

    def __init__(self, expected_hex: str, actual_hex: str, cert_info: PeerCertInfo | None = None) -> None:
        self.expected_hex = expected_hex.lower()
        self.actual_hex = actual_hex.lower()
        self.cert_info = cert_info
        super().__init__(
            f"TLS certificate SHA-256 fingerprint mismatch: expected {self.expected_hex[:16]}..., got {self.actual_hex[:16]}..."
        )


def verify_der_sha256(der_bytes: bytes, expected_hex: str) -> str:
    """Verify DER-encoded peer certificate bytes against an expected SHA-256 hex digest."""
    actual = hashlib.sha256(der_bytes).hexdigest().lower()
    expected = expected_hex.strip().replace(":", "").lower()
    if not expected or not hmac.compare_digest(actual, expected):
        raise TlsPinMismatchError(expected, actual)
    return actual


def _format_x509_name(tuples: Any) -> str:
    if not tuples:
        return "Unknown"
    parts: list[str] = []
    for rdn in tuples:
        for key, val in rdn:
            parts.append(f"{key}={val}")
    return ", ".join(parts) if parts else "Unknown"


def fetch_unverified_peer_cert(host: str, port: int, timeout_s: float = 3.0) -> PeerCertInfo:
    """Fetch leaf X.509 certificate metadata and DER SHA-256 fingerprint for TOFU confirmation."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    server_hostname = host.strip("[]")
    with socket.create_connection((server_hostname, port), timeout=timeout_s) as raw_sock:
        with ctx.wrap_socket(raw_sock, server_hostname=server_hostname) as tls_sock:
            der_bytes = tls_sock.getpeercert(binary_form=True)
            if not der_bytes:
                raise ssl.SSLError("Peer did not present a TLS certificate")
            sha256_hex = hashlib.sha256(der_bytes).hexdigest().lower()

            subject = f"host={server_hostname}"
            issuer = "Self-Signed / Unverified"
            not_before: str | None = None
            not_after: str | None = None
            try:
                from cryptography import x509

                cert = x509.load_der_x509_certificate(der_bytes)
                subject = cert.subject.rfc4514_string() or subject
                issuer = cert.issuer.rfc4514_string() or issuer
                not_before = cert.not_valid_before_utc.isoformat()
                not_after = cert.not_valid_after_utc.isoformat()
            except Exception:
                # Fallback when cryptography is not installed (e.g. macOS/Windows without linux extra)
                decoded = tls_sock.getpeercert(binary_form=False) or {}
                if decoded:
                    subject = _format_x509_name(decoded.get("subject"))
                    issuer = _format_x509_name(decoded.get("issuer"))
                    not_before = decoded.get("notBefore")
                    not_after = decoded.get("notAfter")

            return PeerCertInfo(
                sha256_hex=sha256_hex,
                subject=subject,
                issuer=issuer,
                not_before=not_before,
                not_after=not_after,
            )


class _PinningAsyncStream(httpcore.AsyncNetworkStream):
    """Wraps an httpcore AsyncNetworkStream to enforce SHA-256 leaf cert pinning on start_tls."""

    def __init__(self, inner: httpcore.AsyncNetworkStream, expected_sha256: str) -> None:
        self._inner = inner
        self._expected_sha256 = expected_sha256

    async def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
        return await self._inner.read(max_bytes, timeout=timeout)

    async def write(self, buffer: bytes, timeout: float | None = None) -> None:
        await self._inner.write(buffer, timeout=timeout)

    async def aclose(self) -> None:
        await self._inner.aclose()

    async def start_tls(
        self,
        ssl_context: ssl.SSLContext,
        server_hostname: str | None = None,
        timeout: float | None = None,
    ) -> httpcore.AsyncNetworkStream:
        tls_stream = await self._inner.start_tls(
            ssl_context=ssl_context,
            server_hostname=server_hostname,
            timeout=timeout,
        )
        ssl_obj = tls_stream.get_extra_info("ssl_object")
        der_bytes = ssl_obj.getpeercert(binary_form=True) if ssl_obj is not None else None
        if not der_bytes:
            await tls_stream.aclose()
            raise TlsPinMismatchError(self._expected_sha256, "")
        try:
            verify_der_sha256(der_bytes, self._expected_sha256)
        except TlsPinMismatchError:
            await tls_stream.aclose()
            raise
        return tls_stream

    def get_extra_info(self, info: str) -> Any:
        return self._inner.get_extra_info(info)


class _PinningAsyncBackend(httpcore.AsyncNetworkBackend):
    """httpcore AsyncNetworkBackend delegating TCP to AnyIO and enforcing SHA-256 pinning."""

    def __init__(self, expected_sha256: str) -> None:
        self._inner = httpcore.AnyIOBackend()
        self._expected_sha256 = expected_sha256

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Any = None,
    ) -> httpcore.AsyncNetworkStream:
        stream = await self._inner.connect_tcp(
            host=host,
            port=port,
            timeout=timeout,
            local_address=local_address,
            socket_options=socket_options,
        )
        return _PinningAsyncStream(stream, self._expected_sha256)

    async def connect_unix_socket(
        self,
        path: str,
        timeout: float | None = None,
        socket_options: Any = None,
    ) -> httpcore.AsyncNetworkStream:
        return await self._inner.connect_unix_socket(path=path, timeout=timeout, socket_options=socket_options)

    async def sleep(self, seconds: float) -> None:
        await self._inner.sleep(seconds)


class _PinnedAsyncHTTPTransport(httpx.AsyncHTTPTransport):
    """httpx AsyncHTTPTransport configured with TOFU SHA-256 certificate pinning."""

    def __init__(self, expected_sha256: str) -> None:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        super().__init__(verify=ctx)
        self._pool = httpcore.AsyncConnectionPool(
            ssl_context=ctx,
            network_backend=_PinningAsyncBackend(expected_sha256),
        )


def build_httpx_transport(policy: TlsPolicy | None = None) -> httpx.AsyncHTTPTransport:
    """Build an httpx AsyncHTTPTransport matching the given TlsPolicy."""
    effective = policy or TlsPolicy()
    if effective.mode == "pinned_sha256" and effective.pin_sha256:
        return _PinnedAsyncHTTPTransport(effective.pin_sha256)
    if effective.mode == "custom_ca" and effective.ca_bundle_path:
        ctx = ssl.create_default_context(cafile=effective.ca_bundle_path)
        return httpx.AsyncHTTPTransport(verify=ctx)
    ctx = ssl.create_default_context(cafile=certifi.where())
    return httpx.AsyncHTTPTransport(verify=ctx)
