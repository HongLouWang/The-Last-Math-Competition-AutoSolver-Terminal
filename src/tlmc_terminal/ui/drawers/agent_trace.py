"""Reusable AgentTracePane (live streaming + 6-bucket metrics) and single-run AgentRunTraceDrawer."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

from rich.text import Text
from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Static

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.i18n.translator import Translator
from tlmc_terminal.ui.widgets.pager import DataTablePager
from tlmc_terminal.utils.formatting import format_duration

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp

_STEP_KINDS = ("all", "thinking", "text", "tool_call", "tool_result")
_KIND_STYLE: dict[str, str] = {
    "thinking": "bold #c084fc",
    "text": "bold #38bdf8",
    "tool_call": "bold #fbbf24",
    "tool_result": "bold #34d399",
}


def _fmt_tokens(val: int | None) -> str:
    if val is None:
        return "-"
    if val >= 1_000_000:
        s = f"{val / 1_000_000:.2f}"
        return (s.rstrip("0").rstrip(".") + "M") if "." in s else f"{val / 1_000_000:.0f}M"
    if val >= 1_000:
        if val % 1_000 == 0:
            return f"{val // 1_000}k"
        return f"{val / 1_000:.1f}k"
    return str(val)


def _format_six_bucket_summary(run: dict[str, Any], tr: Translator | None = None) -> str:
    lbl_in = tr.t("trace.in") if tr else "in"
    lbl_out = tr.t("trace.out") if tr else "out"
    lbl_hit = tr.t("trace.hit") if tr else "hit"
    lbl_miss = tr.t("trace.miss") if tr else "miss"
    lbl_w30 = tr.t("trace.w30m") if tr else "w30m"
    lbl_w12 = tr.t("trace.w12h") if tr else "w12h"
    parts = [
        f"{lbl_in}: {_fmt_tokens(run.get('input_tokens'))}",
        f"{lbl_out}: {_fmt_tokens(run.get('output_tokens'))}",
        f"{lbl_hit}: {_fmt_tokens(run.get('cache_hit_tokens'))}",
        f"{lbl_miss}: {_fmt_tokens(run.get('cache_miss_tokens'))}",
        f"{lbl_w30}: {_fmt_tokens(run.get('cache_write_30m_tokens'))}",
        f"{lbl_w12}: {_fmt_tokens(run.get('cache_write_12h_tokens'))}",
    ]
    cost = run.get("cost_usd")
    if cost is not None:
        c = float(cost)
        parts.append(f"${c:.4f}" if c < 1.0 else f"${c:.2f}")
    return " · ".join(parts)


def _format_step_metrics(step: dict[str, Any], tr: Translator | None = None) -> str:
    pairs = [
        (tr.t("trace.in") if tr else "in", step.get("input_tokens")),
        (tr.t("trace.out") if tr else "out", step.get("output_tokens")),
        (tr.t("trace.hit") if tr else "hit", step.get("cache_hit_tokens")),
        (tr.t("trace.miss") if tr else "miss", step.get("cache_miss_tokens")),
        (tr.t("trace.w30m") if tr else "w30m", step.get("cache_write_30m_tokens")),
        (tr.t("trace.w12h") if tr else "w12h", step.get("cache_write_12h_tokens")),
    ]
    shown = [f"{k}:{_fmt_tokens(v)}" for k, v in pairs if v is not None]
    if step.get("duration_ms") is not None:
        ms = int(step["duration_ms"])
        shown.append(f"{ms}ms" if ms < 1000 else f"{ms / 1000:.1f}s")
    if step.get("cost_usd") is not None:
        c = float(step["cost_usd"])
        shown.append(f"${c:.4f}" if c < 1.0 else f"${c:.2f}")
    return (" · " + " ".join(shown)) if shown else ""


class AgentTracePane(Vertical):
    """Multi-run or single-run agent step inspector with live streaming, kind filtering, and copy."""

    def __init__(
        self,
        *,
        task_id: str | None = None,
        initial_run_id: int | None = None,
        highlight_step_idx: int | None = None,
        single_run_only: bool = False,
        id: str | None = None,
    ) -> None:
        super().__init__(id=id or "agent-trace-pane")
        self._task_id = task_id
        self._selected_run_id = initial_run_id
        self._highlight_step_idx = highlight_step_idx
        self._single_run_only = single_run_only
        self._kind_filter = "all"
        self._offset = 0
        self._limit = 100
        self._runs: list[dict[str, Any]] = []
        self._active_run_meta: dict[str, Any] = {}
        self._step_contents: dict[int, str] = {}
        self._has_running = False

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        if not self._single_run_only:
            with Vertical(classes="card"):
                with Horizontal(classes="row gap-1"):
                    yield Static(tr.t("trace.runsTitle"), classes="section-title")
                    yield Button(tr.t("telemetry.refresh"), id="trace-refresh-btn")
                yield Horizontal(id="trace-runs-row", classes="row gap-1")
        else:
            with Horizontal(classes="row gap-1"):
                yield Button(tr.t("telemetry.refresh"), id="trace-refresh-btn")
        yield Static("", id="trace-run-summary", classes="muted", markup=False)
        with Horizontal(classes="row gap-1"):
            for k in _STEP_KINDS:
                cls = "pill-btn active-pill" if k == self._kind_filter else "pill-btn"
                yield Button(k, id=f"trace-kind-{k}", classes=cls)
        yield Vertical(id="trace-steps-body")
        yield DataTablePager(limit=self._limit, id="trace-steps-pager")

    def on_mount(self) -> None:
        self.refresh_data()
        self.set_interval(4.0, self._poll_runs_tick)
        self.set_interval(3.0, self._poll_steps_tick)
        self.set_interval(1.0, self._tick_running_stopwatch)

    def refresh_data(self) -> None:
        if self._single_run_only:
            if self._selected_run_id is not None:
                self._load_steps()
        else:
            self._load_runs()

    def _auto_poll_enabled(self) -> bool:
        store = self.tlmc_app.telemetry
        return store is None or store.auto_poll

    def _poll_runs_tick(self) -> None:
        if not self._single_run_only and self._has_running and self._auto_poll_enabled():
            self._load_runs()

    def _poll_steps_tick(self) -> None:
        if self._active_run_meta.get("running") and self._auto_poll_enabled():
            self._load_steps()

    def _tick_running_stopwatch(self) -> None:
        if self._active_run_meta.get("running") and self.is_mounted:
            self._update_summary_label(self._active_run_meta)

    def _update_summary_label(self, run: dict[str, Any]) -> None:
        tr = self.tlmc_app.translator
        tok_str = _format_six_bucket_summary(run, tr)
        acct = run.get("account_name") or run.get("account_name_snapshot")
        acct_s = f" · @{acct}" if acct else ""
        dur_s = f" · {format_duration(run.get('started_at'), run.get('ended_at'))}" if run.get("started_at") else ""
        steps_s = f" · {run.get('step_count', 0)} steps" if run.get("step_count") is not None else ""
        flags: list[str] = []
        if run.get("running"):
            flags.append("[RUNNING]")
        if run.get("live"):
            flags.append("[LIVE]")
        if run.get("exit_code") is not None:
            flags.append(f"exit={run['exit_code']}")
        if not run.get("archived", True):
            flags.append("[UNARCHIVED]")
        flag_s = (" " + " ".join(flags)) if flags else ""
        self.query_one("#trace-run-summary", Static).update(
            f"Run #{run.get('id', self._selected_run_id)} · {run.get('agent', '-')}/{run.get('role', '-')}{acct_s}{dur_s}{steps_s} · {tok_str}{flag_s}"
        )

    @work(exclusive=True, group="trace_runs")
    async def _load_runs(self) -> None:
        client = self.tlmc_app.api_client
        if client is None or not self._task_id:
            return
        try:
            resp = await client.api_json("GET", f"ctx/runs?task_id={self._task_id}&limit=50")
        except ApiError as exc:
            await self.query_one("#trace-steps-body", Vertical).mount(
                Static(f"Error: {exc.detail or exc.code}", markup=False)
            )
            return
        self._runs = list(resp.get("items") or [])
        self._has_running = any(bool(r.get("running")) for r in self._runs)
        row = self.query_one("#trace-runs-row", Horizontal)
        await row.remove_children()
        if not self._runs:
            await row.mount(Static(self.tlmc_app.translator.t("trace.noRuns"), classes="muted"))
            return
        if self._selected_run_id is None or not any(r.get("id") == self._selected_run_id for r in self._runs):
            self._selected_run_id = int(self._runs[0]["id"])
        for run in self._runs:
            rid = int(run["id"])
            rn = f" R{run['round_n']}" if run.get("round_n") is not None else ""
            live_mark = " ●" if run.get("running") else ""
            exit_mark = f" (e={run['exit_code']})" if run.get("exit_code") not in (None, 0) else ""
            cls = "pill-btn active-pill" if rid == self._selected_run_id else "pill-btn"
            await row.mount(
                Button(
                    f"#{rid}{rn} {run.get('agent')}/{run.get('role')}{live_mark}{exit_mark}",
                    id=f"trace-run-btn-{rid}",
                    classes=cls,
                )
            )
        self._load_steps()

    @work(exclusive=True, group="trace_steps")
    async def _load_steps(self) -> None:
        client = self.tlmc_app.api_client
        if client is None or self._selected_run_id is None:
            return
        qs: dict[str, Any] = {"limit": self._limit, "offset": self._offset}
        if self._kind_filter != "all":
            qs["kind"] = self._kind_filter
        try:
            resp = await client.api_json("GET", f"ctx/runs/{self._selected_run_id}/steps?{urlencode(qs)}")
        except ApiError as exc:
            body = self.query_one("#trace-steps-body", Vertical)
            await body.remove_children()
            await body.mount(Static(f"Error: {exc.detail or exc.code}", classes="card-err", markup=False))
            return
        run = dict(resp.get("run") or {})
        self._active_run_meta = run
        self._has_running = self._has_running or bool(run.get("running"))
        self._update_summary_label(run)
        items = list(resp.get("items") or [])
        body = self.query_one("#trace-steps-body", Vertical)
        await body.remove_children()
        self._step_contents.clear()
        tr = self.tlmc_app.translator
        if not items:
            empty_msg = tr.t("trace.emptyRunning") if run.get("running") else tr.t("trace.noSteps")
            await body.mount(Static(empty_msg, classes="muted"))
        highlight_card: Vertical | None = None
        for step in items:
            sidx = int(step.get("step_idx", 0))
            content = str(step.get("content") or "")
            self._step_contents[sidx] = content
            is_hl = self._highlight_step_idx is not None and sidx == self._highlight_step_idx
            kind = str(step.get("kind") or "")
            hdr_text = Text()
            hdr_text.append(f"#{sidx} ", style="bold")
            hdr_text.append(f"[{kind}]", style=_KIND_STYLE.get(kind, "dim"))
            ts = str(step.get("ts") or "")[:19].replace("T", " ")
            if ts:
                hdr_text.append(f" {ts}", style="dim")
            if step.get("truncated"):
                hdr_text.append(" [TRUNCATED]", style="bold #fbbf24")
            step_metrics = _format_step_metrics(step, tr)
            if step_metrics:
                hdr_text.append(step_metrics, style="dim")
            card = Vertical(
                Horizontal(
                    Static(hdr_text),
                    Button(tr.t("common.copy"), id=f"trace-copy-step-{sidx}"),
                    classes="row gap-1",
                ),
                Static(content, markup=False),
                classes="card-ready" if is_hl else "card",
                id=f"trace-step-{sidx}",
            )
            await body.mount(card)
            if is_hl:
                highlight_card = card
        if highlight_card is not None:
            self.call_after_refresh(highlight_card.scroll_visible, animate=False)
        self.query_one("#trace-steps-pager", DataTablePager).update_state(
            offset=self._offset, limit=self._limit, total=int(resp.get("total", len(items)))
        )

    def on_data_table_pager_page_changed(self, event: DataTablePager.PageChanged) -> None:
        self._offset = event.offset
        self._load_steps()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "trace-refresh-btn":
            event.stop()
            self.refresh_data()
        elif bid.startswith("trace-copy-step-"):
            event.stop()
            sidx = int(bid.removeprefix("trace-copy-step-"))
            if sidx in self._step_contents:
                self.tlmc_app.copy_text(self._step_contents[sidx])
        elif bid.startswith("trace-run-btn-"):
            event.stop()
            self._selected_run_id = int(bid.removeprefix("trace-run-btn-"))
            self._offset = 0
            for run in self._runs:
                rid = int(run["id"])
                b = self.query_one(f"#trace-run-btn-{rid}", Button)
                if rid == self._selected_run_id:
                    b.add_class("active-pill")
                else:
                    b.remove_class("active-pill")
            self._load_steps()
        elif bid.startswith("trace-kind-"):
            event.stop()
            self._kind_filter = bid.removeprefix("trace-kind-")
            self._offset = 0
            for k in _STEP_KINDS:
                b = self.query_one(f"#trace-kind-{k}", Button)
                if k == self._kind_filter:
                    b.add_class("active-pill")
                else:
                    b.remove_class("active-pill")
            self._load_steps()


class AgentRunTraceDrawer(ModalScreen[None]):
    """Right-docked single-run Agent Trace drawer (opened from TriageDiagnosticsCard)."""

    BINDINGS = [("escape", "dismiss", "Close")]

    def __init__(
        self,
        run_id: int,
        *,
        title: str | None = None,
        highlight_step_idx: int | None = None,
    ) -> None:
        super().__init__(id="agent-run-trace-drawer")
        self._run_id = run_id
        self._title = title
        self._highlight_step_idx = highlight_step_idx

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        heading = self._title or tr.t("trace.drawerTitle", id=self._run_id)
        with Vertical(classes="drawer-card"):
            with Horizontal(classes="row gap-1"):
                yield Static(heading, classes="section-title", markup=False)
                yield Button(tr.t("common.close"), id="trace-drawer-close")
            yield AgentTracePane(
                initial_run_id=self._run_id,
                highlight_step_idx=self._highlight_step_idx,
                single_run_only=True,
                id="drawer-agent-trace-pane",
            )

    def refresh_data(self) -> None:
        self.query_one("#drawer-agent-trace-pane", AgentTracePane).refresh_data()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "trace-drawer-close":
            self.dismiss(None)
