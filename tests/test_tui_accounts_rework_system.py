from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx

from tests.test_tui_overview_and_prs import _seed_authed_app


@pytest.mark.asyncio
async def test_accounts_409_force_remove_rework_save_and_system_session_revoke(tmp_path: Path) -> None:
    app = _seed_authed_app(tmp_path)

    with respx.mock(assert_all_called=False) as router:
        router.get("https://10.0.0.8/api/auth/me").mock(return_value=httpx.Response(200, json={"ok": True}))
        router.get("https://10.0.0.8/healthz").mock(
            return_value=httpx.Response(200, json={"status": "ok", "service": "tlmc-autosolver-dashboard-server", "timestamp_utc": "2026-12-25T10:00:00Z"})
        )
        router.get("https://10.0.0.8/api/v1/status").mock(
            return_value=httpx.Response(200, json={"effective_pause": "none", "config_pause": "none", "redis_pause": "none", "dry_run": True, "problems": {}, "tasks": {}, "running": []})
        )
        router.get("https://10.0.0.8/api/v1/quota").mock(return_value=httpx.Response(200, json={"mode": "managed", "slots": {}, "accounts": []}))
        router.get("https://10.0.0.8/api/v1/events").mock(return_value=httpx.Response(200, json={"items": [], "next_after_id": 0}))

        router.get("https://10.0.0.8/api/v1/routing/capabilities").mock(
            return_value=httpx.Response(200, json={"agents": {}, "builtin_providers": [], "metered_presets": []})
        )
        router.get("https://10.0.0.8/api/v1/providers").mock(
            return_value=httpx.Response(200, json={"items": [{"id": "zai_sub", "display_name": "z.ai", "kind": "subscription", "protocol": "cli_native", "models": []}]})
        )
        router.get("https://10.0.0.8/api/v1/profiles").mock(
            return_value=httpx.Response(200, json={"items": []})
        )
        router.get("https://10.0.0.8/api/v1/roles").mock(
            return_value=httpx.Response(200, json={"items": []})
        )
        router.get("https://10.0.0.8/api/v1/config").mock(
            return_value=httpx.Response(200, json={"review": {"independence": "distinct_provider"}})
        )
        router.get("https://10.0.0.8/api/v1/accounts").mock(
            return_value=httpx.Response(
                200,
                json={"mode": "managed", "accounts": [{"id": "a1", "name": "zcode-1", "provider_id": "zai_sub", "provider_kind": "subscription", "auth_method": "coding_plan_key", "subject": "op@example.com", "priority": 10, "status": "active", "status_reason": None, "cooldown_until": None, "consecutive_rate_limits": 0, "max_concurrent": 2, "active_leases": 0, "day_cost_usd": 0.0, "week_cost_usd": 0.0, "token_expires_at": None, "created_at": "2026-12-20T00:00:00Z"}]},
            )
        )
        router.get("https://10.0.0.8/api/v1/accounts/zcode-1").mock(
            return_value=httpx.Response(
                200,
                json={
                    "account": {"id": "a1", "name": "zcode-1", "provider_id": "zai_sub", "provider_kind": "subscription", "auth_method": "coding_plan_key", "subject": "op@example.com", "priority": 10, "status": "active", "status_reason": None, "cooldown_until": None, "consecutive_rate_limits": 0, "max_concurrent": 2, "active_leases": 0, "day_cost_usd": 0.0, "week_cost_usd": 0.0, "token_expires_at": None, "created_at": "2026-12-20T00:00:00Z"},
                    "snapshots": [{"id": 1, "provider": "zai_sub", "window": "five_hour", "remaining_fraction": 0.75, "reset_at": None, "taken_at": "2026-12-25T09:00:00Z"}],
                    "pinned_tasks": 2,
                    "recent_events": [],
                },
            )
        )

        delete_calls: list[dict] = []

        def handle_delete(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            delete_calls.append(body)
            if not body.get("force"):
                return httpx.Response(409, json={"error": "in_use", "detail": "2 tasks pinned"})
            return httpx.Response(200, json={"removed": "zcode-1", "sandbox_purged": False})

        router.delete("https://10.0.0.8/api/v1/accounts/zcode-1").mock(side_effect=handle_delete)

        router.get("https://10.0.0.8/api/v1/system/health").mock(
            return_value=httpx.Response(200, json={"supervisor_available": True, "daemons": [{"name": "scheduler", "alive": True, "heartbeat_ts": 1766656800, "age_seconds": 3, "pid": 1234, "host": "node1", "lock_held": True, "supervisor_state": "RUNNING"}], "redis": {"lake_slots_used": 1, "lake_slots_total": 4, "archive_queue_len": 0, "pr_rate_last_hour": 1, "pr_rate_limit": 5, "effective_concurrency": 2, "max_parallel": 4, "pause": "none"}})
        )
        router.get("https://10.0.0.8/api/v1/sync-runs").mock(return_value=httpx.Response(200, json={"items": [], "total": 0, "limit": 20, "offset": 0}))
        router.get("https://10.0.0.8/api/auth/sessions").mock(
            return_value=httpx.Response(
                200,
                json={"items": [{"id": 1, "created_at": "2026-12-25T08:00:00Z", "last_seen_at": "2026-12-25T10:00:00Z", "expires_at": "2027-01-24T10:00:00Z", "ip": "127.0.0.1", "revoked": False, "is_current": True}, {"id": 2, "created_at": "2026-12-24T08:00:00Z", "last_seen_at": "2026-12-24T10:00:00Z", "expires_at": "2027-01-23T10:00:00Z", "ip": "10.0.0.99", "revoked": False, "is_current": False}]},
            )
        )
        revoke_others = router.post("https://10.0.0.8/api/auth/sessions/revoke-others").mock(
            return_value=httpx.Response(200, json={"revoked_count": 1})
        )

        async with app.run_test(size=(140, 44)) as pilot:
            await pilot.pause(0.15)
            await pilot.press("7")
            await pilot.pause(0.15)
            app.screen.query_one("#routing-tabs").active = "tab-accounts"
            await pilot.pause(0.15)
            det_btn = app.screen.query_one("#acct-details-zcode-1")
            det_btn.scroll_visible(animate=False)
            await pilot.pause(0.05)
            await pilot.click("#acct-details-zcode-1")
            await pilot.pause(0.15)
            await pilot.click("#acct-remove-btn")
            await pilot.pause(0.15)
            await pilot.click("#confirm-accept-btn")
            await pilot.pause(0.15)
            assert delete_calls[0]["force"] is False
            assert app.screen.id == "confirm-modal"
            await pilot.click("#confirm-accept-btn")
            await pilot.pause(0.15)
            assert delete_calls[1]["force"] is True

            await pilot.press("9")
            await pilot.pause(0.15)
            rev_btn = app.screen.query_one("#revoke-other-sessions-btn")
            rev_btn.scroll_visible(animate=False)
            await pilot.pause(0.05)
            await pilot.click("#revoke-other-sessions-btn")
            await pilot.pause(0.15)
            await pilot.click("#confirm-accept-btn")
            await pilot.pause(0.15)
            assert revoke_others.called is True
