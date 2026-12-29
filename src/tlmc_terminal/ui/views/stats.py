"""StatsView: problem outcome snapshot and AI usage statistics (GET /api/v1/stats)."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

from textual import work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.widgets import DataTable, Static, TabbedContent, TabPane

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.ui.modals.stats_range_modal import StatsRangeModal
from tlmc_terminal.utils.formatting import format_compact_tokens

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp

RANGES = ("all", "24h", "7d", "30d", "custom")
DIMENSIONS = ("model", "coding_agent", "role", "provider", "account", "agent_profile")
OUTCOMES = ("proved", "disproved", "unprovable", "no_conclusion", "in_progress")
_SPARK = "▁▂▃▄▅▆▇█"


def build_stats_path(
    range_: str, tz: str, since: str | None = None, until: str | None = None, fresh: bool = False
) -> str:
    """Build the `/api/v1/` relative path for the stats endpoint; since/until only apply to custom."""
    params: list[tuple[str, str]] = [("range", range_)]
    if range_ == "custom":
        if since:
            params.append(("since", since))
        if until:
            params.append(("until", until))
    params.append(("tz", tz))
    if fresh:
        params.append(("fresh", "true"))
    return "stats?" + urlencode(params)


def sparkline(values: list[float]) -> str:
    """Render values as a Unicode block sparkline scaled to the maximum value."""
    if not values:
        return ""
    top = max(values)
    if top <= 0:
        return _SPARK[0] * len(values)
    return "".join(_SPARK[min(len(_SPARK) - 1, int(v / top * (len(_SPARK) - 1)))] for v in values)


def local_tz_name() -> str:
    """Best-effort IANA name of the local timezone, falling back to UTC."""
    env = os.environ.get("TZ", "").lstrip(":")
    if "/" in env and not env.startswith("/"):
        return env
    try:
        target = os.path.realpath("/etc/localtime")
    except OSError:
        return "UTC"
    return target.split("zoneinfo/", 1)[1] if "zoneinfo/" in target else "UTC"


def _pct(v: float | None) -> str:
    return "-" if v is None else f"{v * 100:.1f}%"


def _num(v: Any) -> str:
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.2f}".rstrip("0").rstrip(".") or "0"
    return str(v)


class StatsView(Vertical):
    """Read-only statistics: outcome snapshot plus usage filtered by a time window."""

    DEFAULT_CSS = """
    StatsView { height: auto; }
    StatsView DataTable { height: auto; max-height: 16; }
    StatsView TabbedContent { height: auto; }
    """

    BINDINGS = [
        Binding("a", "set_range('all')", "All"),
        Binding("h", "set_range('24h')", "24h"),
        Binding("w", "set_range('7d')", "7d"),
        Binding("m", "set_range('30d')", "30d"),
        Binding("c", "custom_range", "Custom"),
    ]

    def __init__(self, initial_state: dict[str, Any] | None = None) -> None:
        super().__init__(id="stats-view")
        st = initial_state or {}
        self._range: str = st.get("range") if st.get("range") in RANGES else "all"
        self._since: str | None = st.get("since")
        self._until: str | None = st.get("until")
        if self._range == "custom" and not self._since:
            self._range = "all"
        self._tz = local_tz_name()

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def export_state(self) -> dict[str, Any]:
        return {"range": self._range, "since": self._since, "until": self._until}

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        yield Static(tr.t("stats.title"), classes="section-title")
        yield Static(tr.t("stats.keys"), id="stats-keys", classes="muted")
        yield Static("", id="stats-window", classes="muted", markup=False)
        yield Static("", id="stats-outcomes", markup=False)
        yield Static("", id="stats-triage", markup=False)
        yield Static("", id="stats-review", markup=False)
        yield Static(tr.t("stats.successModel"), classes="section-title")
        yield DataTable(id="stats-success-model")
        yield Static(tr.t("stats.successAgent"), classes="section-title")
        yield DataTable(id="stats-success-agent")
        yield Static("", id="stats-usage", markup=False)
        yield Static("", id="stats-daily", markup=False)
        with TabbedContent(id="stats-dims"):
            for dim in DIMENSIONS:
                with TabPane(tr.t(f"stats.dim.{dim}"), id=f"stats-dim-{dim}"):
                    yield DataTable(id=f"stats-table-{dim}")

    def on_mount(self) -> None:
        for tid in ("#stats-success-model", "#stats-success-agent"):
            self.query_one(tid, DataTable).add_columns(
                "key", "tasks", "proved", "disproved", "unprovable", "no_conclusion", "success"
            )
        for dim in DIMENSIONS:
            self.query_one(f"#stats-table-{dim}", DataTable).add_columns(
                dim, "runs", "total", "input", "output", "cache_hit", "cache_miss", "cw30m", "cw12h",
                "cost_usd", "llm", "tools",
            )
        # Bindings bubble from the focused widget, so focus inside the view for a/h/w/m/c to work.
        self.query_one("#stats-success-model", DataTable).focus()
        self._load(fresh=False)

    def refresh_data(self) -> None:
        """Called by the shell's global `r` / F5: always bypass the server-side cache."""
        self._load(fresh=True)

    def action_set_range(self, range_: str) -> None:
        if range_ not in RANGES or range_ == "custom":
            return
        self._range = range_
        self._since = self._until = None
        self._load(fresh=False)

    def action_custom_range(self) -> None:
        def _done(result: tuple[str, str | None] | None) -> None:
            if result is None:
                return
            self._range = "custom"
            self._since, self._until = result
            self._load(fresh=False)

        self.app.push_screen(
            StatsRangeModal(self.tlmc_app.translator, since=self._since, until=self._until), _done
        )

    @work(exclusive=True, group="stats_load")
    async def _load(self, fresh: bool) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        path = build_stats_path(self._range, self._tz, self._since, self._until, fresh)
        try:
            payload = await client.api_json("GET", path)
        except ApiError as exc:
            self.app.notify(f"Statistics: {exc.code}: {exc.detail}", severity="error")
            return
        if not self.is_mounted:
            return
        try:
            self._render_payload(payload)
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            self.app.notify(f"Statistics: unexpected payload ({exc!r})", severity="error")

    def _render_payload(self, p: dict[str, Any]) -> None:
        tr = self.tlmc_app.translator
        w, o, u = p["window"], p["outcomes"], p["usage"]
        self.query_one("#stats-window", Static).update(tr.t(
            "stats.window", range=w.get("range"), since=w.get("since") or "-", until=w.get("until") or "-",
            tz=w.get("tz"), at=p.get("generated_at", "-"), cached=tr.t("stats.cached") if p.get("cached") else ""))

        bp, bt = o["by_problem"], o["by_task"]
        lines = [tr.t("stats.outcomes")]
        lines += [
            f"  {tr.t(f'stats.outcome.{k}'):<16} {bp.get(k, 0):>6}   (tasks {bt.get(k, 0)})" for k in OUTCOMES
        ]
        cats = ", ".join(f"{k}={v}" for k, v in (bp.get("unprovable_by_category") or {}).items() if v)
        if cats:
            lines.append(f"  {tr.t('stats.outcome.unprovable')}: {cats}")
        lines.append("  " + tr.t("stats.problems", attempted=o["problems_attempted"], total=o["problems_total"],
                                 never=o["problems_never_attempted"]))
        self.query_one("#stats-outcomes", Static).update("\n".join(lines))

        tri = o["triage"]
        self.query_one("#stats-triage", Static).update(
            tr.t("stats.triage", scored=tri["scored"], missing=tri["missing"], untriaged=tri["untriaged"],
                 batches=tri["batches"], failed=tri["failed_batches"])
            + "\n  " + sparkline([b["count"] for b in tri.get("histogram") or []]) + "  (0.0 → 1.0)")

        rv, prs = o["review"], o["prs"]
        self.query_one("#stats-review", Static).update(
            tr.t("stats.review", round=_pct(rv.get("round_pass_rate")), task=_pct(rv.get("task_pass_rate")),
                 to_accept=_num(rv.get("avg_rounds_to_accept")), all=_num(rv.get("avg_rounds_all")))
            + "\n" + tr.t("stats.prs", submitted=prs["submitted"], open=prs["open"], merged=prs["merged"],
                          closed=prs["closed"], rework=prs["rework_submissions"], rejections=prs["rejections"]))

        success = o.get("success") or {}
        for tid, rows in (("#stats-success-model", success.get("by_model") or []),
                          ("#stats-success-agent", success.get("by_agent") or [])):
            table = self.query_one(tid, DataTable)
            table.clear()
            for r in rows:
                table.add_row(str(r["key"]), _num(r["tasks"]), _num(r["proved"]), _num(r["disproved"]),
                              _num(r["unprovable"]), _num(r["no_conclusion"]), _pct(r.get("success_rate")))

        t, pt = u["totals"], u["per_task"]
        self.query_one("#stats-usage", Static).update(
            tr.t("stats.usage", total=format_compact_tokens(t["total_tokens"]),
                 input=format_compact_tokens(t["input_tokens"]), output=format_compact_tokens(t["output_tokens"]),
                 hit=format_compact_tokens(t["cache_hit_tokens"]), miss=format_compact_tokens(t["cache_miss_tokens"]),
                 w30=format_compact_tokens(t["cache_write_30m_tokens"]),
                 w12=format_compact_tokens(t["cache_write_12h_tokens"]), cost=f"{t['cost_usd']:.4f}",
                 runs=t["runs"], llm=_num(t.get("llm_calls")), tools=_num(t.get("tool_calls")))
            + "\n" + tr.t("stats.perTask", n=pt["tasks"], tokens=_num(pt.get("avg_total_tokens")),
                          cost=_num(pt.get("avg_cost_usd")), dur=_num(pt.get("avg_duration_s")),
                          llm=_num(pt.get("avg_llm_calls")), tools=_num(pt.get("avg_tool_calls")))
            + "\n" + tr.t("stats.footnote", nocalls=t.get("runs_without_call_counts", 0),
                          notokens=t.get("runs_without_tokens", 0)))

        daily = u.get("daily") or []
        self.query_one("#stats-daily", Static).update(tr.t(
            "stats.daily", tokens=sparkline([d["total_tokens"] for d in daily]),
            cost=sparkline([d["cost_usd"] for d in daily]), runs=sparkline([d["runs"] for d in daily])))

        breakdowns = u.get("breakdowns") or {}
        for dim in DIMENSIONS:
            table = self.query_one(f"#stats-table-{dim}", DataTable)
            table.clear()
            for r in breakdowns.get(dim) or []:
                table.add_row(
                    str(r["key"]), _num(r["runs"]), format_compact_tokens(r["total_tokens"]),
                    format_compact_tokens(r["input_tokens"]), format_compact_tokens(r["output_tokens"]),
                    format_compact_tokens(r["cache_hit_tokens"]), format_compact_tokens(r["cache_miss_tokens"]),
                    format_compact_tokens(r["cache_write_30m_tokens"]),
                    format_compact_tokens(r["cache_write_12h_tokens"]),
                    f"{r['cost_usd']:.4f}", _num(r.get("llm_calls")), _num(r.get("tool_calls")),
                )
