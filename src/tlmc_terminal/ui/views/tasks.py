"""TasksView: 15s silent SWR polling, 13-state filtering, crash/heartbeat indicators, and pagination."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Select, Static

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.ui.widgets.pager import DataTablePager
from tlmc_terminal.ui.widgets.status_badge import status_text

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp
    from tlmc_terminal.ui.shell import AppShellScreen

_QUICK_STATES = ("", "READY_TO_SUBMIT", "PROVING", "REVIEWING", "PAUSED_QUOTA", "CRASHED")
_ALL_STATES = (
    "",
    "QUEUED",
    "PROVING",
    "CHECKING",
    "REVIEWING",
    "READY_TO_SUBMIT",
    "SUBMITTED",
    "PAUSED_QUOTA",
    "PAUSED_MANUAL",
    "CRASHED",
    "UNPROVABLE",
    "FAILED_CHECKS",
    "FAILED_REVIEW",
    "ABORTED",
)


class TasksView(Vertical):
    """Filterable, 15s auto-polled Tasks table."""

    def __init__(self, *, initial_state: dict[str, Any] | None = None) -> None:
        super().__init__(id="tasks-view")
        st = initial_state or {}
        self._state_filter: str = str(st.get("state") or "")
        self._offset: int = int(st.get("offset") or 0)
        self._limit: int = 50

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    @property
    def shell(self) -> AppShellScreen:
        return self.screen  # type: ignore[return-value]

    def export_state(self) -> dict[str, Any]:
        return {"state": self._state_filter, "offset": self._offset}

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        yield Static(tr.t("tasks.title"), classes="section-title")
        with Horizontal(classes="row gap-1"):
            for st in _QUICK_STATES:
                lbl = tr.t("common.all") if not st else st
                cls = "pill-btn active-pill" if st == self._state_filter else "pill-btn"
                yield Button(lbl, id=f"task-pill-{st or 'all'}", classes=cls)
        opts = [(tr.t("common.all") if not s else s, s) for s in _ALL_STATES]
        yield Select(opts, value=self._state_filter, id="tasks-state-select")
        yield DataTable(id="tasks-table", cursor_type="row")
        yield Horizontal(id="tasks-quick-links", classes="row gap-1")
        yield DataTablePager(limit=self._limit, id="tasks-pager")

    def on_mount(self) -> None:
        tbl = self.query_one("#tasks-table", DataTable)
        tbl.add_columns("Task", "Problem", "State", "Round", "Prover", "Rework", "Crashes", "Alive", "Created")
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
        try:
            resp = await client.api_json("GET", f"tasks?{urlencode(qs)}")
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
            return
        items = list(resp.get("items") or [])
        total = int(resp.get("total", len(items)))
        tbl = self.query_one("#tasks-table", DataTable)
        prev_cursor = tbl.cursor_row
        tbl.clear()
        links = self.query_one("#tasks-quick-links", Horizontal)
        await links.remove_children()
        tr = self.tlmc_app.translator
        for idx, item in enumerate(items):
            tid = str(item.get("id", ""))
            prover = " / ".join(x for x in (item.get("prover_provider"), item.get("prover_model")) if x) or "-"
            rw = f"of #{item['rework_of_submission_id']}" if item.get("rework_of_submission_id") is not None else "-"
            alive = "● yes" if item.get("alive") else "○ no"
            tbl.add_row(
                tid[:8],
                str(item.get("problem_id", "")),
                status_text(str(item.get("state", "")), tr),
                f"#{item.get('round', 0)}",
                prover,
                rw,
                str(item.get("crash_count", 0)),
                alive,
                str(item.get("created_at") or "-")[:16].replace("T", " "),
                key=tid,
            )
            if idx < 8:
                await links.mount(Button(f"Open {tid[:8]}", id=f"task-open-{tid[:8]}", classes="pill-btn"))
        if tbl.row_count > 0:
            tbl.move_cursor(row=min(prev_cursor, tbl.row_count - 1))
        self.query_one("#tasks-pager", DataTablePager).update_state(
            offset=self._offset, limit=self._limit, total=total
        )
        self._items_by_short = {str(i.get("id", ""))[:8]: str(i.get("id", "")) for i in items}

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

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id == "tasks-table":
            self.shell.push_view("task_detail", {"id": str(event.row_key.value)})

    def on_data_table_pager_page_changed(self, event: DataTablePager.PageChanged) -> None:
        self._offset = event.offset
        self.refresh_data()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid.startswith("task-pill-"):
            raw = bid.removeprefix("task-pill-")
            self._state_filter = "" if raw == "all" else raw
            self._offset = 0
            self.query_one("#tasks-state-select", Select).value = self._state_filter
            self._sync_pills()
            self.refresh_data()
        elif bid.startswith("task-open-"):
            short = bid.removeprefix("task-open-")
            full_id = getattr(self, "_items_by_short", {}).get(short, short)
            self.shell.push_view("task_detail", {"id": full_id})
