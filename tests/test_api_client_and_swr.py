from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest
import respx

from tlmc_terminal.api.client import ApiError, TlmcApiClient
from tlmc_terminal.auth.keyring_store import CredentialStore, EphemeralMemoryBackend
from tlmc_terminal.state.resource import ResourceController, ResourceSnapshot


@pytest.mark.asyncio
async def test_single_flight_401_auto_relogin_when_key_remembered() -> None:
    vault = CredentialStore(backend=EphemeralMemoryBackend(), backend_label="Mem", is_persistent=False)
    vault.save_session("https://10.0.0.8", "expired_tok", None)
    vault.save_access_key("https://10.0.0.8", "valid_master_key")

    unauth_events = 0

    def on_unauth() -> None:
        nonlocal unauth_events
        unauth_events += 1

    client = TlmcApiClient(
        base_url="https://10.0.0.8",
        credential_store=vault,
        on_unauthorized=on_unauth,
    )

    with respx.mock as router:
        login_route = router.post("https://10.0.0.8/api/auth/login").mock(
            return_value=httpx.Response(200, json={"token": "fresh_tok", "expires_at": "2027-01-25T00:00:00Z"})
        )

        def status_handler(request: httpx.Request) -> httpx.Response:
            if request.headers.get("Authorization") == "Bearer fresh_tok":
                return httpx.Response(200, json={"effective_pause": "none", "dry_run": True})
            return httpx.Response(401, json={"error": "unauthorized"})

        router.get("https://10.0.0.8/api/v1/status").mock(side_effect=status_handler)

        r1, r2 = await asyncio.gather(
            client.api_json("GET", "status"),
            client.api_json("GET", "status"),
        )
        assert r1["effective_pause"] == "none"
        assert r2["effective_pause"] == "none"
        assert login_route.call_count == 1
        assert unauth_events == 0
        sess = vault.load_session("https://10.0.0.8")
        assert sess is not None and sess.token == "fresh_tok"
    await client.aclose()


@pytest.mark.asyncio
async def test_resource_controller_retains_snapshot_on_504_control_timeout() -> None:
    snapshots: list[ResourceSnapshot[dict]] = []
    calls = 0

    async def fetcher() -> dict:
        nonlocal calls
        calls += 1
        if calls == 1:
            return {"effective_pause": "none"}
        raise ApiError(504, "control_timeout", "Redis control timed out")

    ctrl = ResourceController(fetcher=fetcher, on_change=snapshots.append)
    await ctrl.reload()
    assert ctrl.snapshot.data == {"effective_pause": "none"}
    assert ctrl.snapshot.is_stale_error is False

    await ctrl.reload()
    assert ctrl.snapshot.data == {"effective_pause": "none"}
    assert ctrl.snapshot.is_stale_error is True
    assert ctrl.snapshot.error is not None and ctrl.snapshot.error.status == 504


@pytest.mark.asyncio
async def test_download_task_pdf_streams_bytes_and_computes_sha256(tmp_path: Path) -> None:
    vault = CredentialStore(backend=EphemeralMemoryBackend(), backend_label="Mem", is_persistent=False)
    vault.save_session("https://10.0.0.8", "tok_1", None)
    client = TlmcApiClient(base_url="https://10.0.0.8", credential_store=vault)
    pdf_bytes = b"%PDF-1.7\nfake-lean-proof-report\n%%EOF"

    with respx.mock as router:
        router.get("https://10.0.0.8/api/v1/tasks/11111111-1111-1111-1111-111111111111/artifacts/pdf").mock(
            return_value=httpx.Response(200, content=pdf_bytes, headers={"Content-Type": "application/pdf"})
        )
        out_path, size, digest = await client.download_task_pdf(
            "11111111-1111-1111-1111-111111111111", tmp_path / "report.pdf", source="workspace"
        )
        assert out_path.read_bytes() == pdf_bytes
        assert size == len(pdf_bytes)
        assert len(digest) == 64
    await client.aclose()
