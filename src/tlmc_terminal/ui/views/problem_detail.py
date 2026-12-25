"""ProblemDetailView: 65%/35% split conjecture reader, UNPROVABLE.md, relational tabs, and guarded ops."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Collapsible, DataTable, Input, Static, TabbedContent, TabPane

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.ui.drawers.agent_trace import AgentRunTraceDrawer
from tlmc_terminal.ui.drawers.pr_detail import PrDetailDrawer
from tlmc_terminal.ui.modals.confirm import ConfirmModal, ConfirmResult
from tlmc_terminal.ui.widgets.markdown_math import MarkdownMathView
from tlmc_terminal.ui.widgets.status_badge import status_text

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp
    from tlmc_terminal.ui.shell import AppShellScreen


class ProblemDetailView(Vertical):
    """65%/35% split Problem Detail view with math reader, UNPROVABLE.md, and operator controls."""

    def __init__(self, problem_id: str) -> None:
        super().__init__(id="problem-detail-view")
        self._problem_id = problem_id
        self._data: dict[str, Any] | None = None
        self._triage_run_id: int | None = None

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    @property
    def shell(self) -> AppShellScreen:
        return self.screen  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        with Horizontal(classes="row gap-1"):
            yield Button(f"← {tr.t('common.back')}", id="problem-back-btn")
            yield Static(tr.t("problemDetail.heading", id=self._problem_id), classes="section-title")
            yield Button(tr.t("common.copy"), id="problem-copy-id-btn")
            yield Button(tr.t("telemetry.refresh"), id="problem-refresh-btn")

        with Vertical(classes="split-65-35"):
            with Vertical(classes="split-left-65"):
                yield MarkdownMathView(title=tr.t("problemDetail.statementTitle"), id="problem-statement-view")
                yield Vertical(id="unprovable-report-host")
                with TabbedContent(id="problem-rel-tabs"):
                    with TabPane(tr.t("problemDetail.tabTasks", count=0), id="ptab-tasks"):
                        yield DataTable(id="problem-tasks-table", cursor_type="row")
                    with TabPane(tr.t("problemDetail.tabSubmissions", count=0), id="ptab-submissions"):
                        yield DataTable(id="problem-submissions-table", cursor_type="row")
                    with TabPane(tr.t("problemDetail.tabRejections", count=0), id="ptab-rejections"):
                        yield Vertical(id="problem-rejections-body")

            with Vertical(classes="split-right-35"):
                with Vertical(classes="card"):
                    yield Static(tr.t("problemDetail.statusCard"), classes="section-title")
                    yield Static("", id="problem-status-meta")
                with Vertical(classes="card"):
                    yield Static(tr.t("problemDetail.triageCard"), classes="section-title")
                    yield Static("", id="problem-triage-body")
                    yield Button("Inspect Triage Trace", id="problem-triage-trace-btn", classes="hidden")
                    with Collapsible(title=tr.t("common.rawJson"), collapsed=True):
                        yield Static("", id="problem-triage-raw")
                yield Vertical(id="problem-foreign-prs-host")
                with Vertical(classes="card"):
                    yield Static(tr.t("problemDetail.opsCard"), classes="section-title")
                    yield Static("", id="problem-rework-limit-info")
                    with Horizontal(classes="row gap-1"):
                        yield Input(placeholder="Global default", id="problem-limit-input")
                        yield Button(tr.t("problemDetail.saveLimit"), id="problem-save-limit-btn")
                    with Horizontal(classes="row gap-1"):
                        yield Button(tr.t("problemDetail.unlockRework"), id="problem-unlock-btn", variant="primary")
                        yield Button(tr.t("problemDetail.resetProblem"), id="problem-reset-btn", variant="error")

    def on_mount(self) -> None:
        self.query_one("#problem-tasks-table", DataTable).add_columns(
            "Task", "State", "Round", "Model", "Outcome", "Pause Reason"
        )
        self.query_one("#problem-submissions-table", DataTable).add_columns(
            "Attempt", "PR", "State", "Branch", "Task"
        )
        self.refresh_data()

    def refresh_data(self) -> None:
        self._load_detail()

    @work(exclusive=True)
    async def _load_detail(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            data = await client.api_json("GET", f"problems/{self._problem_id}")
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
            return
        self._data = data
        self._render_detail(data)

        if data.get("local_status") == "unprovable" or data.get("unprovable_category"):
            try:
                rep = await client.api_json("GET", f"problems/{self._problem_id}/unprovable-report")
                await self._render_unprovable(rep)
            except ApiError:
                pass

    async def _render_unprovable(self, rep: dict[str, Any]) -> None:
        host = self.query_one("#unprovable-report-host", Vertical)
        await host.remove_children()
        title = f"{self.tlmc_app.translator.t('problemDetail.unprovableTitle')} ({rep.get('path', 'UNPROVABLE.md')})"
        view = MarkdownMathView(title=title, id="unprovable-report-card")
        await host.mount(view)
        view.set_content(str(rep.get("content") or ""))

    def _render_detail(self, data: dict[str, Any]) -> None:
        tr = self.tlmc_app.translator
        stmt_title = tr.t("problemDetail.statementTitle")
        if data.get("statement_truncated"):
            stmt_title += f" [{tr.t('problemDetail.truncated')}]"
        self.query_one("#problem-statement-view", MarkdownMathView).set_content(
            str(data.get("statement_md") or ""),
            title=stmt_title,
        )

        # Status card
        lines = [
            f"Local:    {tr.format_status(str(data.get('local_status', '')), show_raw_in_zh=True)}",
            f"Upstream: {tr.format_status(str(data.get('upstream_status', '')), show_raw_in_zh=True)}",
        ]
        if data.get("first_solver"):
            lines.append(f"Solver:   @{data['first_solver']}")
        if data.get("unprovable_category"):
            lines.append(f"Category: {data['unprovable_category']}")
        lines.append(f"Synced:   {str(data.get('last_synced_at') or '-')[:19].replace('T', ' ')}")
        self.query_one("#problem-status-meta", Static).update("\n".join(lines))

        # Triage diagnostics
        notes = data.get("triage_notes") or {}
        score = data.get("triage_score")
        t_lines = [
            f"Score:        {f'{float(score):.2f}' if score is not None else '-'}",
            f"Difficulty:   {notes.get('est_difficulty') or '-'}",
            f"Well-Defined: {notes.get('well_defined', '-')}",
            f"Likely False: {notes.get('likely_false', '-')}",
        ]
        if notes.get("small_counterexample_hint"):
            t_lines.append(f"Hint:         {notes['small_counterexample_hint']}")
        self.query_one("#problem-triage-body", Static).update("\n".join(t_lines))
        self.query_one("#problem-triage-raw", Static).update(json.dumps(notes, indent=2, ensure_ascii=False))
        run_id = notes.get("agent_run_id")
        trace_btn = self.query_one("#problem-triage-trace-btn", Button)
        if isinstance(run_id, int):
            self._triage_run_id = run_id
            trace_btn.label = f"Inspect Triage Run #{run_id}"
            trace_btn.remove_class("hidden")
        else:
            self._triage_run_id = None
            trace_btn.add_class("hidden")

        # Foreign open PRs
        fhost = self.query_one("#problem-foreign-prs-host", Vertical)
        fhost.remove_children()
        foreign = data.get("foreign_open_prs") or []
        if foreign:
            fcard = Vertical(classes="card-warn")
            fhost.mount(fcard)
            fcard.mount(Static(tr.t("problemDetail.foreignPrs", count=len(foreign)), classes="section-title"))
            for fp in foreign:
                fcard.mount(Static(f"PR #{fp.get('number', '?')} @{fp.get('author') or '?'} {fp.get('title') or ''}"))

        # Rework limit info
        eff = data.get("effective_rework_limit", "-")
        override = data.get("rework_max_submissions")
        self.query_one("#problem-rework-limit-info", Static).update(
            f"Effective Limit: {eff} (override: {override if override is not None else 'global default'})"
        )

        # Tasks table
        tasks_tbl = self.query_one("#problem-tasks-table", DataTable)
        tasks_tbl.clear()
        for t in data.get("tasks") or []:
            tid = str(t.get("id", ""))
            tasks_tbl.add_row(
                tid[:8],
                status_text(str(t.get("state", "")), tr),
                f"#{t.get('round', 0)}",
                str(t.get("prover_model") or "-"),
                str(t.get("outcome") or "-"),
                str(t.get("pause_reason") or "-"),
                key=tid,
            )

        # Submissions table
        subs_tbl = self.query_one("#problem-submissions-table", DataTable)
        subs_tbl.clear()
        for s in data.get("submissions") or []:
            sid = int(s["id"])
            pr_lbl = f"PR #{s['pr_number']}" if s.get("pr_number") is not None else f"sub-{sid}"
            subs_tbl.add_row(
                f"#{s.get('attempt_no', 1)}",
                pr_lbl,
                status_text(str(s.get("pr_state", "")), tr),
                str(s.get("branch") or "-"),
                str(s.get("task_id") or "-")[:8],
                key=str(sid),
            )

        # Rejections list
        rej_body = self.query_one("#problem-rejections-body", Vertical)
        rej_body.remove_children()
        rejections = data.get("rejections") or []
        if not rejections:
            rej_body.mount(Static(tr.t("common.empty"), classes="muted"))
        for r in rejections:
            rcard = Vertical(classes="card")
            rej_body.mount(rcard)
            rcard.mount(
                Static(
                    f"[{r.get('status')}] {r.get('kind')} · {r.get('category') or '-'} · {str(r.get('detected_at') or '')[:16]}"
                )
            )
            if r.get("summary"):
                rcard.mount(Static(str(r["summary"])))
            for ai in r.get("action_items") or []:
                rcard.mount(Static(f"  • {ai}", classes="muted"))

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id == "problem-tasks-table":
            self.shell.push_view("task_detail", {"id": str(event.row_key.value)})
        elif event.data_table.id == "problem-submissions-table":
            self.app.push_screen(PrDetailDrawer(int(event.row_key.value), on_mutated=self.refresh_data))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        tr = self.tlmc_app.translator
        if bid == "problem-back-btn":
            self.shell.action_go_back()
        elif bid == "problem-copy-id-btn":
            self.tlmc_app.copy_text(self._problem_id)
        elif bid == "problem-refresh-btn":
            self.refresh_data()
        elif bid == "problem-triage-trace-btn" and self._triage_run_id is not None:
            self.app.push_screen(AgentRunTraceDrawer(self._triage_run_id))
        elif bid == "problem-save-limit-btn":
            raw = self.query_one("#problem-limit-input", Input).value.strip()
            self._save_limit(raw)
        elif bid == "problem-unlock-btn":
            self.app.push_screen(
                ConfirmModal(
                    title=tr.t("problemDetail.unlockConfirmTitle", id=self._problem_id),
                    description=tr.t("problemDetail.unlockConfirmDesc"),
                    confirm_label=tr.t("problemDetail.unlockRework"),
                    input_label="New submission limit (optional)",
                    input_placeholder="Leave blank for +1",
                ),
                callback=self._on_unlock_confirm,
            )
        elif bid == "problem-reset-btn":
            self.app.push_screen(
                ConfirmModal(
                    title=tr.t("problemDetail.resetConfirmTitle", id=self._problem_id),
                    description=tr.t("problemDetail.resetConfirmDesc"),
                    confirm_label=tr.t("problemDetail.resetProblem"),
                    destructive=True,
                ),
                callback=self._on_reset_confirm,
            )

    @work(exclusive=True)
    async def _save_limit(self, raw: str) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        val: int | None = None
        if raw:
            try:
                val = int(raw)
            except ValueError:
                self.app.notify("Limit must be an integer.", severity="error")
                return
        try:
            await client.api_json("PUT", f"problems/{self._problem_id}/rework/limit", {"limit": val})
            self.app.notify(self.tlmc_app.translator.t("toast.saved"))
            self.query_one("#problem-limit-input", Input).value = ""
            self.refresh_data()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")

    def _on_unlock_confirm(self, res: ConfirmResult | None) -> None:
        if res is not None and res.confirmed:
            self._do_unlock(res.text)

    @work(exclusive=True)
    async def _do_unlock(self, raw: str) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        payload: dict[str, Any] = {}
        if raw.strip():
            try:
                payload["limit"] = int(raw.strip())
            except ValueError:
                self.app.notify("Limit must be an integer.", severity="error")
                return
        try:
            await client.api_json("POST", f"problems/{self._problem_id}/rework/unlock", payload)
            self.app.notify(self.tlmc_app.translator.t("toast.actionOk"))
            self.refresh_data()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")

    def _on_reset_confirm(self, res: ConfirmResult | None) -> None:
        if res is not None and res.confirmed:
            self._do_reset()

    @work(exclusive=True)
    async def _do_reset(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            await client.api_json("POST", f"problems/{self._problem_id}/reset", {})
            self.app.notify(self.tlmc_app.translator.t("toast.actionOk"))
            self.refresh_data()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
