"""Stage 1 (P0) regression tests for protocol enums, OAuth polling, chart ordering, DOM safety, and fault isolation."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx

from tests.test_tui_overview_and_prs import _seed_authed_app
from tlmc_terminal.i18n.translator import Translator
from tlmc_terminal.types import METERED_WIRE_PROTOCOLS, PROVIDER_PROTOCOLS, TASK_STATES
from tlmc_terminal.utils.formatting import safe_dom_id


def test_stage1_protocol_and_state_enums_match_backend() -> None:
    assert PROVIDER_PROTOCOLS == ("openai_chat", "openai_responses", "anthropic_messages", "gemini")
    assert METERED_WIRE_PROTOCOLS == PROVIDER_PROTOCOLS
    assert "FAILED_BUDGET" in TASK_STATES
    assert "FAILED_CRASH" in TASK_STATES
    assert "FAILED_CHECKS" not in TASK_STATES
    assert "FAILED_REVIEW" not in TASK_STATES

    tr_zh = Translator("zh")
    assert tr_zh.format_status("FAILED_BUDGET") == "预算耗尽"
    assert tr_zh.format_status("FAILED_CRASH") == "崩溃失败"
    assert tr_zh.format_status("pr_closed") == "PR 已关闭"
    assert safe_dom_id("acct-details-", "zai.prod.1") == "acct-details-zai__prod__1"
    assert safe_dom_id("acct-details-", "zcode-1") == "acct-details-zcode-1"


@pytest.mark.asyncio
async def test_stage1_p0_context_duplicate_problem_ids_and_rework_has_rejection_and_system_isolation(
    tmp_path: Path,
) -> None:
    app = _seed_authed_app(tmp_path)
    rework_urls: list[str] = []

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
            return_value=httpx.Response(
                200,
                json={
                    "items": [
                        {"id": 1, "type": "old_ev", "payload": {"msg": "[simp]"}, "ts": "2026-12-20T00:00:00Z"},
                        {"id": 99, "type": "new_ev", "payload": {"msg": "[/broken]"}, "ts": "2026-12-26T00:00:00Z"},
                    ],
                    "next_after_id": 99,
                },
            )
        )
        # Context search returns 2 hits for the SAME problem_id (previously crashed with DuplicateIds)
        router.get("https://10.0.0.8/api/v1/ctx/search").mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [
                        {"run_id": 10, "step_idx": 1, "kind": "thinking", "agent": "opencode", "role": "prover", "problem_id": "00000000009", "task_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa", "round_n": 1, "snippet": "First <<hit>>"},
                        {"run_id": 10, "step_idx": 2, "kind": "text", "agent": "opencode", "role": "prover", "problem_id": "00000000009", "task_id": "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa", "round_n": 1, "snippet": "Second <<hit>>"},
                    ]
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/rework/settings").mock(
            return_value=httpx.Response(200, json={"settings": {"mode": "manual", "detect": "closed", "resubmit_strategy": "new_pr", "max_submissions_per_problem": 5, "poll_minutes": 10}, "rejections": {"pending": 1}})
        )

        def on_prs(request: httpx.Request) -> httpx.Response:
            rework_urls.append(str(request.url))
            return httpx.Response(200, json={"items": [], "total": 0, "limit": 50, "offset": 0})

        router.get("https://10.0.0.8/api/v1/prs").mock(side_effect=on_prs)

        # System health fails with 503, but auth/sessions MUST still load!
        router.get("https://10.0.0.8/api/v1/system/health").mock(
            return_value=httpx.Response(503, json={"error": "control_down", "detail": "redis timeout"})
        )
        router.get("https://10.0.0.8/api/v1/sync-runs").mock(
            return_value=httpx.Response(503, json={"error": "control_down", "detail": "redis timeout"})
        )
        router.get("https://10.0.0.8/api/auth/sessions").mock(
            return_value=httpx.Response(
                200,
                json={"items": [{"id": 7, "created_at": "2026-12-26T00:00:00Z", "last_seen_at": "2026-12-26T01:00:00Z", "expires_at": "2027-01-26T00:00:00Z", "ip": "127.0.0.1", "revoked": False, "is_current": True}]},
            )
        )

        # Routing with dotted account name & OAuth state polling
        router.get("https://10.0.0.8/api/v1/routing/capabilities").mock(
            return_value=httpx.Response(200, json={"agents": {}, "builtin_providers": [], "metered_presets": []})
        )
        router.get("https://10.0.0.8/api/v1/providers").mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [
                        {"id": "agy", "display_name": "Antigravity", "kind": "subscription", "is_builtin": True, "protocol": "agy", "models": []},
                        {"id": "zai_sub", "display_name": "z.ai", "kind": "subscription", "is_builtin": True, "protocol": "zai_sub", "models": []},
                    ]
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/accounts").mock(
            return_value=httpx.Response(
                200,
                json={"mode": "managed", "accounts": [{"id": "a1", "name": "zai.prod.1", "provider_id": "zai_sub", "provider_kind": "subscription", "auth_method": "coding_plan_key", "status": "active", "priority": 100, "max_concurrent": 2, "active_leases": 0}]},
            )
        )
        router.get("https://10.0.0.8/api/v1/profiles").mock(return_value=httpx.Response(200, json={"items": []}))
        router.get("https://10.0.0.8/api/v1/roles").mock(return_value=httpx.Response(200, json={"items": []}))
        router.get("https://10.0.0.8/api/v1/config").mock(return_value=httpx.Response(200, json={"review": {"independence": "distinct_provider"}}))

        async with app.run_test(size=(140, 44)) as pilot:
            await pilot.pause(0.2)
            # Overview recent events should be descending (99 before 1)
            ov = app.screen.query_one("#overview-view")
            assert [e["id"] for e in ov._recent_events] == [99, 1]

            # Context search with duplicate problem_id must not crash & supports opencode
            await pilot.press("5")
            await pilot.pause(0.15)
            app.screen.query_one("#ctx-filter-agent").value = "opencode"
            app.screen.query_one("#ctx-search-q").value = "hit"
            await pilot.click("#ctx-search-submit")
            await pilot.pause(0.15)
            assert app.screen.query_one("#ctx-open-problem-10-1") is not None
            assert app.screen.query_one("#ctx-open-problem-10-2") is not None

            # Rework view must send has_rejection=true
            await pilot.press("8")
            await pilot.pause(0.15)
            assert any("has_rejection=true" in u for u in rework_urls)

            # System view must still render auth sessions when control health returns 503
            await pilot.press("9")
            await pilot.pause(0.15)
            assert len(app.screen.query_one("#sys-sessions-table").rows) == 1

            # Routing view with dotted account name must not crash with BadIdentifier
            await pilot.press("7")
            await pilot.pause(0.15)
            assert app.screen.query_one("#acct-details-zai__prod__1") is not None

            # Profile modal must NOT default zcode to proprietary 'agy'
            await pilot.click("#--content-tab-tab-profiles")
            await pilot.pause(0.1)
            await pilot.click("#btn-add-profile")
            await pilot.pause(0.15)
            assert app.screen.query_one("#prof-provider-select").value == "zai_sub"


@pytest.mark.asyncio
async def test_stage1_oauth_polls_state_field_and_displays_user_code(tmp_path: Path) -> None:
    app = _seed_authed_app(tmp_path)
    start_payloads: list[dict] = []

    with respx.mock(assert_all_called=False) as router:
        router.get("https://10.0.0.8/api/auth/me").mock(return_value=httpx.Response(200, json={"ok": True}))
        router.get("https://10.0.0.8/healthz").mock(
            return_value=httpx.Response(200, json={"status": "ok", "service": "tlmc-autosolver-dashboard-server", "timestamp_utc": "2026-12-26T10:00:00Z"})
        )
        router.get("https://10.0.0.8/api/v1/status").mock(
            return_value=httpx.Response(200, json={"effective_pause": "none", "config_pause": "none", "redis_pause": "none", "dry_run": True, "problems": {}, "tasks": {}, "running": []})
        )
        router.get("https://10.0.0.8/api/v1/quota").mock(return_value=httpx.Response(200, json={"mode": "managed", "slots": {}, "accounts": []}))
        router.get("https://10.0.0.8/api/v1/events").mock(return_value=httpx.Response(200, json={"items": [], "next_after_id": 0}))
        router.get("https://10.0.0.8/api/v1/routing/capabilities").mock(return_value=httpx.Response(200, json={"agents": {}, "builtin_providers": [], "metered_presets": []}))
        router.get("https://10.0.0.8/api/v1/providers").mock(
            return_value=httpx.Response(200, json={"items": [{"id": "codex_sub", "display_name": "Codex", "kind": "subscription", "is_builtin": True, "protocol": "codex_sub", "models": []}]})
        )
        router.get("https://10.0.0.8/api/v1/accounts").mock(return_value=httpx.Response(200, json={"mode": "managed", "accounts": []}))
        router.get("https://10.0.0.8/api/v1/profiles").mock(return_value=httpx.Response(200, json={"items": []}))
        router.get("https://10.0.0.8/api/v1/roles").mock(return_value=httpx.Response(200, json={"items": []}))
        router.get("https://10.0.0.8/api/v1/config").mock(return_value=httpx.Response(200, json={"review": {"independence": "distinct_provider"}}))

        def on_start(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            start_payloads.append(body)
            return httpx.Response(
                200,
                json={"session_id": "sid-1", "state": "running", "auth_url": "https://auth.example.com/device", "user_code": "ABCD-1234", "output": "Waiting for browser..."},
            )

        router.post("https://10.0.0.8/api/v1/accounts/login/start").mock(side_effect=on_start)
        router.get("https://10.0.0.8/api/v1/accounts/login/sid-1").mock(
            return_value=httpx.Response(200, json={"session_id": "sid-1", "state": "succeeded"})
        )

        async with app.run_test(size=(140, 44)) as pilot:
            await pilot.pause(0.15)
            await pilot.press("7")
            await pilot.pause(0.15)
            await pilot.click("#--content-tab-tab-accounts")
            await pilot.pause(0.1)
            await pilot.click("#btn-add-account")
            await pilot.pause(0.15)
            app.screen.query_one("#acct-name-input").value = "codex-1"
            oauth_btn = app.screen.query_one("#acct-start-oauth-btn")
            oauth_btn.scroll_visible(animate=False)
            await pilot.pause(0.05)
            await pilot.click("#acct-start-oauth-btn")
            await pilot.pause(0.15)
            assert len(start_payloads) == 1
            assert start_payloads[0]["overwrite"] is False
            status_txt = str(app.screen.query_one("#acct-oauth-status").render())
            assert "ABCD-1234" in status_txt
            # Poll reads state == 'succeeded' and closes modal
            await app.screen._poll_oauth_status().wait()
            await pilot.pause(0.1)
            assert app.screen.id != "account-form-modal"
