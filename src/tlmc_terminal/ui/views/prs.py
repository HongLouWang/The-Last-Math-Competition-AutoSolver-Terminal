"""PullRequestsView: PR state + problem_id filtering, pagination, navigation, and shared PrDetailDrawer."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.timer import Timer
from textual.widgets import Button, DataTable, Input, Select, Static

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.ui.drawers.pr_detail import PrDetailDrawer
from tlmc_terminal.ui.widgets.pager import DataTablePager
from tlmc_terminal.ui.widgets.status_badge import status_text

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp
    from tlmc_terminal.ui.shell import AppShellScreen

_PR_STATES = ("", "open", "merged", "closed", "superseded")


class PullRequestsView(Vertical):
    """Filterable, paginated Pull Requests list wired to PrDetailDrawer."""

    def __init__(self, *, initial_state: dict[str, Any] | None = None) -> None:
        super().__init__(id="prs-view")
        st = initial_state or {}
        self._state_filter: str = str(st.get("state") or "")
        self._problem_id: str = str(st.get("problem_id") or "")
        self._offset: int = int(st.get("offset") or 0)
        self._limit: int = 50
        self._debounce_timer: Timer | None = None
        self._items: list[dict[str, Any]] = []

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    @property
    def shell(self) -> AppShellScreen:
        return self.screen  # type: ignore[return-value]

    def export_state(self) -> dict[str, Any]:
        return {"state": self._state_filter, "problem_id": self._problem_id, "offset": self._offset}

    def focus_search(self) -> None:
        self.query_one("#prs-problem-search", Input).focus()

    def _selected_item(self) -> dict[str, Any] | None:
        tbl = self.query_one("#prs-table", DataTable)
        if tbl.row_count == 0 or tbl.cursor_row < 0 or tbl.cursor_row >= len(self._items):
            return None
        return self._items[tbl.cursor_row]

    def yank_selected(self) -> str | None:
        item = self._selected_item()
        if item is None:
            return None
        return str(item.get("branch") or item.get("pr_url") or item.get("problem_id") or "")

    def open_selected_external(self) -> str | None:
        item = self._selected_item()
        if item and item.get("pr_url"):
            return str(item["pr_url"])
        return None

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        with Horizontal(classes="row gap-1"):
            yield Static(tr.t("prs.title"), classes="section-title")
            yield Button(tr.t("telemetry.refresh"), id="prs-refresh-btn")
            yield Button(tr.t("rework.openProblem"), id="prs-open-problem-btn")
            yield Button("Open PR ↗", id="prs-open-url-btn")
            yield Button("Copy Branch", id="prs-copy-branch-btn")
        with Horizontal(classes="row gap-1"):
            for st in _PR_STATES:
                lbl = tr.t("common.all") if not st else tr.format_status(st)
                cls = "pill-btn active-pill" if st == self._state_filter else "pill-btn"
                yield Button(lbl, id=f"pr-pill-{st or 'all'}", classes=cls)
        opts = [(tr.t("common.all") if not s else tr.format_status(s, show_raw_in_zh=True), s) for s in _PR_STATES]
        with Horizontal(classes="row gap-1"):
            yield Select(opts, value=self._state_filter, id="prs-state-select")
            yield Input(value=self._problem_id, placeholder=tr.t("prs.filterProblemId"), id="prs-problem-search")
            yield Button("✕", id="prs-clear-problem-btn")
        yield DataTable(id="prs-table", cursor_type="row")
        yield Horizontal(id="prs-quick-actions", classes="row gap-1")
        yield DataTablePager(limit=self._limit, id="prs-pager")

    def on_mount(self) -> None:
        tr = self.tlmc_app.translator
        tbl = self.query_one("#prs-table", DataTable)
        tbl.add_columns(
            tr.t("prs.colPr"),
            tr.t("prs.colProblem"),
            tr.t("prs.colAttempt"),
            tr.t("prs.colState"),
            tr.t("prs.colBranch"),
            tr.t("prs.colComments"),
            tr.t("prs.colRejection"),
            tr.t("prs.colTime"),
        )
        self.refresh_data()

    def refresh_data(self) -> None:
        self._load_prs()

    @work(exclusive=True)
    async def _load_prs(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        qs: dict[str, Any] = {"limit": self._limit, "offset": self._offset}
        if self._state_filter:
            qs["state"] = self._state_filter
        if self._problem_id.strip():
            qs["problem_id"] = self._problem_id.strip()
        try:
            resp = await client.api_json("GET", f"prs?{urlencode(qs)}")
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
            return
        self._items = list(resp.get("items") or [])
        total = int(resp.get("total", len(self._items)))
        tbl = self.query_one("#prs-table", DataTable)
        tbl.clear()
        actions = self.query_one("#prs-quick-actions", Horizontal)
        await actions.remove_children()
        tr = self.tlmc_app.translator
        for idx, item in enumerate(self._items):
            sid = int(item["id"])
            pr_lbl = f"#{item['pr_number']}" if item.get("pr_number") is not None else f"sub-{sid}"
            rej = item.get("rejection")
            if isinstance(rej, dict):
                rej_cell: Any = status_text(str(rej.get("status", "")), tr)
                if rej.get("category"):
                    rej_cell.append(f" ({rej['category']})", style="dim")
            else:
                rej_cell = "-"
            raw_ts = item.get("merged_at") or item.get("closed_at") or item.get("created_at")
            ts_str = str(raw_ts or "-")[:16].replace("T", " ")
            tbl.add_row(
                pr_lbl,
                str(item.get("problem_id") or "-"),
                f"#{item.get('attempt_no', 1)}",
                status_text(str(item.get("pr_state", "")), tr),
                str(item.get("branch") or "-")[:28],
                str(item.get("comments_count", 0)),
                rej_cell,
                ts_str,
                key=str(sid),
            )
            if idx < 8:
                await actions.mount(
                    Button(f"{pr_lbl} {tr.t('common.details')}", id=f"pr-details-btn-{sid}", classes="pill-btn")
                )
        self.query_one("#prs-pager", DataTablePager).update_state(
            offset=self._offset, limit=self._limit, total=total
        )

    def _update_pills(self) -> None:
        for st in _PR_STATES:
            btn = self.query_one(f"#pr-pill-{st or 'all'}", Button)
            if st == self._state_filter:
                btn.add_class("active-pill")
            else:
                btn.remove_class("active-pill")

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "prs-state-select":
            self._state_filter = "" if event.value is Select.BLANK else str(event.value)
            self._offset = 0
            self._update_pills()
            self.refresh_data()

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "prs-problem-search":
            self._problem_id = event.value
            self._offset = 0
            if self._debounce_timer is not None:
                self._debounce_timer.stop()
            self._debounce_timer = self.set_timer(0.3, self.refresh_data)

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id == "prs-table":
            self.app.push_screen(PrDetailDrawer(int(event.row_key.value), on_mutated=self.refresh_data))

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "prs-problem-search":
            self._problem_id = event.value.strip()
            self._offset = 0
            if self._debounce_timer is not None:
                self._debounce_timer.stop()
                self._debounce_timer = None
            self.refresh_data()

    def on_data_table_pager_page_changed(self, event: DataTablePager.PageChanged) -> None:
        self._offset = event.offset
        self.refresh_data()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "prs-refresh-btn":
            self.refresh_data()
        elif bid == "prs-clear-problem-btn":
            self._problem_id = ""
            self._offset = 0
            inp = self.query_one("#prs-problem-search", Input)
            with inp.prevent(Input.Changed):
                inp.value = ""
            self.refresh_data()
        elif bid == "prs-open-problem-btn":
            item = self._selected_item()
            if item and item.get("problem_id"):
                self.shell.push_view("problem_detail", {"id": str(item["problem_id"])})
        elif bid == "prs-open-url-btn":
            url = self.open_selected_external()
            if url:
                self.tlmc_app.open_url(url)
        elif bid == "prs-copy-branch-btn":
            item = self._selected_item()
            if item and item.get("branch"):
                self.tlmc_app.copy_text(str(item["branch"]))
        elif bid.startswith("pr-pill-"):
            raw = bid.removeprefix("pr-pill-")
            self._state_filter = "" if raw == "all" else raw
            self._offset = 0
            sel = self.query_one("#prs-state-select", Select)
            with sel.prevent(Select.Changed):
                sel.value = self._state_filter
            self._update_pills()
            self.refresh_data()
        elif bid.startswith("pr-details-btn-"):
            sid = int(bid.removeprefix("pr-details-btn-"))
            self.app.push_screen(PrDetailDrawer(sid, on_mutated=self.refresh_data))
