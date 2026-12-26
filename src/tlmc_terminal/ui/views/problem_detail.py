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
from tlmc_terminal.utils.formatting import format_relative_time, render_progress_bar

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp
    from tlmc_terminal.ui.shell import AppShellScreen


class ProblemDetailView(Vertical):
    """65%/35% split Problem Detail view with math reader, UNPROVABLE.md, and operator controls."""

    def __init__(self, problem_id: str, *, initial_tab: str = "ptab-tasks") -> None:
        super().__init__(id="problem-detail-view")
        self._problem_id = problem_id
        self._initial_tab = initial_tab if initial_tab in ("ptab-tasks", "ptab-submissions", "ptab-rejections") else "ptab-tasks"
        self._data: dict[str, Any] | None = None
        self._triage_run_id: int | None = None
        self._submissions_by_id: dict[str, dict[str, Any]] = {}
        self._foreign_urls: dict[str, str] = {}

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    @property
    def shell(self) -> AppShellScreen:
        return self.screen  # type: ignore[return-value]

    def export_state(self) -> dict[str, Any]:
        active = self._initial_tab
        try:
            active = str(self.query_one("#problem-rel-tabs", TabbedContent).active or self._initial_tab)
        except Exception:
            pass
        return {"id": self._problem_id, "tab": active}

    def yank_selected(self) -> None:
        try:
            active = str(self.query_one("#problem-rel-tabs", TabbedContent).active or "")
        except Exception:
            active = ""
        if active == "ptab-tasks":
            tbl = self.query_one("#problem-tasks-table", DataTable)
            if tbl.row_count > 0:
                row_key = tbl.coordinate_to_cell_key(tbl.cursor_coordinate).row_key.value
                if row_key:
                    self.tlmc_app.copy_text(str(row_key))
                    return
        elif active == "ptab-submissions":
            sub = self._selected_submission()
            if sub:
                text = str(sub.get("branch") or sub.get("pr_url") or sub.get("id") or "")
                if text:
                    self.tlmc_app.copy_text(text)
                    return
        self.tlmc_app.copy_text(self._problem_id)

    def open_selected_external(self) -> None:
        sub = self._selected_submission()
        if sub and sub.get("pr_url"):
            self.tlmc_app.open_external(str(sub["pr_url"]))

    def _selected_submission(self) -> dict[str, Any] | None:
        try:
            tbl = self.query_one("#problem-submissions-table", DataTable)
            if tbl.row_count <= 0:
                return None
            row_key = tbl.coordinate_to_cell_key(tbl.cursor_coordinate).row_key.value
            return self._submissions_by_id.get(str(row_key))
        except Exception:
            return None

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
                with TabbedContent(initial=self._initial_tab, id="problem-rel-tabs"):
                    with TabPane(tr.t("problemDetail.tabTasks", count=0), id="ptab-tasks"):
                        yield DataTable(id="problem-tasks-table", cursor_type="row")
                    with TabPane(tr.t("problemDetail.tabSubmissions", count=0), id="ptab-submissions"):
                        yield DataTable(id="problem-submissions-table", cursor_type="row")
                        with Horizontal(classes="row gap-1"):
                            yield Button(tr.t("common.details"), id="problem-sub-details-btn", classes="pill-btn")
                            yield Button(tr.t("problemDetail.openTask"), id="problem-sub-task-btn", classes="pill-btn")
                            yield Button(tr.t("prs.openPr"), id="problem-sub-open-pr-btn", classes="pill-btn")
                            yield Button(tr.t("prs.copyBranch"), id="problem-sub-copy-branch-btn", classes="pill-btn")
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
        tr = self.tlmc_app.translator
        self.query_one("#problem-tasks-table", DataTable).add_columns(
            tr.t("col.task"), tr.t("col.state"), tr.t("col.round"), tr.t("col.model"),
            tr.t("col.outcome"), tr.t("col.rework"), tr.t("col.created"), tr.t("col.pauseReason"),
        )
        self.query_one("#problem-submissions-table", DataTable).add_columns(
            tr.t("col.attempt"), tr.t("col.pr"), tr.t("col.state"),
            tr.t("col.branch"), tr.t("col.task"), tr.t("col.time"),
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
        await self._render_detail(data)

        if data.get("local_status") == "unprovable" or data.get("unprovable_category"):
            try:
                rep = await client.api_json("GET", f"problems/{self._problem_id}/unprovable-report")
                await self._render_unprovable(rep)
            except ApiError:
                pass

    async def _render_unprovable(self, rep: dict[str, Any]) -> None:
        tr = self.tlmc_app.translator
        host = self.query_one("#unprovable-report-host", Vertical)
        await host.remove_children()
        title = f"{tr.t('problemDetail.unprovableTitle')} ({rep.get('path', 'UNPROVABLE.md')})"
        if rep.get("truncated"):
            title += f" [{tr.t('problemDetail.truncated')}]"
        view = MarkdownMathView(title=title, id="unprovable-report-card")
        await host.mount(view)
        view.set_content(str(rep.get("content") or ""))

    async def _render_detail(self, data: dict[str, Any]) -> None:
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
        lines.append(f"Synced:   {format_relative_time(data.get('last_synced_at'))}")
        self.query_one("#problem-status-meta", Static).update("\n".join(lines))

        # Triage diagnostics
        notes = data.get("triage_notes") or {}
        score = data.get("triage_score") if data.get("triage_score") is not None else notes.get("score")
        if score is not None:
            score_f = float(score)
            score_str = f"{score_f:.2f} {render_progress_bar(score_f, width=8)}"
        else:
            score_str = "-"
        t_lines = [
            f"Score:        {score_str}",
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
        await fhost.remove_children()
        self._foreign_urls.clear()
        foreign = data.get("foreign_open_prs") or []
        if foreign:
            card = Vertical(classes="card-warn")
            await fhost.mount(card)
            await card.mount(Static(tr.t("problemDetail.foreignPrs", count=len(foreign)), classes="section-title"))
            await card.mount(Static(tr.t("problemDetail.foreignPrsDesc"), classes="muted"))
            for idx, fp in enumerate(foreign):
                row = Horizontal(classes="row gap-1")
                await card.mount(row)
                await row.mount(
                    Static(
                        f"PR #{fp.get('number', '?')} @{fp.get('author') or '?'} {fp.get('title') or ''}",
                        markup=False,
                    )
                )
                if fp.get("url"):
                    bid = f"problem-foreign-pr-{idx}"
                    self._foreign_urls[bid] = str(fp["url"])
                    await row.mount(Button(f"Open #{fp.get('number', '?')} ↗", id=bid, classes="pill-btn"))

        # Rework limit info
        eff = data.get("effective_rework_limit", "-")
        override = data.get("rework_max_submissions")
        self.query_one("#problem-rework-limit-info", Static).update(
            f"Effective Limit: {eff} (override: {override if override is not None else 'global default'})"
        )

        # Update dynamic tab counts
        tasks_list = data.get("tasks") or []
        subs_list = data.get("submissions") or []
        rejections = data.get("rejections") or []
        try:
            tabs = self.query_one("#problem-rel-tabs", TabbedContent)
            tabs.get_tab("ptab-tasks").label = tr.t("problemDetail.tabTasks", count=len(tasks_list))
            tabs.get_tab("ptab-submissions").label = tr.t("problemDetail.tabSubmissions", count=len(subs_list))
            tabs.get_tab("ptab-rejections").label = tr.t("problemDetail.tabRejections", count=len(rejections))
        except Exception:
            pass

        # Tasks table
        tasks_tbl = self.query_one("#problem-tasks-table", DataTable)
        tasks_tbl.clear()
        for t in tasks_list:
            tid = str(t.get("id", ""))
            rw = f"R{t['rework_attempt']}" if t.get("rework_attempt") else "-"
            tasks_tbl.add_row(
                tid[:8],
                status_text(str(t.get("state", "")), tr),
                f"#{t.get('round', 0)}",
                str(t.get("prover_model") or "-"),
                str(t.get("outcome") or "-"),
                rw,
                format_relative_time(t.get("created_at")),
                str(t.get("pause_reason") or "-"),
                key=tid,
            )

        # Submissions table
        subs_tbl = self.query_one("#problem-submissions-table", DataTable)
        subs_tbl.clear()
        self._submissions_by_id.clear()
        for s in subs_list:
            sid = int(s["id"])
            self._submissions_by_id[str(sid)] = s
            pr_lbl = f"PR #{s['pr_number']}" if s.get("pr_number") is not None else f"sub-{sid}"
            ts = s.get("merged_at") or s.get("closed_at") or s.get("created_at")
            subs_tbl.add_row(
                f"#{s.get('attempt_no', 1)}",
                pr_lbl,
                status_text(str(s.get("pr_state", "")), tr),
                str(s.get("branch") or "-"),
                str(s.get("task_id") or "-")[:8],
                format_relative_time(ts),
                key=str(sid),
            )

        # Rejections list
        rej_body = self.query_one("#problem-rejections-body", Vertical)
        await rej_body.remove_children()
        if not rejections:
            await rej_body.mount(Static(tr.t("common.empty"), classes="muted"))
        for r in rejections:
            card = Vertical(classes="card")
            await rej_body.mount(card)
            hdr = Horizontal(classes="row gap-1")
            await card.mount(hdr)
            await hdr.mount(Static(status_text(str(r.get("status") or ""), tr)))
            await hdr.mount(
                Static(
                    f"{r.get('kind')} · {r.get('category') or '-'} · {format_relative_time(r.get('detected_at'))}",
                    markup=False,
                )
            )
            if r.get("summary"):
                await card.mount(Static(str(r["summary"]), markup=False))
            for ai in r.get("action_items") or []:
                await card.mount(Static(f"  • {ai}", classes="muted", markup=False))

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
        elif bid in self._foreign_urls:
            self.tlmc_app.open_external(self._foreign_urls[bid])
        elif bid == "problem-sub-details-btn":
            sub = self._selected_submission()
            if sub:
                self.app.push_screen(PrDetailDrawer(int(sub["id"]), on_mutated=self.refresh_data))
        elif bid == "problem-sub-task-btn":
            sub = self._selected_submission()
            if sub and sub.get("task_id"):
                self.shell.push_view("task_detail", {"id": str(sub["task_id"])})
        elif bid == "problem-sub-open-pr-btn":
            self.open_selected_external()
        elif bid == "problem-sub-copy-branch-btn":
            sub = self._selected_submission()
            if sub and sub.get("branch"):
                self.tlmc_app.copy_text(str(sub["branch"]))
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
                self.app.notify("Limit must be an integer >= 1.", severity="error")
                return
            if val < 1:
                self.app.notify("Limit must be an integer >= 1.", severity="error")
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
                limit_val = int(raw.strip())
            except ValueError:
                self.app.notify("Limit must be an integer >= 1.", severity="error")
                return
            if limit_val < 1:
                self.app.notify("Limit must be an integer >= 1.", severity="error")
                return
            payload["limit"] = limit_val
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
