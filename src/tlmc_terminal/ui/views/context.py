"""ContextView: full-text search across archived agent_steps with deep-link jump to TaskDetail Trace."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Input, Select, Static

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.types import CODING_AGENT_IDS
from tlmc_terminal.utils.math_markdown import render_fts_highlighted_text

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp
    from tlmc_terminal.ui.shell import AppShellScreen


class ContextView(Vertical):
    """Full-text search across agent steps with <<...>> highlighting and deep-link to Trace."""

    def __init__(self, *, initial_state: dict[str, Any] | None = None) -> None:
        super().__init__(id="context-view")
        st = initial_state or {}
        self._q = str(st.get("q") or "")
        self._problem_id = str(st.get("problem_id") or "")
        self._task_id = str(st.get("task_id") or "")
        self._agent = str(st.get("agent") or "")
        self._kind = str(st.get("kind") or "")
        self._hits_map: dict[str, dict[str, Any]] = {}

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    @property
    def shell(self) -> AppShellScreen:
        return self.screen  # type: ignore[return-value]

    def export_state(self) -> dict[str, Any]:
        return {
            "q": self._q,
            "problem_id": self._problem_id,
            "task_id": self._task_id,
            "agent": self._agent,
            "kind": self._kind,
        }

    def focus_search(self) -> None:
        self.query_one("#ctx-search-q", Input).focus()

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        agent_opts = [(tr.t("context.agentAll"), ""), *((a, a) for a in CODING_AGENT_IDS)]
        kind_opts = [
            (tr.t("context.kindAll"), ""),
            ("thinking", "thinking"),
            ("text", "text"),
            ("tool_call", "tool_call"),
            ("tool_result", "tool_result"),
        ]
        yield Static(tr.t("context.title"), classes="section-title")
        with Vertical(classes="card"):
            with Horizontal(classes="row gap-1"):
                yield Input(value=self._q, placeholder=tr.t("context.searchPlaceholder"), id="ctx-search-q")
                yield Button(tr.t("context.searchButton"), id="ctx-search-submit", variant="primary")
            with Horizontal(classes="row gap-1"):
                yield Input(value=self._problem_id, placeholder=tr.t("context.problemPlaceholder"), id="ctx-filter-problem")
                yield Input(value=self._task_id, placeholder=tr.t("context.taskPlaceholder"), id="ctx-filter-task")
                yield Select(agent_opts, value=self._agent, id="ctx-filter-agent")
                yield Select(kind_opts, value=self._kind, id="ctx-filter-kind")
        yield Vertical(id="ctx-results-body")

    def on_mount(self) -> None:
        if self._q.strip():
            self._run_search()
        else:
            self._show_empty_prompt()

    def refresh_data(self) -> None:
        if self._q.strip():
            self._run_search()
        else:
            self._show_empty_prompt()

    @work(exclusive=True)
    async def _show_empty_prompt(self) -> None:
        body = self.query_one("#ctx-results-body", Vertical)
        await body.remove_children()
        self._hits_map.clear()
        await body.mount(Static(self.tlmc_app.translator.t("context.emptyPrompt"), classes="muted"))

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id in ("ctx-search-q", "ctx-filter-problem", "ctx-filter-task"):
            self._sync_and_search()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "ctx-search-submit":
            self._sync_and_search()
        elif bid.startswith("ctx-open-trace-"):
            hit = self._hits_map.get(bid)
            if hit and hit.get("task_id"):
                self.shell.push_view(
                    "task_detail",
                    {
                        "id": str(hit["task_id"]),
                        "tab": "trace",
                        "run_id": int(hit["run_id"]),
                        "step_idx": int(hit["step_idx"]),
                    },
                )
        elif bid.startswith("ctx-open-problem-"):
            pid = str(getattr(event.button, "_problem_id", "") or bid.removeprefix("ctx-open-problem-"))
            if pid:
                self.shell.push_view("problem_detail", {"id": pid})

    def _sync_and_search(self) -> None:
        self._q = self.query_one("#ctx-search-q", Input).value.strip()
        self._problem_id = self.query_one("#ctx-filter-problem", Input).value.strip()
        self._task_id = self.query_one("#ctx-filter-task", Input).value.strip()
        ag = self.query_one("#ctx-filter-agent", Select).value
        kd = self.query_one("#ctx-filter-kind", Select).value
        self._agent = "" if ag is Select.BLANK else str(ag)
        self._kind = "" if kd is Select.BLANK else str(kd)
        if self._q:
            self._run_search()
        else:
            self._show_empty_prompt()

    @work(exclusive=True)
    async def _run_search(self) -> None:
        client = self.tlmc_app.api_client
        if client is None or not self._q:
            return
        qs: dict[str, Any] = {"q": self._q}
        if self._problem_id:
            qs["problem_id"] = self._problem_id
        if self._task_id:
            qs["task_id"] = self._task_id
        if self._agent:
            qs["agent"] = self._agent
        if self._kind:
            qs["kind"] = self._kind
        body = self.query_one("#ctx-results-body", Vertical)
        await body.remove_children()
        self._hits_map.clear()
        try:
            resp = await client.api_json("GET", f"ctx/search?{urlencode(qs)}")
        except ApiError as exc:
            await body.mount(Static(f"Error: {exc.detail or exc.code}", classes="card-err"))
            return
        hits = list(resp.get("items") or [])
        if not hits:
            await body.mount(Static(self.tlmc_app.translator.t("common.empty"), classes="muted"))
            return
        tr = self.tlmc_app.translator
        for hit in hits:
            rid = int(hit["run_id"])
            sidx = int(hit["step_idx"])
            card = Vertical(classes="card")
            await body.mount(card)
            hdr = Horizontal(classes="row gap-1")
            await card.mount(hdr)
            rn = f" R{hit['round_n']}" if hit.get("round_n") is not None else ""
            await hdr.mount(
                Static(
                    f"#{rid} step {sidx} [{hit.get('agent')}/{hit.get('role')}] [{hit.get('kind')}]{rn}",
                    markup=False,
                )
            )
            if hit.get("problem_id"):
                pid = str(hit["problem_id"])
                pbtn = Button(pid, id=f"ctx-open-problem-{rid}-{sidx}", classes="pill-btn")
                pbtn._problem_id = pid  # type: ignore[attr-defined]
                await hdr.mount(pbtn)
            if hit.get("task_id"):
                btn_id = f"ctx-open-trace-{rid}-{sidx}"
                self._hits_map[btn_id] = hit
                await hdr.mount(Button(f"{tr.t('context.openInTrace')} →", id=btn_id, variant="primary"))
            await card.mount(Static(render_fts_highlighted_text(str(hit.get("snippet") or ""))))
