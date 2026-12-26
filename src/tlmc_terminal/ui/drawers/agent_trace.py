"""Reusable AgentTracePane (for TaskDetail) and single-run AgentRunTraceDrawer (for TriageDiagnostics)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Static

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.ui.widgets.pager import DataTablePager

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp

_STEP_KINDS = ("all", "thinking", "text", "tool_call", "tool_result")


def _fmt_tokens(val: int | None) -> str:
    if val is None:
        return "-"
    if val >= 1_000_000:
        return f"{val / 1_000_000:.2f}M".rstrip("0").rstrip(".") + "M" if "." in f"{val / 1_000_000:.2f}" else f"{val / 1_000_000:.0f}M"
    if val >= 1_000:
        if val % 1_000 == 0:
            return f"{val // 1_000}k"
        return f"{val / 1_000:.1f}k"
    return str(val)


def _format_six_bucket_summary(run: dict[str, Any]) -> str:
    parts = [
        f"in: {_fmt_tokens(run.get('input_tokens'))}",
        f"out: {_fmt_tokens(run.get('output_tokens'))}",
        f"hit: {_fmt_tokens(run.get('cache_hit_tokens'))}",
        f"miss: {_fmt_tokens(run.get('cache_miss_tokens'))}",
        f"w30m: {_fmt_tokens(run.get('cache_write_30m_tokens'))}",
        f"w12h: {_fmt_tokens(run.get('cache_write_12h_tokens'))}",
    ]
    cost = run.get("cost_usd")
    if cost is not None:
        parts.append(f"${float(cost):.4f}")
    return " · ".join(parts)


def _format_step_metrics(step: dict[str, Any]) -> str:
    pairs = [
        ("in", step.get("input_tokens")),
        ("out", step.get("output_tokens")),
        ("hit", step.get("cache_hit_tokens")),
        ("miss", step.get("cache_miss_tokens")),
        ("w30m", step.get("cache_write_30m_tokens")),
        ("w12h", step.get("cache_write_12h_tokens")),
    ]
    shown = [f"{k}:{_fmt_tokens(v)}" for k, v in pairs if v is not None]
    return (" · " + " ".join(shown)) if shown else ""


class AgentTracePane(Vertical):
    """Multi-run or single-run agent step inspector with kind filtering and pagination."""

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

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        if not self._single_run_only:
            with Vertical(classes="card"):
                yield Static("Agent Runs", classes="section-title")
                yield Horizontal(id="trace-runs-row", classes="row gap-1")
        yield Static("", id="trace-run-summary", classes="muted")
        with Horizontal(classes="row gap-1"):
            for k in _STEP_KINDS:
                cls = "pill-btn active-pill" if k == self._kind_filter else "pill-btn"
                yield Button(k, id=f"trace-kind-{k}", classes=cls)
        yield Vertical(id="trace-steps-body")
        yield DataTablePager(limit=self._limit, id="trace-steps-pager")

    def on_mount(self) -> None:
        if self._single_run_only:
            if self._selected_run_id is not None:
                self._load_steps()
        else:
            self._load_runs()

    @work(exclusive=True)
    async def _load_runs(self) -> None:
        client = self.tlmc_app.api_client
        if client is None or not self._task_id:
            return
        try:
            resp = await client.api_json("GET", f"ctx/runs?task_id={self._task_id}&limit=50")
        except ApiError as exc:
            self.query_one("#trace-steps-body", Vertical).mount(Static(f"Error: {exc.detail or exc.code}"))
            return
        self._runs = list(resp.get("items") or [])
        row = self.query_one("#trace-runs-row", Horizontal)
        await row.remove_children()
        if not self._runs:
            row.mount(Static("No archived agent runs.", classes="muted"))
            return
        if self._selected_run_id is None or not any(r.get("id") == self._selected_run_id for r in self._runs):
            self._selected_run_id = int(self._runs[0]["id"])
        for run in self._runs:
            rid = int(run["id"])
            rn = f" R{run['round_n']}" if run.get("round_n") is not None else ""
            cls = "pill-btn active-pill" if rid == self._selected_run_id else "pill-btn"
            row.mount(Button(f"#{rid}{rn} {run.get('agent')}/{run.get('role')}", id=f"trace-run-btn-{rid}", classes=cls))
        self._load_steps()

    @work(exclusive=True)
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
            body.remove_children()
            body.mount(Static(f"Error: {exc.detail or exc.code}", classes="card-err"))
            return
        run = resp.get("run") or {}
        tok_str = _format_six_bucket_summary(run)
        arch_tag = "" if run.get("archived", True) else " [UNARCHIVED]"
        self.query_one("#trace-run-summary", Static).update(
            f"Run #{run.get('id', self._selected_run_id)} · {run.get('agent', '-')}/{run.get('role', '-')} · {tok_str}{arch_tag}"
        )
        items = list(resp.get("items") or [])
        body = self.query_one("#trace-steps-body", Vertical)
        await body.remove_children()
        if not items:
            body.mount(Static("No steps match filter.", classes="muted"))
        for step in items:
            sidx = int(step.get("step_idx", 0))
            is_hl = self._highlight_step_idx is not None and sidx == self._highlight_step_idx
            card = Vertical(classes="card-ready" if is_hl else "card", id=f"trace-step-{sidx}")
            body.mount(card)
            step_metrics = _format_step_metrics(step)
            card.mount(
                Static(
                    f"#{sidx} [{step.get('kind', '')}] {str(step.get('ts') or '')[:19].replace('T', ' ')}{step_metrics}",
                    classes="muted",
                )
            )
            card.mount(Static(str(step.get("content") or "")))
        self.query_one("#trace-steps-pager", DataTablePager).update_state(
            offset=self._offset, limit=self._limit, total=int(resp.get("total", len(items)))
        )

    def on_data_table_pager_page_changed(self, event: DataTablePager.PageChanged) -> None:
        self._offset = event.offset
        self._load_steps()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid.startswith("trace-run-btn-"):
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

    def __init__(self, run_id: int) -> None:
        super().__init__(id="agent-run-trace-drawer")
        self._run_id = run_id

    def compose(self) -> ComposeResult:
        with Vertical(classes="drawer-card"):
            with Horizontal(classes="row gap-1"):
                yield Static(f"Agent Run #{self._run_id} Trace", classes="section-title")
                yield Button("Close", id="trace-drawer-close")
            yield AgentTracePane(initial_run_id=self._run_id, single_run_only=True)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "trace-drawer-close":
            self.dismiss(None)
