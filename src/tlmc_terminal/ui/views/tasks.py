"""TasksView: 15s silent SWR polling, 13-state + problem_id filtering, crash/duration indicators, and pagination."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

from rich.text import Text
from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.timer import Timer
from textual.widgets import Button, DataTable, Input, Select, Static

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.types import TASK_STATES
from tlmc_terminal.ui.widgets.pager import DataTablePager
from tlmc_terminal.ui.widgets.status_badge import status_text
from tlmc_terminal.utils.formatting import format_duration

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp
    from tlmc_terminal.ui.shell import AppShellScreen

_QUICK_STATES = ("", "READY_TO_SUBMIT", "PROVING", "REVIEWING", "PAUSED_QUOTA", "CRASHED")
_ALL_STATES = ("", *TASK_STATES)


class TasksView(Vertical):
    """Filterable, 15s auto-polled Tasks table."""

    def __init__(self, *, initial_state: dict[str, Any] | None = None) -> None:
        super().__init__(id="tasks-view")
        st = initial_state or {}
        self._state_filter: str = str(st.get("state") or "")
        self._problem_id: str = str(st.get("problem_id") or "")
        self._offset: int = int(st.get("offset") or 0)
        self._limit: int = 50
        self._debounce_timer: Timer | None = None
        self._items: list[dict[str, Any]] = []
        self._items_by_btn_id: dict[str, str] = {}

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    @property
    def shell(self) -> AppShellScreen:
        return self.screen  # type: ignore[return-value]

    def export_state(self) -> dict[str, Any]:
        return {"state": self._state_filter, "problem_id": self._problem_id, "offset": self._offset}

    def focus_search(self) -> None:
        self.query_one("#tasks-problem-search", Input).focus()

    def _selected_item(self) -> dict[str, Any] | None:
        tbl = self.query_one("#tasks-table", DataTable)
        if tbl.row_count == 0 or tbl.cursor_row < 0 or tbl.cursor_row >= len(self._items):
            return None
        return self._items[tbl.cursor_row]

    def yank_selected(self) -> str | None:
        item = self._selected_item()
        return str(item["id"]) if item and item.get("id") else None

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        with Horizontal(classes="row gap-1"):
            yield Static(tr.t("tasks.title"), classes="section-title")
            yield Button(tr.t("telemetry.refresh"), id="tasks-refresh-btn")
            yield Button(tr.t("rework.openProblem"), id="tasks-open-problem-btn")
            yield Button(tr.t("common.copy"), id="tasks-copy-id-btn")
        with Horizontal(classes="row gap-1"):
            for st in _QUICK_STATES:
                lbl = tr.t("common.all") if not st else tr.format_status(st)
                cls = "pill-btn active-pill" if st == self._state_filter else "pill-btn"
                yield Button(lbl, id=f"task-pill-{st or 'all'}", classes=cls)
        opts = [(tr.t("common.all") if not s else tr.format_status(s, show_raw_in_zh=True), s) for s in _ALL_STATES]
        with Horizontal(classes="row gap-1"):
            yield Select(opts, value=self._state_filter, id="tasks-state-select")
            yield Input(value=self._problem_id, placeholder=tr.t("tasks.filterProblemId"), id="tasks-problem-search")
            yield Button("✕", id="tasks-clear-problem-btn")
        yield DataTable(id="tasks-table", cursor_type="row")
        yield Horizontal(id="tasks-quick-links", classes="row gap-1")
        yield DataTablePager(limit=self._limit, id="tasks-pager")

    def on_mount(self) -> None:
        tr = self.tlmc_app.translator
        tbl = self.query_one("#tasks-table", DataTable)
        tbl.add_columns(
            tr.t("tasks.colTask"),
            tr.t("tasks.colProblem"),
            tr.t("tasks.colState"),
            tr.t("tasks.colRound"),
            tr.t("tasks.colProver"),
            tr.t("tasks.colRework"),
            tr.t("tasks.colCrashes"),
            tr.t("tasks.colAlive"),
            tr.t("tasks.colCreated"),
        )
        self.refresh_data()
        self.set_interval(15.0, self._poll_tick)

    def _poll_tick(self) -> None:
        store = self.tlmc_app.telemetry
        if store is not None and store.auto_poll:
            self.refresh_data()

    def refresh_data(self) -> None:
        self._load_tasks()

    @work(exclusive=True)
    async def _load_tasks(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        qs: dict[str, Any] = {"limit": self._limit, "offset": self._offset}
        if self._state_filter:
            qs["state"] = self._state_filter
        if self._problem_id.strip():
            qs["problem_id"] = self._problem_id.strip()
        try:
            resp = await client.api_json("GET", f"tasks?{urlencode(qs)}")
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
            return
        items = list(resp.get("items") or [])
        self._items = items
        total = int(resp.get("total", len(items)))
        tbl = self.query_one("#tasks-table", DataTable)
        prev_cursor = tbl.cursor_row
        tbl.clear()
        links = self.query_one("#tasks-quick-links", Horizontal)
        await links.remove_children()
        tr = self.tlmc_app.translator
        seen_shorts: set[str] = set()
        self._items_by_btn_id = {}
        for idx, item in enumerate(items):
            tid = str(item.get("id", ""))
            prov_id = item.get("last_prover_provider_id") or item.get("prover_provider")
            prov_model = item.get("last_prover_model") or item.get("prover_model")
            prover = " / ".join(x for x in (prov_id, prov_model) if x) or "-"
            rw = f"of #{item['rework_of_submission_id']}" if item.get("rework_of_submission_id") is not None else "-"
            alive = f"● {tr.t('common.yes')}" if item.get("alive") else f"○ {tr.t('common.no')}"
            crashes = int(item.get("crash_count", 0) or 0)
            crash_cell: Any = Text(str(crashes), style="bold #f87171") if crashes > 0 else "0"
            dur = format_duration(item.get("created_at"), item.get("finished_at"))
            created_str = str(item.get("created_at") or "-")[:16].replace("T", " ")
            if dur and dur != "—":
                created_str = f"{created_str} ({dur})"
            tbl.add_row(
                tid[:8],
                str(item.get("problem_id", "")),
                status_text(str(item.get("state", "")), tr),
                f"#{item.get('round', 0)}",
                prover,
                rw,
                crash_cell,
                alive,
                created_str,
                key=tid,
            )
            if idx < 8:
                short = tid[:8]
                btn_id = f"task-open-{short}" if short not in seen_shorts else f"task-open-{short}-{idx}"
                seen_shorts.add(short)
                self._items_by_btn_id[btn_id] = tid
                await links.mount(Button(f"Open {short}", id=btn_id, classes="pill-btn"))
        if tbl.row_count > 0:
            tbl.move_cursor(row=min(prev_cursor, tbl.row_count - 1))
        self.query_one("#tasks-pager", DataTablePager).update_state(
            offset=self._offset, limit=self._limit, total=total
        )

    def _sync_pills(self) -> None:
        for st in _QUICK_STATES:
            btn = self.query_one(f"#task-pill-{st or 'all'}", Button)
            if st == self._state_filter:
                btn.add_class("active-pill")
            else:
                btn.remove_class("active-pill")

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "tasks-state-select":
            self._state_filter = "" if event.value is Select.BLANK else str(event.value)
            self._offset = 0
            self._sync_pills()
            self.refresh_data()

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "tasks-problem-search":
            self._problem_id = event.value
            self._offset = 0
            if self._debounce_timer is not None:
                self._debounce_timer.stop()
            self._debounce_timer = self.set_timer(0.3, self.refresh_data)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "tasks-problem-search":
            self._problem_id = event.value.strip()
            self._offset = 0
            if self._debounce_timer is not None:
                self._debounce_timer.stop()
                self._debounce_timer = None
            self.refresh_data()

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id == "tasks-table":
            self.shell.push_view("task_detail", {"id": str(event.row_key.value)})

    def on_data_table_pager_page_changed(self, event: DataTablePager.PageChanged) -> None:
        self._offset = event.offset
        self.refresh_data()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "tasks-refresh-btn":
            self.refresh_data()
        elif bid == "tasks-clear-problem-btn":
            self._problem_id = ""
            self._offset = 0
            inp = self.query_one("#tasks-problem-search", Input)
            with inp.prevent(Input.Changed):
                inp.value = ""
            self.refresh_data()
        elif bid == "tasks-open-problem-btn":
            item = self._selected_item()
            if item and item.get("problem_id"):
                self.shell.push_view("problem_detail", {"id": str(item["problem_id"])})
        elif bid == "tasks-copy-id-btn":
            tid = self.yank_selected()
            if tid:
                self.tlmc_app.copy_text(tid)
        elif bid.startswith("task-pill-"):
            raw = bid.removeprefix("task-pill-")
            self._state_filter = "" if raw == "all" else raw
            self._offset = 0
            sel = self.query_one("#tasks-state-select", Select)
            with sel.prevent(Select.Changed):
                sel.value = self._state_filter
            self._sync_pills()
            self.refresh_data()
        elif bid.startswith("task-open-"):
            full_id = self._items_by_btn_id.get(bid, bid.removeprefix("task-open-"))
            self.shell.push_view("task_detail", {"id": full_id})
