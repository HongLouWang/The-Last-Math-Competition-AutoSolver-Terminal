from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx

from tests.test_tui_overview_and_prs import _seed_authed_app


@pytest.mark.asyncio
async def test_task_detail_preserves_selected_round_approves_submission_and_exports_pdf(tmp_path: Path) -> None:
    app = _seed_authed_app(tmp_path)
    tid = "44444444-4444-4444-4444-444444444444"

    with respx.mock(assert_all_called=False) as router:
        router.get("https://10.0.0.8/api/auth/me").mock(return_value=httpx.Response(200, json={"ok": True}))
        router.get("https://10.0.0.8/healthz").mock(
            return_value=httpx.Response(200, json={"status": "ok", "service": "tlmc-autosolver-dashboard-server", "timestamp_utc": "2026-12-25T10:00:00Z"})
        )
        router.get("https://10.0.0.8/api/v1/status").mock(
            return_value=httpx.Response(200, json={"effective_pause": "none", "config_pause": "none", "redis_pause": "none", "dry_run": True, "problems": {}, "tasks": {"READY_TO_SUBMIT": 1}, "running": []})
        )
        router.get("https://10.0.0.8/api/v1/quota").mock(return_value=httpx.Response(200, json={"mode": "single_account", "roles": {}}))
        router.get("https://10.0.0.8/api/v1/events").mock(return_value=httpx.Response(200, json={"items": [], "next_after_id": 0}))
        router.get("https://10.0.0.8/api/v1/tasks").mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [{"id": tid, "problem_id": "00000000007", "state": "READY_TO_SUBMIT", "outcome": None, "round": 2, "prover_provider": "zcode", "prover_model": "glm-5", "submit_approved": False, "rework_of_submission_id": None, "pause_reason": None, "crash_count": 0, "alive": False, "created_at": "2026-12-25T08:00:00Z", "finished_at": None}],
                    "total": 1,
                    "limit": 50,
                    "offset": 0,
                },
            )
        )
        router.get(f"https://10.0.0.8/api/v1/tasks/{tid}").mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": tid,
                    "problem_id": "00000000007",
                    "state": "READY_TO_SUBMIT",
                    "outcome": None,
                    "round": 2,
                    "prover_provider": "zcode",
                    "prover_model": "glm-5",
                    "submit_approved": False,
                    "rework_of_submission_id": None,
                    "pause_reason": None,
                    "crash_count": 0,
                    "alive": False,
                    "resume_stage": None,
                    "resume_after": None,
                    "rework_context": None,
                    "created_at": "2026-12-25T08:00:00Z",
                    "finished_at": None,
                    "submission": None,
                    "events": [{"id": 1, "type": "round_accepted", "payload": {"round": 2}, "ts": "2026-12-25T09:00:00Z"}],
                    "rounds": [
                        {"id": 10, "n": 1, "status": "REJECTED", "check_result": {"ok": False, "items": [{"name": "lake_build", "ok": False, "detail": "error: unknown identifier"}]}, "reviewer_provider": "agy", "reviewer_model": "gemini", "review_verdict": None, "started_at": "2026-12-25T08:00:00Z", "finished_at": "2026-12-25T08:20:00Z"},
                        {"id": 11, "n": 2, "status": "ACCEPTED", "check_result": {"ok": True, "items": [{"name": "lake_build", "ok": True, "detail": ""}]}, "reviewer_provider": "agy", "reviewer_model": "gemini", "review_verdict": {"pass": True, "compiled": True, "semantic_match": True, "format_ok": True, "summary": "Verified.", "issues": []}, "started_at": "2026-12-25T08:21:00Z", "finished_at": "2026-12-25T08:55:00Z"},
                    ],
                },
            )
        )
        router.get(f"https://10.0.0.8/api/v1/tasks/{tid}/artifacts").mock(
            return_value=httpx.Response(
                200,
                json={"task_id": tid, "source": "workspace", "available_sources": ["workspace"], "items": [{"path": "submission/report.pdf", "size_bytes": 1024, "kind": "pdf"}]},
            )
        )
        router.get(f"https://10.0.0.8/api/v1/tasks/{tid}/artifacts/pdf").mock(
            return_value=httpx.Response(200, content=b"%PDF-1.7-proof", headers={"Content-Type": "application/pdf"})
        )
        router.get("https://10.0.0.8/api/v1/ctx/runs").mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": 99,
                            "task_id": tid,
                            "round_n": 2,
                            "agent": "zcode",
                            "role": "prover",
                            "input_tokens": 50000,
                            "output_tokens": 12000,
                            "cache_hit_tokens": 30000,
                            "cache_miss_tokens": 20000,
                            "cache_write_30m_tokens": 100000,
                            "cache_write_12h_tokens": 200000,
                            "cost_usd": 0.425,
                            "archived": True,
                            "step_count": 1,
                        }
                    ],
                    "total": 1,
                    "limit": 50,
                    "offset": 0,
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/ctx/runs/99/steps").mock(
            return_value=httpx.Response(
                200,
                json={
                    "run": {
                        "id": 99,
                        "task_id": tid,
                        "round_n": 2,
                        "agent": "zcode",
                        "role": "prover",
                        "input_tokens": 50000,
                        "output_tokens": 12000,
                        "cache_hit_tokens": 30000,
                        "cache_miss_tokens": 20000,
                        "cache_write_30m_tokens": 100000,
                        "cache_write_12h_tokens": 200000,
                        "cost_usd": 0.425,
                        "archived": True,
                        "step_count": 1,
                    },
                    "items": [
                        {
                            "id": 1,
                            "step_idx": 0,
                            "kind": "thinking",
                            "content": "Checking lemma...",
                            "truncated": False,
                            "ts": "2026-12-26T08:30:00Z",
                            "cache_write_30m_tokens": 100000,
                            "cache_write_12h_tokens": 200000,
                        }
                    ],
                    "total": 1,
                    "limit": 100,
                    "offset": 0,
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/profiles").mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "name": "prover_glm5",
                            "coding_agent": "zcode",
                            "provider_id": "zai_sub",
                            "model_id": "glm-5",
                        }
                    ]
                },
            )
        )
        pin_payloads: list[dict] = []

        def on_pin(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            pin_payloads.append(body)
            return httpx.Response(200, json={"pinned_profile_name": body["profile_name"]})

        router.post(f"https://10.0.0.8/api/v1/tasks/{tid}/pin").mock(side_effect=on_pin)
        approve_route = router.post(f"https://10.0.0.8/api/v1/submissions/{tid}/approve").mock(
            return_value=httpx.Response(200, json={"result": "approved"})
        )

        async with app.run_test(size=(140, 44)) as pilot:
            await pilot.pause(0.15)
            await pilot.press("3")
            await pilot.pause(0.15)
            await pilot.click(f"#task-open-{tid[:8]}")
            await pilot.pause(0.15)

            await pilot.click("#round-select-1")
            await pilot.pause(0.1)
            await pilot.press("r")
            await pilot.pause(0.15)
            detail_view = app.screen.query_one("#task-detail-view")
            assert detail_view.selected_round_n == 1

            await pilot.click("#approve-submission-btn")
            await pilot.pause(0.15)
            assert app.screen.id == "confirm-modal"
            await pilot.click("#confirm-accept-btn")
            await pilot.pause(0.15)
            assert approve_route.called is True

            await pilot.click("#task-tab-artifacts")
            await pilot.pause(0.15)
            dest_file = tmp_path / "exported-report.pdf"
            app.screen.query_one("#pdf-dest-input").value = str(dest_file)
            save_btn = app.screen.query_one("#pdf-save-btn")
            save_btn.scroll_visible(animate=False)
            await pilot.pause(0.05)
            await pilot.click("#pdf-save-btn")
            await pilot.pause(0.15)
            assert dest_file.read_bytes() == b"%PDF-1.7-proof"

            # Verify 6-bucket cache & cost rendering in Trace tab
            await pilot.click("#task-tab-trace")
            await pilot.pause(0.15)
            summary_txt = str(app.screen.query_one("#trace-run-summary").render())
            assert "w30m: 100k" in summary_txt
            assert "w12h: 200k" in summary_txt
            assert "$0.4250" in summary_txt

            # Verify PinTaskModal dispatches POST tasks/<id>/pin
            await pilot.click("#task-pin-btn")
            await pilot.pause(0.15)
            assert app.screen.id == "pin-task-modal"
            app.screen.query_one("#pin-account-input").value = "zai-1"
            await pilot.click("#pin-submit-btn")
            await pilot.pause(0.15)
            assert pin_payloads == [{"profile_name": "prover_glm5", "account_name": "zai-1"}]
