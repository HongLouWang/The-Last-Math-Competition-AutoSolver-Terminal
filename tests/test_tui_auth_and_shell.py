from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from tlmc_terminal.api.discovery import EXPECTED_SERVICE_NAME
from tlmc_terminal.auth.keyring_store import CredentialStore, EphemeralMemoryBackend
from tlmc_terminal.config.settings import LocalConfigStore
from tlmc_terminal.ui.app import TlmcTerminalApp


@pytest.mark.asyncio
async def test_auth_gate_discovers_ip_port_logs_in_and_transitions_to_shell(tmp_path: Path) -> None:
    cfg = LocalConfigStore(config_dir=tmp_path)
    vault = CredentialStore(backend=EphemeralMemoryBackend(), backend_label="TestVault", is_persistent=False)

    with respx.mock(assert_all_called=False) as router:
        router.get("https://10.0.0.8/healthz").mock(side_effect=httpx.ConnectError("refused"))
        router.get("http://10.0.0.8/healthz").mock(
            return_value=httpx.Response(
                200,
                json={"status": "ok", "service": EXPECTED_SERVICE_NAME, "timestamp_utc": "2026-12-25T10:00:00Z"},
            )
        )
        router.post("http://10.0.0.8/api/auth/login").mock(
            return_value=httpx.Response(200, json={"token": "sess_tok_1", "expires_at": "2027-01-24T00:00:00Z"})
        )
        router.get("http://10.0.0.8/api/v1/status").mock(
            return_value=httpx.Response(
                200,
                json={
                    "effective_pause": "none",
                    "config_pause": "none",
                    "redis_pause": "none",
                    "dry_run": True,
                    "problems": {"available": 10},
                    "tasks": {"READY_TO_SUBMIT": 2},
                    "running": [],
                },
            )
        )
        router.get("http://10.0.0.8/api/v1/quota").mock(
            return_value=httpx.Response(200, json={"mode": "single_account", "roles": {}})
        )
        router.get("http://10.0.0.8/api/v1/events").mock(
            return_value=httpx.Response(200, json={"items": [], "next_after_id": 0})
        )

        app = TlmcTerminalApp(config_store=cfg, credential_store=vault)
        async with app.run_test(size=(130, 36)) as pilot:
            await pilot.pause()
            app.screen.query_one("#server-address-input").value = "10.0.0.8"
            app.screen.query_one("#access-key-input").value = "my-secret-key"
            await pilot.click("#unlock-btn")
            await pilot.pause()

            assert app.screen.id == "app-shell-screen"
            sess = vault.load_session("http://10.0.0.8")
            assert sess is not None and sess.token == "sess_tok_1"
            assert vault.load_access_key("http://10.0.0.8") is None

            sidebar = app.screen.query_one("#primary-sidebar")
            assert not sidebar.has_class("rail-collapsed")
            await pilot.resize_terminal(100, 36)
            await pilot.pause()
            assert sidebar.has_class("rail-collapsed")

            await pilot.click("#pause-btn-stop")
            await pilot.pause()
            assert app.screen.id == "confirm-modal"
