from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from tlmc_terminal.auth.keyring_store import CredentialStore, EphemeralMemoryBackend
from tlmc_terminal.config.settings import LocalConfigStore, ServerProfile
from tlmc_terminal.ui.app import TlmcTerminalApp


def _seed_authed_app(tmp_path: Path) -> TlmcTerminalApp:
    cfg = LocalConfigStore(config_dir=tmp_path)
    prof = cfg.upsert_profile(ServerProfile.create(raw_input="10.0.0.8", base_url="https://10.0.0.8"))
    settings = cfg.load_settings()
    settings.active_profile_id = prof.id
    settings.locale = "en"
    cfg.save_settings(settings)
    vault = CredentialStore(backend=EphemeralMemoryBackend(), backend_label="Mem", is_persistent=False)
    vault.save_session("https://10.0.0.8", "valid_tok", "2027-01-25T00:00:00Z")
    return TlmcTerminalApp(config_store=cfg, credential_store=vault)


@pytest.mark.asyncio
async def test_overview_pins_ready_to_submit_and_renders_managed_quota_and_pr_drawer(tmp_path: Path) -> None:
    app = _seed_authed_app(tmp_path)
    with respx.mock(assert_all_called=False) as router:
        router.get("https://10.0.0.8/api/auth/me").mock(
            return_value=httpx.Response(200, json={"ok": True, "session_id": 1, "expires_at": "2027-01-25T00:00:00Z"})
        )
        router.get("https://10.0.0.8/healthz").mock(
            return_value=httpx.Response(
                200,
                json={"status": "ok", "service": "tlmc-autosolver-dashboard-server", "timestamp_utc": "2026-12-25T10:00:00Z"},
            )
        )
        router.get("https://10.0.0.8/api/v1/status").mock(
            return_value=httpx.Response(
                200,
                json={
                    "effective_pause": "none",
                    "config_pause": "none",
                    "redis_pause": "none",
                    "dry_run": True,
                    "problems": {"available": 15, "merged": 3, "submitted": 5},
                    "tasks": {"PROVING": 1, "READY_TO_SUBMIT": 1},
                    "running": [
                        {"id": "11111111-1111-1111-1111-111111111111", "problem_id": "00000000001", "state": "PROVING", "round": 1, "pause_reason": None, "alive": True},
                        {"id": "22222222-2222-2222-2222-222222222222", "problem_id": "00000000002", "state": "READY_TO_SUBMIT", "round": 3, "pause_reason": None, "alive": False},
                    ],
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/quota").mock(
            return_value=httpx.Response(
                200,
                json={
                    "mode": "managed",
                    "slots": {"triage": 2, "prover": 4, "reviewer": 3, "rework": 1},
                    "accounts": [
                        {
                            "name": "agy-pool-1",
                            "provider_id": "agy",
                            "provider_kind": "subscription",
                            "auth_method": "cli_oauth",
                            "status": "active",
                            "active_leases": 1,
                            "max_concurrent": 2,
                            "day_cost_usd": 0.0,
                            "week_cost_usd": 0.0,
                            "daily_budget_usd": None,
                            "weekly_budget_usd": None,
                            "readings": [],
                        }
                    ],
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/events").mock(
            return_value=httpx.Response(200, json={"items": [], "next_after_id": 0})
        )
        router.get("https://10.0.0.8/api/v1/prs").mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": 101,
                            "task_id": "22222222-2222-2222-2222-222222222222",
                            "problem_id": "00000000002",
                            "branch": "solve-00000000002",
                            "pr_number": 42,
                            "pr_url": "https://github.com/RSI-Labs/The-Last-Math-Competition/pull/42",
                            "pr_state": "closed",
                            "attempt_no": 2,
                            "rework_of_submission_id": 100,
                            "comments_count": 1,
                            "rejection": {"id": 9, "kind": "review", "category": "proof_gap", "summary": "Missing lemma", "action_items": ["Prove helper"], "status": "exhausted", "detected_at": "2026-12-25T09:00:00Z"},
                            "created_at": "2026-12-25T08:00:00Z",
                        }
                    ],
                    "total": 1,
                    "limit": 50,
                    "offset": 0,
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/prs/101").mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": 101,
                    "task_id": "22222222-2222-2222-2222-222222222222",
                    "problem_id": "00000000002",
                    "branch": "solve-00000000002",
                    "submission_dir": "submissions/00000000002/user",
                    "commit_sha": "abcdef1234567890",
                    "pr_number": 42,
                    "pr_url": "https://github.com/RSI-Labs/The-Last-Math-Competition/pull/42",
                    "pr_state": "closed",
                    "attempt_no": 2,
                    "rework_of_submission_id": 100,
                    "rejection": {"id": 9, "kind": "review", "category": "proof_gap", "summary": "Missing lemma", "action_items": ["Prove helper"], "status": "exhausted", "detected_at": "2026-12-25T09:00:00Z"},
                    "pr_comments": [{"author": "maintainer", "state": "CHANGES_REQUESTED", "body": "Please fix lemma", "created_at": "2026-12-25T08:30:00Z"}],
                    "history": [
                        {"id": 100, "task_id": "00000000-0000-0000-0000-000000000001", "pr_number": 39, "pr_url": None, "pr_state": "superseded", "attempt_no": 1, "created_at": "2026-12-24T08:00:00Z"},
                        {"id": 101, "task_id": "22222222-2222-2222-2222-222222222222", "pr_number": 42, "pr_url": None, "pr_state": "closed", "attempt_no": 2, "created_at": "2026-12-25T08:00:00Z"},
                    ],
                    "created_at": "2026-12-25T08:00:00Z",
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/config").mock(return_value=httpx.Response(200, json={}))

        async with app.run_test(size=(130, 38)) as pilot:
            await pilot.pause(0.15)
            active_tbl = app.screen.query_one("#overview-active-tasks-table")
            first_row_key = list(active_tbl.rows.keys())[0].value
            assert first_row_key == "22222222-2222-2222-2222-222222222222"

            await pilot.press("4")
            await pilot.pause(0.15)
            await pilot.click("#pr-details-btn-101")
            await pilot.pause(0.15)
            assert app.screen.id == "pr-detail-drawer"
            assert app.screen.query_one("#pr-unlock-rework-btn") is not None
