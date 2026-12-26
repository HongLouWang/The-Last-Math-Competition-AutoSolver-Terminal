"""ProblemsView: full 9-status + triaged + min/max triage + 300ms debounced search, pagination, and state preservation."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.timer import Timer
from textual.widgets import Button, DataTable, Input, Select, Static

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.types import PROBLEM_LOCAL_STATUSES
from tlmc_terminal.ui.widgets.pager import DataTablePager
from tlmc_terminal.ui.widgets.status_badge import status_text
from tlmc_terminal.utils.formatting import format_relative_time, render_progress_bar

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp
    from tlmc_terminal.ui.shell import AppShellScreen

_LOCAL_PILLS = (
    "",
    "available",
    "in_progress",
    "ready_to_submit",
    "submitted",
    "merged",
    "resubmit_exhausted",
    "unprovable",
)


class ProblemsView(Vertical):
    """Filterable, paginated Problems catalog restoring filters across detail drill-downs."""

    def __init__(self, *, initial_state: dict[str, Any] | None = None) -> None:
        super().__init__(id="problems-view")
        st = initial_state or {}
        self._local_status: str = str(st.get("local_status") or "")
        self._upstream_status: str = str(st.get("upstream_status") or "")
        self._triaged: str = str(st.get("triaged") or "")
        self._min_triage: str = str(st.get("min_triage") or "")
        self._max_triage: str = str(st.get("max_triage") or "")
        self._query: str = str(st.get("q") or "")
        self._offset: int = int(st.get("offset") or 0)
        self._limit: int = 50
        self._debounce_timer: Timer | None = None

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    @property
    def shell(self) -> AppShellScreen:
        return self.screen  # type: ignore[return-value]

    def export_state(self) -> dict[str, Any]:
        return {
            "local_status": self._local_status,
            "upstream_status": self._upstream_status,
            "triaged": self._triaged,
            "min_triage": self._min_triage,
            "max_triage": self._max_triage,
            "q": self._query,
            "offset": self._offset,
        }

    def focus_search(self) -> None:
        self.query_one("#problems-search", Input).focus()

    def yank_selected(self) -> str | None:
        tbl = self.query_one("#problems-table", DataTable)
        if tbl.row_count > 0 and tbl.cursor_row >= 0:
            row_key = list(tbl.rows.keys())[tbl.cursor_row]
            return str(row_key.value)
        return None

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        local_opts = [(f"{tr.t('problems.localStatus')}: {tr.t('common.all')}", "")] + [
            (tr.format_status(s), s) for s in PROBLEM_LOCAL_STATUSES
        ]
        upstream_opts = [
            (f"{tr.t('problems.upstreamStatus')}: {tr.t('common.all')}", ""),
            (tr.format_status("open"), "open"),
            (tr.format_status("proven"), "proven"),
            (tr.format_status("disproven"), "disproven"),
        ]
        triaged_opts = [
            (f"{tr.t('problems.filterTriaged')}: {tr.t('common.all')}", ""),
            (tr.t("problems.triagedYes"), "true"),
            (tr.t("problems.triagedNo"), "false"),
        ]
        with Horizontal(classes="row gap-1"):
            yield Static(tr.t("problems.title"), classes="section-title")
            yield Button(tr.t("telemetry.refresh"), id="problems-refresh-btn")
            yield Button(tr.t("common.resetFilters"), id="problems-reset-filters")
        with Horizontal(classes="row gap-1"):
            for st in _LOCAL_PILLS:
                lbl = tr.t("common.all") if not st else tr.format_status(st)
                cls = "pill-btn active-pill" if st == self._local_status else "pill-btn"
                yield Button(lbl, id=f"pill-local-{st or 'all'}", classes=cls)
        with Horizontal(classes="row gap-1"):
            yield Select(local_opts, value=self._local_status, id="problems-local-select")
            yield Select(upstream_opts, value=self._upstream_status, id="problems-upstream-select")
            yield Select(triaged_opts, value=self._triaged, id="problems-triaged-select")
        with Horizontal(classes="row gap-1"):
            yield Input(value=self._min_triage, placeholder=tr.t("problems.minTriage"), id="problems-min-triage")
            yield Input(value=self._max_triage, placeholder=tr.t("problems.maxTriage"), id="problems-max-triage")
            yield Input(value=self._query, placeholder=tr.t("problems.searchPlaceholder"), id="problems-search")
            yield Button("✕", id="problems-clear-search")
        yield DataTable(id="problems-table", cursor_type="row")
        yield Horizontal(id="problems-quick-links", classes="row gap-1")
        yield DataTablePager(limit=self._limit, id="problems-pager")

    def on_mount(self) -> None:
        tr = self.tlmc_app.translator
        tbl = self.query_one("#problems-table", DataTable)
        tbl.add_columns(
            tr.t("problems.colId"),
            tr.t("problems.colLocal"),
            tr.t("problems.colUpstream"),
            tr.t("problems.colTriage"),
            tr.t("problems.colDifficulty"),
            tr.t("problems.colExtPrs"),
            tr.t("problems.colSubmissions"),
            tr.t("problems.colSynced"),
        )
        self.refresh_data()

    def refresh_data(self) -> None:
        self._load_problems()

    @work(exclusive=True)
    async def _load_problems(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        qs: dict[str, Any] = {"limit": self._limit, "offset": self._offset}
        if self._local_status:
            qs["local_status"] = self._local_status
        if self._upstream_status:
            qs["upstream_status"] = self._upstream_status
        if self._triaged:
            qs["triaged"] = self._triaged
        if self._min_triage.strip():
            qs["min_triage"] = self._min_triage.strip()
        if self._max_triage.strip():
            qs["max_triage"] = self._max_triage.strip()
        if self._query.strip():
            qs["q"] = self._query.strip()
        try:
            resp = await client.api_json("GET", f"problems?{urlencode(qs)}")
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
            return
        items = list(resp.get("items") or [])
        total = int(resp.get("total", len(items)))
        tbl = self.query_one("#problems-table", DataTable)
        tbl.clear()
        links = self.query_one("#problems-quick-links", Horizontal)
        await links.remove_children()
        tr = self.tlmc_app.translator
        for idx, item in enumerate(items):
            pid = str(item.get("id", ""))
            score = item.get("triage_score")
            notes = item.get("triage_notes") or {}
            if score is None and notes.get("score") is not None:
                score = notes.get("score")
            if score is not None:
                sval = float(score)
                score_str = f"{sval:.2f} {render_progress_bar(sval, 8)}"
                if notes.get("likely_false"):
                    score_str += " ⚠"
            else:
                score_str = "-"
            diff = str(notes.get("est_difficulty") or "")
            diff_cell: Any = status_text(diff, tr) if diff else "-"
            up_cell = status_text(str(item.get("upstream_status", "")), tr)
            if item.get("first_solver"):
                up_cell.append(f" @{item['first_solver']}", style="dim")
            ext_prs = len(item.get("foreign_open_prs") or [])
            ext_lbl = f"{ext_prs} ext PR" if ext_prs > 0 else "-"
            sub_lim = item.get("rework_max_submissions")
            sub_lbl = f"{item.get('submissions', 0)} / {sub_lim if sub_lim is not None else 'def'}"
            tbl.add_row(
                pid,
                status_text(str(item.get("local_status", "")), tr),
                up_cell,
                score_str,
                diff_cell,
                ext_lbl,
                sub_lbl,
                format_relative_time(item.get("last_synced_at")),
                key=pid,
            )
            if idx < 8:
                await links.mount(Button(f"Open {pid}", id=f"problem-open-{pid}", classes="pill-btn"))
        self.query_one("#problems-pager", DataTablePager).update_state(
            offset=self._offset, limit=self._limit, total=total
        )

    def _sync_pills(self) -> None:
        for st in _LOCAL_PILLS:
            btn = self.query_one(f"#pill-local-{st or 'all'}", Button)
            if st == self._local_status:
                btn.add_class("active-pill")
            else:
                btn.remove_class("active-pill")

    def on_select_changed(self, event: Select.Changed) -> None:
        sid = event.select.id
        val = "" if event.value is Select.BLANK else str(event.value)
        if sid == "problems-local-select":
            self._local_status = val
            self._offset = 0
            self._sync_pills()
            self.refresh_data()
        elif sid == "problems-upstream-select":
            self._upstream_status = val
            self._offset = 0
            self.refresh_data()
        elif sid == "problems-triaged-select":
            self._triaged = val
            self._offset = 0
            self.refresh_data()

    def on_input_changed(self, event: Input.Changed) -> None:
        iid = event.input.id
        if iid in ("problems-search", "problems-min-triage", "problems-max-triage"):
            if iid == "problems-search":
                self._query = event.value
            elif iid == "problems-min-triage":
                self._min_triage = event.value
            else:
                self._max_triage = event.value
            self._offset = 0
            if self._debounce_timer is not None:
                self._debounce_timer.stop()
            self._debounce_timer = self.set_timer(0.3, self.refresh_data)

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id == "problems-table":
            self.shell.push_view("problem_detail", {"id": str(event.row_key.value)})

    def on_data_table_pager_page_changed(self, event: DataTablePager.PageChanged) -> None:
        self._offset = event.offset
        self.refresh_data()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "problems-refresh-btn":
            self.refresh_data()
        elif bid == "problems-clear-search":
            self._query = ""
            self._offset = 0
            inp = self.query_one("#problems-search", Input)
            with inp.prevent(Input.Changed):
                inp.value = ""
            self.refresh_data()
        elif bid.startswith("pill-local-"):
            raw = bid.removeprefix("pill-local-")
            self._local_status = "" if raw == "all" else raw
            self._offset = 0
            lsel = self.query_one("#problems-local-select", Select)
            with lsel.prevent(Select.Changed):
                lsel.value = self._local_status
            self._sync_pills()
            self.refresh_data()
        elif bid == "problems-reset-filters":
            self._local_status = ""
            self._upstream_status = ""
            self._triaged = ""
            self._min_triage = ""
            self._max_triage = ""
            self._query = ""
            self._offset = 0
            if self._debounce_timer is not None:
                self._debounce_timer.stop()
                self._debounce_timer = None
            for sel_id in ("#problems-local-select", "#problems-upstream-select", "#problems-triaged-select"):
                s = self.query_one(sel_id, Select)
                with s.prevent(Select.Changed):
                    s.value = ""
            for inp_id in ("#problems-min-triage", "#problems-max-triage", "#problems-search"):
                i = self.query_one(inp_id, Input)
                with i.prevent(Input.Changed):
                    i.value = ""
            self._sync_pills()
            self.refresh_data()
        elif bid.startswith("problem-open-"):
            pid = bid.removeprefix("problem-open-")
            self.shell.push_view("problem_detail", {"id": pid})
