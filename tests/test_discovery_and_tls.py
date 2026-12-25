from __future__ import annotations

import hashlib
import ssl

import httpx
import pytest
import respx

from tlmc_terminal.api.discovery import (
    EXPECTED_SERVICE_NAME,
    build_probe_candidates,
    canonicalize_base_url,
    discover_endpoint,
)
from tlmc_terminal.api.tls import PeerCertInfo, TlsPinMismatchError, verify_der_sha256


def test_build_probe_candidates_covers_bare_host_ports_ipv6_and_explicit_schemes() -> None:
    assert build_probe_candidates("10.0.0.8") == [
        "https://10.0.0.8",
        "http://10.0.0.8",
        "https://10.0.0.8:80",
        "http://10.0.0.8:443",
    ]
    assert build_probe_candidates("10.0.0.8:443") == [
        "https://10.0.0.8",
        "http://10.0.0.8:443",
    ]
    assert build_probe_candidates("10.0.0.8:80") == [
        "http://10.0.0.8",
        "https://10.0.0.8:80",
    ]
    assert build_probe_candidates("10.0.0.8:8089") == [
        "https://10.0.0.8:8089",
        "http://10.0.0.8:8089",
    ]
    assert build_probe_candidates("[2001:db8::1]:8089") == [
        "https://[2001:db8::1]:8089",
        "http://[2001:db8::1]:8089",
    ]
    assert build_probe_candidates("http://10.0.0.8:8089/") == ["http://10.0.0.8:8089"]
    assert canonicalize_base_url("https://10.0.0.8:443/") == "https://10.0.0.8"


@pytest.mark.asyncio
async def test_discover_endpoint_skips_non_tlmc_port_and_locks_matching_service() -> None:
    with respx.mock(assert_all_called=False) as router:
        router.get("https://10.0.0.8/healthz").mock(side_effect=httpx.ConnectError("refused"))
        router.get("http://10.0.0.8/healthz").mock(
            return_value=httpx.Response(
                200,
                json={
                    "status": "ok",
                    "service": EXPECTED_SERVICE_NAME,
                    "timestamp_utc": "2026-12-25T10:00:00Z",
                },
            )
        )
        outcome = await discover_endpoint("10.0.0.8")
        assert outcome.resolved_base_url == "http://10.0.0.8"
        assert outcome.tls_challenge is None
        for call in router.calls:
            assert "Authorization" not in call.request.headers


@pytest.mark.asyncio
async def test_discover_endpoint_halts_silent_http_downgrade_on_ssl_verification_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_cert = PeerCertInfo(
        sha256_hex="aa" * 32,
        subject="CN=10.0.0.8",
        issuer="CN=10.0.0.8",
        not_before="2026-01-01",
        not_after="2028-01-01",
    )
    monkeypatch.setattr("tlmc_terminal.api.discovery.fetch_unverified_peer_cert", lambda *a, **kw: fake_cert)

    with respx.mock(assert_all_called=False) as router:
        ssl_err = ssl.SSLCertVerificationError(1, "self-signed certificate")
        err = httpx.ConnectError("certificate verify failed")
        err.__cause__ = ssl_err
        router.get("https://10.0.0.8/healthz").mock(side_effect=err)
        http_route = router.get("http://10.0.0.8/healthz").mock(
            return_value=httpx.Response(200, json={"service": EXPECTED_SERVICE_NAME, "status": "ok"})
        )

        outcome = await discover_endpoint("10.0.0.8")
        assert outcome.resolved_base_url is None
        assert outcome.tls_challenge is not None
        assert outcome.tls_challenge.cert_info.sha256_hex == "aa" * 32
        assert http_route.called is False


def test_verify_der_sha256_accepts_pinned_and_raises_on_rotation() -> None:
    sample_der = b"fake-x509-der-bytes"
    expected = hashlib.sha256(sample_der).hexdigest()
    assert verify_der_sha256(sample_der, expected) == expected
    with pytest.raises(TlsPinMismatchError):
        verify_der_sha256(b"tampered-cert-bytes", expected)
