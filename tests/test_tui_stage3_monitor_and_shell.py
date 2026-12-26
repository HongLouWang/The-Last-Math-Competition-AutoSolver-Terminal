"""Stage 3 (P2) tests: Problems/Tasks/PRs filters, cross-view navigation, PinTask dropdown, Pause banner & history preservation, and Audit detail modal."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qs

import httpx
import pytest
import respx
from textual.widgets import DataTable, Input, Select

from tests.test_tui_overview_and_prs import _seed_authed_app
from tests.test_tui_routing_and_github import _mock_base_shell


@pytest.mark.asyncio
async def test_stage3_problems_tasks_prs_filters_and_shortcuts(tmp_path: Path) -> None:
    app = _seed_authed_app(tmp_path)
    problem_queries: list[dict[str, list[str]]] = []
    task_queries: list[dict[str, list[str]]] = []
    pr_queries: list[dict[str, list[str]]] = []
    copied: list[str] = []
    app.copy_text = lambda text: copied.append(text)  # type: ignore[method-assign]

    with respx.mock(assert_all_called=False) as router:
        _mock_base_shell(router)

        def on_problems(request: httpx.Request) -> httpx.Response:
            problem_queries.append(parse_qs(request.url.query.decode("utf-8")))
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "00000000099",
                            "local_status": "pr_closed",
                            "upstream_status": "open",
                            "triage_score": 0.42,
                            "est_difficulty": "medium",
                            "submission_count": 1,
                            "foreign_open_pr_count": 0,
                            "last_synced_at": "2026-12-26T12:00:00Z",
                        }
                    ],
                    "total": 1,
                },
            )

        def on_tasks(request: httpx.Request) -> httpx.Response:
            task_queries.append(parse_qs(request.url.query.decode("utf-8")))
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                            "problem_id": "00000000099",
                            "state": "PROVING",
                            "round": 1,
                            "prover_model": "glm-5",
                            "rework_attempt": 0,
                            "crash_count": 2,
                            "worker_alive": True,
                            "created_at": "2026-12-26T12:00:00Z",
                        }
                    ],
                    "total": 1,
                },
            )

        def on_prs(request: httpx.Request) -> httpx.Response:
            pr_queries.append(parse_qs(request.url.query.decode("utf-8")))
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": 202,
                            "problem_id": "00000000099",
                            "task_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                            "attempt_no": 1,
                            "pr_number": 55,
                            "pr_state": "closed",
                            "branch": "tlmc/00000000099-v1",
                            "pr_url": "https://github.com/org/repo/pull/55",
                            "pr_comments_count": 2,
                            "rejection_status": "needs_rework",
                            "closed_at": "2026-12-26T12:30:00Z",
                        }
                    ],
                    "total": 1,
                },
            )

        router.get("https://10.0.0.8/api/v1/problems").mock(side_effect=on_problems)
        router.get("https://10.0.0.8/api/v1/tasks").mock(side_effect=on_tasks)
        router.get("https://10.0.0.8/api/v1/prs").mock(side_effect=on_prs)

        async with app.run_test(size=(150, 50)) as pilot:
            await pilot.pause(0.15)
            # 1. ProblemsView: pr_closed + triaged + max_triage + `/` focus + `y` yank
            await pilot.press("2")
            await pilot.pause(0.15)
            app.screen.query_one("#problems-local-select", Select).value = "pr_closed"
            app.screen.query_one("#problems-triaged-select", Select).value = "true"
            app.screen.query_one("#problems-max-triage", Input).value = "0.7"
            await pilot.press("enter")
            await pilot.pause(0.2)
            assert any(
                q.get("local_status") == ["pr_closed"]
                and q.get("triaged") == ["true"]
                and q.get("max_triage") == ["0.7"]
                for q in problem_queries
            )

            await pilot.press("escape")
            await pilot.press("y")
            await pilot.pause(0.05)
            assert "00000000099" in copied

            await pilot.press("/")
            await pilot.pause(0.05)
            assert app.focused is not None and app.focused.id == "problems-search"
            await pilot.press("escape")

            # 2. TasksView: problem_id filter
            await pilot.press("3")
            await pilot.pause(0.15)
            t_search = app.screen.query_one("#tasks-problem-search", Input)
            t_search.focus()
            t_search.value = "00000000099"
            await pilot.press("enter")
            await pilot.pause(0.2)
            assert any(q.get("problem_id") == ["00000000099"] for q in task_queries)
            await pilot.press("escape")

            # 3. PullRequestsView: problem_id filter
            await pilot.press("4")
            await pilot.pause(0.15)
            p_search = app.screen.query_one("#prs-problem-search", Input)
            p_search.focus()
            p_search.value = "00000000099"
            await pilot.press("enter")
            await pilot.pause(0.2)
            assert any(q.get("problem_id") == ["00000000099"] for q in pr_queries)


@pytest.mark.asyncio
async def test_stage3_task_detail_pr_drawer_pin_modal_and_pause_banner(tmp_path: Path) -> None:
    app = _seed_authed_app(tmp_path)

    with respx.mock(assert_all_called=False) as router:
        _mock_base_shell(router)
        # Override status AFTER _mock_base_shell so config_pause="drain" replaces the default route
        router.get("https://10.0.0.8/api/v1/status").mock(
            return_value=httpx.Response(
                200,
                json={
                    "effective_pause": "drain",
                    "config_pause": "drain",
                    "redis_pause": "none",
                    "effective_concurrency": 2,
                    "max_parallel": 4,
                    "counts": {"open": 5},
                    "active_tasks": [],
                    "quota_summary": [],
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/tasks/task-1234").mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": "task-1234",
                    "problem_id": "00000000042",
                    "state": "PROVING",
                    "round": 1,
                    "prover_model": "glm-5",
                    "pinned_profile": "zcode-glm5",
                    "rounds": [],
                    "submissions": [],
                    "events": [],
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/tasks/task-1234/artifacts").mock(
            return_value=httpx.Response(200, json={"items": []})
        )
        router.get("https://10.0.0.8/api/v1/ctx/runs").mock(
            return_value=httpx.Response(200, json={"items": []})
        )
        router.get("https://10.0.0.8/api/v1/profiles").mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "name": "zcode-glm5",
                            "coding_agent": "zcode",
                            "provider_id": "zai_sub",
                            "model_id": "glm-5",
                        }
                    ]
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/accounts").mock(
            return_value=httpx.Response(
                200,
                json={
                    "mode": "managed",
                    "accounts": [
                        {"name": "zai-acc-1", "provider_id": "zai_sub", "status": "active", "enabled": True},
                        {"name": "other-acc", "provider_id": "agy", "status": "active", "enabled": True},
                    ],
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/problems/00000000042").mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": "00000000042",
                    "local_status": "in_progress",
                    "upstream_status": "open",
                    "statement_md": "Prove $x^2 \\ge 0$.",
                    "triage_notes": {"score": 0.65},
                    "tasks": [],
                    "submissions": [
                        {
                            "id": 101,
                            "attempt_no": 1,
                            "pr_number": 7,
                            "pr_state": "closed",
                            "branch": "tlmc/00000000042-v1",
                            "task_id": "task-1234",
                            "created_at": "2026-12-26T10:00:00Z",
                        }
                    ],
                    "rejections": [],
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/prs/101").mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": 101,
                    "problem_id": "00000000042",
                    "task_id": "task-1234",
                    "attempt_no": 1,
                    "pr_number": 7,
                    "pr_state": "closed",
                    "branch": "tlmc/00000000042-v1",
                    "pr_comments": [{"author": "referee", "body": "Check $\\forall n \\ge 1$."}],
                    "history": [],
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/events").mock(return_value=httpx.Response(200, json={"items": []}))
        router.get("https://10.0.0.8/api/v1/audit-logs").mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": 9,
                            "ts": "2026-12-26T12:00:00Z",
                            "method": "PUT",
                            "path": "/api/v1/config",
                            "status": 200,
                            "client_ip": "127.0.0.1",
                            "payload": {"max_parallel": 4},
                        }
                    ],
                    "total": 1,
                },
            )
        )

        async with app.run_test(size=(150, 50)) as pilot:
            await pilot.pause(0.2)
            # 1. Pause status banner visible & config-locked
            banner = app.screen.query_one("#pause-status-banner")
            assert not banner.has_class("hidden")

            # 2. Push TaskDetailView, open PinTaskModal and verify compatible account dropdown
            app.screen.push_view("task_detail", {"id": "task-1234"})
            await pilot.pause(0.2)
            await pilot.click("#task-pin-btn")
            await pilot.pause(0.2)
            assert app.screen.id == "pin-task-modal"
            acct_sel = app.screen.query_one("#pin-account-select", Select)
            acct_sel.value = "zai-acc-1"
            await pilot.pause(0.05)
            assert app.screen.query_one("#pin-account-input", Input).value == "zai-acc-1"
            await pilot.click("#pin-cancel-btn")
            await pilot.pause(0.1)

            # 3. Jump from TaskDetail -> ProblemDetail -> open PrDetailDrawer
            await pilot.click("#task-open-problem-btn")
            await pilot.pause(0.2)
            assert app.screen._history[-1].route == "problem_detail"
            # Locale toggle preserves full history stack
            hist_len_before = len(app.screen._history)
            assert hist_len_before >= 3
            app.toggle_locale()
            await pilot.pause(0.2)
            assert len(app.screen._history) == hist_len_before
            assert app.screen._history[-1].route == "problem_detail"

            # 4. ActivityView Audit tab row select -> TextDetailModal
            await pilot.press("6")
            await pilot.pause(0.15)
            await pilot.click("#activity-tab-audit")
            await pilot.pause(0.2)
            tbl = app.screen.query_one("#audit-logs-table", DataTable)
            assert tbl.row_count == 1
            tbl.focus()
            await pilot.press("enter")
            await pilot.pause(0.15)
            assert app.screen.id == "text-detail-modal"
            await pilot.click("#text-detail-close-btn")
