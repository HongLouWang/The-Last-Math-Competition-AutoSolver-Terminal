from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from tests.test_tui_overview_and_prs import _seed_authed_app
from tlmc_terminal.i18n.en import EN_MESSAGES
from tlmc_terminal.i18n.zh import ZH_MESSAGES
from tlmc_terminal.ui.shell import PRIMARY_ROUTES, AppShellScreen
from tlmc_terminal.ui.views.stats import build_stats_path, local_tz_name, sparkline

_METRICS = {"runs": 2, "input_tokens": 300, "output_tokens": 50, "total_tokens": 350, "cache_hit_tokens": 50,
            "cache_miss_tokens": 5, "cache_write_30m_tokens": 1, "cache_write_12h_tokens": 2, "cost_usd": 0.5,
            "llm_calls": 4, "tool_calls": 2, "duration_s": 600.0, "runs_without_call_counts": 1, "runs_without_tokens": 0}
_CLASSES = {"proved": 3, "disproved": 2, "unprovable": 1, "no_conclusion": 1, "in_progress": 0,
            "unprovable_by_category": {"ill_defined": 1}}
PAYLOAD = {
    "generated_at": "2026-12-29T08:00:00Z", "cached": False,
    "window": {"range": "all", "since": None, "until": None, "tz": "UTC"},
    "outcomes": {
        "problems_total": 10, "problems_attempted": 7, "problems_never_attempted": 3,
        "by_problem": _CLASSES, "by_task": _CLASSES,
        "triage": {"scored": 8, "missing": 1, "untriaged": 1, "batches": 2, "failed_batches": 0,
                   "histogram": [{"lo": i / 10, "hi": (i + 1) / 10, "count": 1} for i in range(10)]},
        "review": {"reviewed_rounds": 4, "accepted_rounds": 2, "round_pass_rate": 0.5, "reviewed_tasks": 3,
                   "accepted_tasks": 2, "task_pass_rate": 0.6667, "avg_rounds_to_accept": 1.5, "avg_rounds_all": 2.0},
        "prs": {"submitted": 3, "open": 1, "merged": 1, "closed": 1, "rework_submissions": 1, "rejections": 1,
                "problems_merged": 1},
        "success": {"by_model": [{"key": "glm-5", "tasks": 5, "proved": 3, "disproved": 1, "unprovable": 1,
                                  "no_conclusion": 0, "success_rate": 0.8}], "by_agent": []},
    },
    "usage": {
        "totals": _METRICS,
        "per_task": {"tasks": 1, "avg_total_tokens": 350.0, "avg_cost_usd": 0.5, "avg_duration_s": 600.0,
                     "avg_llm_calls": 4.0, "avg_tool_calls": 2.0},
        "breakdowns": {"model": [{"key": "glm-5", **_METRICS}], "coding_agent": [], "role": [], "provider": [],
                       "account": [], "agent_profile": []},
        "daily": [{"day": "2026-12-28", "runs": 0, "total_tokens": 0, "cache_hit_tokens": 0, "cost_usd": 0.0},
                  {"day": "2026-12-29", "runs": 2, "total_tokens": 350, "cache_hit_tokens": 50, "cost_usd": 0.5}],
    },
}


def test_helpers():
    assert build_stats_path("7d", "Asia/Shanghai") == "stats?range=7d&tz=Asia%2FShanghai"
    assert build_stats_path("custom", "UTC", since="2026-12-01T00:00:00Z", fresh=True) == (
        "stats?range=custom&since=2026-12-01T00%3A00%3A00Z&tz=UTC&fresh=true"
    )
    assert build_stats_path("all", "UTC", since="x") == "stats?range=all&tz=UTC"
    assert sparkline([0, 1, 2, 4]) == "▁▂▄█"
    assert sparkline([0, 0]) == "▁▁"
    assert sparkline([]) == ""
    assert local_tz_name()


def test_stats_route_registered_and_i18n_parity():
    assert ("s", "stats", "nav.stats", "monitor") in PRIMARY_ROUTES
    keys = {b[0] for b in AppShellScreen.BINDINGS}
    assert "s" in keys
    stats_keys = {k for k in EN_MESSAGES if k.startswith("stats.") or k == "nav.stats"}
    assert stats_keys and stats_keys <= set(ZH_MESSAGES)
    assert "Statistics" in EN_MESSAGES["help.body"]
    assert "统计" in ZH_MESSAGES["help.body"]


@pytest.mark.asyncio
async def test_stats_view_ranges_and_refresh(tmp_path: Path) -> None:
    app = _seed_authed_app(tmp_path)
    with respx.mock(assert_all_called=False) as router:
        router.get("https://10.0.0.8/api/auth/me").mock(return_value=httpx.Response(200, json={"ok": True}))
        router.get("https://10.0.0.8/healthz").mock(return_value=httpx.Response(
            200, json={"status": "ok", "service": "tlmc-autosolver-dashboard-server", "timestamp_utc": "2026-12-29T08:00:00Z"}))
        router.get("https://10.0.0.8/api/v1/status").mock(return_value=httpx.Response(
            200, json={"effective_pause": "none", "config_pause": "none", "redis_pause": "none", "dry_run": True,
                       "problems": {}, "tasks": {}, "running": []}))
        router.get("https://10.0.0.8/api/v1/quota").mock(return_value=httpx.Response(200, json={"mode": "managed", "slots": {}, "accounts": []}))
        router.get("https://10.0.0.8/api/v1/events").mock(return_value=httpx.Response(200, json={"items": [], "next_after_id": 0}))
        stats_route = router.get(url__regex=r"https://10\.0\.0\.8/api/v1/stats\?.*").mock(
            return_value=httpx.Response(200, json=PAYLOAD))

        async with app.run_test(size=(160, 50)) as pilot:
            await pilot.pause()
            await pilot.press("s")
            await pilot.pause(0.3)
            assert stats_route.called
            assert "range=all" in str(stats_route.calls.last.request.url)
            assert "fresh" not in str(stats_route.calls.last.request.url)
            outcomes = app.screen.query_one("#stats-outcomes").render()
            assert "Proved" in str(outcomes) and "3" in str(outcomes)
            usage = str(app.screen.query_one("#stats-usage").render())
            assert "LLM calls 4" in usage and "tool calls 2" in usage

            for key, expected in (("w", "range=7d"), ("h", "range=24h"), ("m", "range=30d"), ("a", "range=all")):
                await pilot.press(key)
                await pilot.pause(0.3)
                assert expected in str(stats_route.calls.last.request.url)

            await pilot.press("w")
            await pilot.pause(0.3)
            await pilot.press("r")
            await pilot.pause(0.3)
            last = str(stats_route.calls.last.request.url)
            assert "range=7d" in last and "fresh=true" in last

            await pilot.press("c")
            await pilot.pause(0.2)
            from tlmc_terminal.ui.modals.stats_range_modal import StatsRangeModal

            assert isinstance(app.screen, StatsRangeModal)
            from textual.widgets import Input

            app.screen.query_one("#stats-since", Input).value = "2026-12-01T00:00:00Z"
            await pilot.click("#stats-apply")
            await pilot.pause(0.3)
            last = str(stats_route.calls.last.request.url)
            assert "range=custom" in last and "since=2026-12-01T00%3A00%3A00Z" in last
