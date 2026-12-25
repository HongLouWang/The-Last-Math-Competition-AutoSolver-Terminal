from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from tests.test_tui_overview_and_prs import _seed_authed_app


@pytest.mark.asyncio
async def test_problems_filter_drilldown_back_restoration_and_problem_detail_ops(tmp_path: Path) -> None:
    app = _seed_authed_app(tmp_path)
    with respx.mock(assert_all_called=False) as router:
        router.get("https://10.0.0.8/api/auth/me").mock(return_value=httpx.Response(200, json={"ok": True}))
        router.get("https://10.0.0.8/healthz").mock(
            return_value=httpx.Response(200, json={"status": "ok", "service": "tlmc-autoresolver-dashboard-server", "timestamp_utc": "2026-12-25T10:00:00Z"})
        )
        router.get("https://10.0.0.8/api/v1/status").mock(
            return_value=httpx.Response(200, json={"effective_pause": "none", "config_pause": "none", "redis_pause": "none", "dry_run": True, "problems": {}, "tasks": {}, "running": []})
        )
        router.get("https://10.0.0.8/api/v1/quota").mock(return_value=httpx.Response(200, json={"mode": "single_account", "roles": {}}))
        router.get("https://10.0.0.8/api/v1/events").mock(return_value=httpx.Response(200, json={"items": [], "next_after_id": 0}))
        router.get("https://10.0.0.8/api/v1/problems").mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "00000000042",
                            "local_status": "unprovable",
                            "upstream_status": "open",
                            "first_solver": None,
                            "triage_score": 0.88,
                            "triage_notes": {"est_difficulty": "hard", "well_defined": True, "likely_false": True, "agent_run_id": 77},
                            "unprovable_category": "counterexample",
                            "rework_max_submissions": 3,
                            "submissions": 1,
                            "foreign_open_prs": [{"number": 19, "author": "bob", "url": "https://github.com/org/repo/pull/19"}],
                            "last_synced_at": "2026-12-25T09:50:00Z",
                        }
                    ],
                    "total": 1,
                    "limit": 50,
                    "offset": 0,
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/problems/00000000042").mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": "00000000042",
                    "local_status": "unprovable",
                    "upstream_status": "open",
                    "first_solver": None,
                    "triage_score": 0.88,
                    "triage_notes": {"est_difficulty": "hard", "well_defined": True, "likely_false": True, "agent_run_id": 77},
                    "unprovable_category": "counterexample",
                    "rework_max_submissions": 3,
                    "effective_rework_limit": 3,
                    "foreign_open_prs": [{"number": 19, "author": "bob", "url": "https://github.com/org/repo/pull/19"}],
                    "last_synced_at": "2026-12-25T09:50:00Z",
                    "statement_md": "Conjecture: $\\forall n \\in \\mathbb{N}, n \\geq 0$.",
                    "statement_truncated": False,
                    "tasks": [{"id": "33333333-3333-3333-3333-333333333333", "state": "UNPROVABLE", "outcome": "unprovable", "round": 2, "prover_model": "glm-5", "submit_approved": False, "rework_of_submission_id": None, "pause_reason": None, "created_at": "2026-12-25T08:00:00Z", "finished_at": "2026-12-25T09:00:00Z"}],
                    "submissions": [],
                    "rejections": [],
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/problems/00000000042/unprovable-report").mock(
            return_value=httpx.Response(200, json={"problem_id": "00000000042", "path": "UNPROVABLE.md", "content": "Counterexample at $n = 3$.", "truncated": False})
        )
        reset_route = router.post("https://10.0.0.8/api/v1/problems/00000000042/reset").mock(
            return_value=httpx.Response(200, json={"ok": True})
        )

        async with app.run_test(size=(140, 44)) as pilot:
            await pilot.pause(0.15)
            await pilot.press("2")
            await pilot.pause(0.15)
            await pilot.click("#pill-local-unprovable")
            await pilot.pause(0.15)

            await pilot.click("#problem-open-00000000042")
            await pilot.pause(0.15)
            assert app.screen.query_one("#unprovable-report-card") is not None

            reset_btn = app.screen.query_one("#problem-reset-btn")
            reset_btn.scroll_visible(animate=False)
            await pilot.pause(0.05)
            await pilot.click("#problem-reset-btn")
            await pilot.pause(0.15)
            assert app.screen.id == "confirm-modal"
            await pilot.click("#confirm-accept-btn")
            await pilot.pause(0.15)
            assert reset_route.called is True

            await pilot.press("escape")
            await pilot.pause(0.15)
            assert app.screen.query_one("#pill-local-unprovable").has_class("active-pill")
