from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from tests.test_tui_overview_and_prs import _seed_authed_app


@pytest.mark.asyncio
async def test_context_search_jumps_to_task_trace_and_activity_loads_events_and_audit(tmp_path: Path) -> None:
    app = _seed_authed_app(tmp_path)
    tid = "55555555-5555-5555-5555-555555555555"

    with respx.mock(assert_all_called=False) as router:
        router.get("https://10.0.0.8/api/auth/me").mock(return_value=httpx.Response(200, json={"ok": True}))
        router.get("https://10.0.0.8/healthz").mock(
            return_value=httpx.Response(200, json={"status": "ok", "service": "tlmc-autoresolver-dashboard-server", "timestamp_utc": "2026-12-25T10:00:00Z"})
        )
        router.get("https://10.0.0.8/api/v1/status").mock(
            return_value=httpx.Response(200, json={"effective_pause": "none", "config_pause": "none", "redis_pause": "none", "dry_run": True, "problems": {}, "tasks": {}, "running": []})
        )
        router.get("https://10.0.0.8/api/v1/quota").mock(return_value=httpx.Response(200, json={"mode": "single_account", "roles": {}}))
        router.get("https://10.0.0.8/api/v1/events").mock(
            return_value=httpx.Response(
                200,
                json={"items": [{"id": 12, "task_id": tid, "problem_id": "00000000009", "type": "ctl_pause_set", "payload": {"level": "drain"}, "ts": "2026-12-25T09:59:00Z"}], "next_after_id": 12},
            )
        )
        router.get("https://10.0.0.8/api/v1/audit-logs").mock(
            return_value=httpx.Response(
                200,
                json={"items": [{"id": 1, "ts": "2026-12-25T09:59:00Z", "session_id": 1, "method": "POST", "path": "/api/v1/pause", "status": 200, "detail": {"action": "pause.set"}}], "total": 1, "limit": 50, "offset": 0},
            )
        )
        router.get("https://10.0.0.8/api/v1/ctx/search").mock(
            return_value=httpx.Response(
                200,
                json={"items": [{"run_id": 88, "step_idx": 14, "kind": "thinking", "agent": "agy", "role": "prover", "problem_id": "00000000009", "task_id": tid, "round_n": 1, "snippet": "Apply <<Cauchy-Schwarz>> inequality"}]},
            )
        )
        router.get(f"https://10.0.0.8/api/v1/tasks/{tid}").mock(
            return_value=httpx.Response(200, json={"id": tid, "problem_id": "00000000009", "state": "PROVING", "outcome": None, "round": 1, "prover_provider": "agy", "prover_model": "gemini", "submit_approved": False, "rework_of_submission_id": None, "pause_reason": None, "crash_count": 0, "alive": True, "resume_stage": None, "resume_after": None, "rework_context": None, "created_at": "2026-12-25T09:00:00Z", "finished_at": None, "submission": None, "rounds": [], "events": []})
        )
        router.get("https://10.0.0.8/api/v1/ctx/runs").mock(
            return_value=httpx.Response(200, json={"items": [{"id": 88, "task_id": tid, "problem_id": "00000000009", "round_n": 1, "account_id": None, "account_name": None, "agent": "agy", "role": "prover", "session_id": None, "exit_code": 0, "timed_out": False, "failure_kind": None, "failure_code": None, "input_tokens": 100, "output_tokens": 50, "started_at": None, "ended_at": None, "archived": True, "step_count": 20}], "total": 1, "limit": 50, "offset": 0})
        )
        router.get("https://10.0.0.8/api/v1/ctx/runs/88/steps").mock(
            return_value=httpx.Response(200, json={"run": {"id": 88, "agent": "agy", "role": "prover", "archived": True, "step_count": 20}, "items": [{"id": 501, "step_idx": 14, "kind": "thinking", "content": "Apply Cauchy-Schwarz inequality", "truncated": False, "ts": "2026-12-25T09:10:00Z"}], "total": 1, "limit": 100, "offset": 0})
        )

        async with app.run_test(size=(140, 42)) as pilot:
            await pilot.pause(0.15)
            await pilot.press("5")
            await pilot.pause(0.15)
            app.screen.query_one("#ctx-search-q").value = "Cauchy-Schwarz"
            await pilot.click("#ctx-search-submit")
            await pilot.pause(0.15)
            await pilot.click("#ctx-open-trace-88-14")
            await pilot.pause(0.15)

            detail = app.screen.query_one("#task-detail-view")
            assert detail.active_tab == "trace"

            await pilot.press("6")
            await pilot.pause(0.15)
            await pilot.click("#activity-tab-audit")
            await pilot.pause(0.15)
            audit_tbl = app.screen.query_one("#audit-logs-table")
            assert len(audit_tbl.rows) == 1
