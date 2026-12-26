from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx

from tests.test_tui_overview_and_prs import _seed_authed_app
from tlmc_terminal.ui.views.config_fields import EDITABLE_FIELDS, PROTECTED_FIELDS


def test_config_field_registry_is_slimmed_to_stage2_static_config() -> None:
    editable_paths = {f.path for f in EDITABLE_FIELDS}
    protected_paths = {f.path for f in PROTECTED_FIELDS}
    assert {
        "max_parallel",
        "dry_run",
        "triage.batch_size",
        "review.mode",
        "review.max_rounds",
        "review.independence",
        "accounts.quota_cache_seconds",
        "rework.resubmit_strategy",
    } <= editable_paths
    assert {
        "isolation.enabled",
        "isolation.blocked_urls",
        "upstream_repo",
        "control.read_workers",
    } <= protected_paths
    # Legacy AI routing & GitHub fields must not appear in ConfigView
    for removed in (
        "prover.model",
        "prover.profile",
        "prover.fallbacks",
        "reviewer.model",
        "triage.fallbacks",
        "quota.weekly_min",
        "github_id",
        "fork_repo",
    ):
        assert removed not in editable_paths
        assert removed not in protected_paths


@pytest.mark.asyncio
async def test_config_view_sends_minimal_editable_patch_and_enforces_protected_audit_reason(tmp_path: Path) -> None:
    app = _seed_authed_app(tmp_path)
    put_payloads: list[dict] = []

    with respx.mock(assert_all_called=False) as router:
        router.get("https://10.0.0.8/api/auth/me").mock(return_value=httpx.Response(200, json={"ok": True}))
        router.get("https://10.0.0.8/healthz").mock(
            return_value=httpx.Response(
                200,
                json={"status": "ok", "service": "tlmc-autosolver-dashboard-server", "timestamp_utc": "2026-12-26T10:00:00Z"},
            )
        )
        router.get("https://10.0.0.8/api/v1/status").mock(
            return_value=httpx.Response(
                200,
                json={"effective_pause": "none", "config_pause": "none", "redis_pause": "none", "dry_run": True, "problems": {}, "tasks": {}, "running": []},
            )
        )
        router.get("https://10.0.0.8/api/v1/quota").mock(
            return_value=httpx.Response(200, json={"mode": "managed", "slots": {}, "accounts": []})
        )
        router.get("https://10.0.0.8/api/v1/events").mock(
            return_value=httpx.Response(200, json={"items": [], "next_after_id": 0})
        )
        router.get("https://10.0.0.8/api/v1/config").mock(
            return_value=httpx.Response(
                200,
                json={
                    "max_parallel": 4,
                    "adaptive_concurrency": True,
                    "pause": "none",
                    "dry_run": True,
                    "upstream_repo": "RSI-Labs/The-Last-Math-Competition",
                    "isolation": {"enabled": True},
                    "triage": {"batch_size": 10},
                    "review": {"mode": "layered_with_prior", "max_rounds": 4, "independence": "distinct_provider"},
                    "submit": {"mode": "manual", "max_prs_per_hour": 2},
                    "pr_tracker": {"poll_minutes": 10},
                    "resumer": {"interval_seconds": 60},
                    "accounts": {"quota_cache_seconds": 60},
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/config/schema").mock(
            return_value=httpx.Response(200, json={"editable": ["max_parallel"], "protected": ["isolation."], "settings_schema": {}})
        )
        router.get("https://10.0.0.8/api/v1/config/revisions").mock(
            return_value=httpx.Response(
                200,
                json={"items": [{"id": 7, "ts": "2026-12-26T09:00:00Z", "actor": "session-1", "diff": {"max_parallel": [2, 4]}}]},
            )
        )

        def handle_put_config(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            put_payloads.append(body)
            return httpx.Response(200, json={"ok": True})

        router.put("https://10.0.0.8/api/v1/config").mock(side_effect=handle_put_config)

        async with app.run_test(size=(140, 48)) as pilot:
            await pilot.pause(0.15)
            await pilot.press("0")
            await pilot.pause(0.2)

            # Assert legacy agent_profiles and Sync All Tasks controls are absent
            assert len(app.screen.query("#cfg-edit-profiles-btn")) == 0
            assert len(app.screen.query("#cfg-sync-all-tasks-btn")) == 0

            mp_input = app.screen.query_one("#cfg-input-max_parallel")
            mp_input.value = "6"
            dry_sw = app.screen.query_one("#cfg-switch-dry_run")
            dry_sw.value = False
            await pilot.pause(0.1)
            await pilot.click("#cfg-save-editable-btn")
            await pilot.pause(0.15)
            assert put_payloads[0] == {"patch": {"max_parallel": 6, "dry_run": False}}

            unlock_btn = app.screen.query_one("#cfg-unlock-protected-btn")
            unlock_btn.scroll_visible(animate=False)
            await pilot.pause(0.05)
            await pilot.click("#cfg-unlock-protected-btn")
            await pilot.pause(0.15)

            iso_sw = app.screen.query_one("#cfg-switch-isolation__enabled")
            iso_sw.value = False
            reason_in = app.screen.query_one("#cfg-protected-reason-input")
            reason_in.value = "Disable isolation for debugging"
            confirm_cb = app.screen.query_one("#cfg-protected-confirm-checkbox")
            confirm_cb.value = True
            save_p = app.screen.query_one("#cfg-save-protected-btn")
            save_p.scroll_visible(animate=False)
            await pilot.pause(0.05)
            await pilot.click("#cfg-save-protected-btn")
            await pilot.pause(0.15)
            assert put_payloads[1] == {
                "patch": {"isolation.enabled": False},
                "confirm": True,
                "reason": "Disable isolation for debugging",
            }
