"""ActivityView: incremental 8s live-tail Events (500-event ring buffer) and paginated Audit Logs."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

from rich.text import Text
from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.timer import Timer
from textual.widgets import Button, DataTable, Input, Select, Static

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.ui.modals.text_detail import TextDetailModal
from tlmc_terminal.ui.widgets.pager import DataTablePager

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp
    from tlmc_terminal.ui.shell import AppShellScreen

_CATEGORIES = ("all", "transitions", "accounts", "prs_sync", "audit_ctl", "errors")
_METHODS = [("Method: All", ""), ("GET", "GET"), ("POST", "POST"), ("PUT", "PUT"), ("DELETE", "DELETE")]
_MAX_BUFFER = 500


def classify_event_category(event_type: str) -> str:
    if event_type.startswith("ctl_"):
        return "audit_ctl"
    if event_type.startswith("account_") or event_type in ("resume_deferred", "task_account_rebound"):
        return "accounts"
    if "failed" in event_type or "unparseable" in event_type or event_type == "unprovable":
        return "errors"
    if event_type.startswith(("pr_", "rework_", "upstream_", "statement_", "triage_")):
        return "prs_sync"
    return "transitions"


class ActivityView(Vertical):
    """Two-tab Activity stream (Live Events with after_id cursor + Audit Logs)."""

    def __init__(self, *, initial_state: dict[str, Any] | None = None) -> None:
        super().__init__(id="activity-view")
        st = initial_state or {}
        self._active_tab = "audit" if st.get("tab") == "audit" else "events"
        self._category = str(st.get("cat") or "all")
        self._entity_q = str(st.get("q") or "")
        self._live_tail = True
        self._cursor_id = 0
        self._events: list[dict[str, Any]] = []
        self._audit_method = ""
        self._audit_status = ""
        self._audit_q = ""
        self._audit_offset = 0
        self._audit_limit = 50
        self._audit_items: list[dict[str, Any]] = []
        self._audit_debounce: Timer | None = None

    def focus_search(self) -> None:
        if self._active_tab == "audit":
            self.query_one("#audit-search-input", Input).focus()
        else:
            self.query_one("#act-entity-q", Input).focus()

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    @property
    def shell(self) -> AppShellScreen:
        return self.screen  # type: ignore[return-value]

    def export_state(self) -> dict[str, Any]:
        return {"tab": self._active_tab, "cat": self._category, "q": self._entity_q}

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        with Horizontal(classes="row gap-1"):
            yield Static(tr.t("activity.title"), classes="section-title")
            yield Button(tr.t("activity.liveTailOn"), id="activity-livetail-btn", variant="primary")
        with Horizontal(classes="row gap-1"):
            yield Button(tr.t("activity.tabEvents"), id="activity-tab-events", classes="pill-btn")
            yield Button(tr.t("activity.tabAudit"), id="activity-tab-audit", classes="pill-btn")

        with Vertical(id="activity-pane-events"):
            with Horizontal(classes="row gap-1"):
                for cat in _CATEGORIES:
                    cls = "pill-btn active-pill" if cat == self._category else "pill-btn"
                    yield Button(cat, id=f"act-cat-{cat}", classes=cls)
                yield Input(value=self._entity_q, placeholder="Filter type / problem / task...", id="act-entity-q")
            yield Vertical(id="activity-events-body")

        with Vertical(id="activity-pane-audit", classes="hidden"):
            with Horizontal(classes="row gap-1"):
                yield Select(_METHODS, value="", id="audit-method-select")
                yield Input(placeholder="Status (e.g. 200)", id="audit-status-input")
                yield Input(placeholder="Search path / detail...", id="audit-search-input")
            yield DataTable(id="audit-logs-table", cursor_type="row")
            yield DataTablePager(limit=self._audit_limit, id="audit-pager")

    def on_mount(self) -> None:
        tr = self.tlmc_app.translator
        self.query_one("#audit-logs-table", DataTable).add_columns(
            tr.t("col.timestamp"), tr.t("col.session"), tr.t("col.method"),
            tr.t("col.path"), tr.t("col.status"), tr.t("col.detail"),
        )
        self._apply_tab()
        self.refresh_data()
        self.set_interval(8.0, self._poll_events_tick)

    def _poll_events_tick(self) -> None:
        store = self.tlmc_app.telemetry
        if self._live_tail and self._active_tab == "events" and (store is None or store.auto_poll):
            self._fetch_events_incremental()

    def refresh_data(self) -> None:
        if self._active_tab == "audit":
            self._fetch_audit_logs()
        else:
            self._fetch_events_incremental()

    def _apply_tab(self) -> None:
        for tab in ("events", "audit"):
            btn = self.query_one(f"#activity-tab-{tab}", Button)
            pane = self.query_one(f"#activity-pane-{tab}", Vertical)
            if tab == self._active_tab:
                btn.add_class("active-pill")
                pane.remove_class("hidden")
            else:
                btn.remove_class("active-pill")
                pane.add_class("hidden")
        lt_btn = self.query_one("#activity-livetail-btn", Button)
        if self._active_tab == "events":
            lt_btn.remove_class("hidden")
        else:
            lt_btn.add_class("hidden")

    @work(exclusive=True, group="events_tail")
    async def _fetch_events_incremental(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            resp = await client.api_json("GET", f"events?after_id={self._cursor_id}&limit=100")
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
            return
        items = list(resp.get("items") or [])
        if items:
            next_id = resp.get("next_after_id")
            if isinstance(next_id, int):
                self._cursor_id = max(self._cursor_id, next_id)
            else:
                self._cursor_id = max(self._cursor_id, *(int(e["id"]) for e in items))
            seen = {int(e["id"]) for e in self._events}
            merged = self._events + [e for e in items if int(e["id"]) not in seen]
            merged.sort(key=lambda e: int(e["id"]), reverse=True)
            self._events = merged[:_MAX_BUFFER]
        await self._render_events_list()

    async def _render_events_list(self) -> None:
        body = self.query_one("#activity-events-body", Vertical)
        await body.remove_children()
        needle = self._entity_q.strip().lower()
        filtered = []
        for ev in self._events:
            if self._category != "all" and classify_event_category(str(ev.get("type", ""))) != self._category:
                continue
            if needle:
                hay = f"{ev.get('type', '')} {ev.get('problem_id', '')} {ev.get('task_id', '')} {json.dumps(ev.get('payload') or {})}".lower()
                if needle not in hay:
                    continue
            filtered.append(ev)
        if not filtered:
            await body.mount(Static(self.tlmc_app.translator.t("common.empty"), classes="muted"))
            return
        for ev in filtered[:500]:
            ts = str(ev.get("ts") or "")[:19].replace("T", " ")
            payload = ev.get("payload") or {}
            chips = " ".join(f"{k}={str(v)[:64]}" for k, v in payload.items())
            await body.mount(
                Static(
                    f"#{ev.get('id')}  {ts}  [{ev.get('type')}]  prob={ev.get('problem_id') or '-'}  task={str(ev.get('task_id') or '-')[:8]}  {chips}",
                    markup=False,
                )
            )

    @work(exclusive=True, group="audit_logs")
    async def _fetch_audit_logs(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        qs: dict[str, Any] = {"limit": self._audit_limit, "offset": self._audit_offset}
        if self._audit_method:
            qs["method"] = self._audit_method
        if self._audit_status.strip().isdigit():
            qs["status"] = self._audit_status.strip()
        if self._audit_q.strip():
            qs["q"] = self._audit_q.strip()
        try:
            resp = await client.api_json("GET", f"audit-logs?{urlencode(qs)}")
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
            return
        items = list(resp.get("items") or [])
        self._audit_items = items
        tbl = self.query_one("#audit-logs-table", DataTable)
        tbl.clear()
        for row in items:
            detail = row.get("detail")
            det_str = json.dumps(detail, ensure_ascii=False) if isinstance(detail, dict) else str(detail or "-")
            st_code = row.get("status")
            st_cell: Any = str(st_code or "-")
            if isinstance(st_code, int):
                st_cell = Text(str(st_code), style="bold #f87171" if st_code >= 400 else "bold #34d399")
            tbl.add_row(
                str(row.get("ts") or "-")[:19].replace("T", " "),
                str(row.get("session_id") or "-"),
                str(row.get("method") or "-"),
                str(row.get("path") or "-"),
                st_cell,
                det_str[:64],
                key=str(row.get("id")),
            )
        self.query_one("#audit-pager", DataTablePager).update_state(
            offset=self._audit_offset, limit=self._audit_limit, total=int(resp.get("total", len(items)))
        )

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id == "audit-logs-table":
            rid = str(event.row_key.value)
            row = next((r for r in self._audit_items if str(r.get("id")) == rid), None)
            if row is not None:
                title = f"Audit #{rid} — {row.get('method', '')} {row.get('path', '')} ({row.get('status', '')})"
                body = json.dumps(row, indent=2, ensure_ascii=False)
                self.app.push_screen(TextDetailModal(title, body))

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "audit-method-select":
            self._audit_method = "" if event.value is Select.BLANK else str(event.value)
            self._audit_offset = 0
            self._fetch_audit_logs()

    def on_input_changed(self, event: Input.Changed) -> None:
        iid = event.input.id
        if iid == "act-entity-q":
            self._entity_q = event.value
            self._render_events_worker()
        elif iid == "audit-status-input":
            self._audit_status = event.value
            self._audit_offset = 0
            self._fetch_audit_logs()
        elif iid == "audit-search-input":
            self._audit_q = event.value
            self._audit_offset = 0
            if self._audit_debounce is not None:
                self._audit_debounce.stop()
            self._audit_debounce = self.set_timer(0.2, self._fetch_audit_logs)

    @work(exclusive=True, group="events_render")
    async def _render_events_worker(self) -> None:
        await self._render_events_list()

    def on_data_table_pager_page_changed(self, event: DataTablePager.PageChanged) -> None:
        self._audit_offset = event.offset
        self._fetch_audit_logs()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        tr = self.tlmc_app.translator
        if bid == "activity-tab-events":
            self._active_tab = "events"
            self._apply_tab()
            self._fetch_events_incremental()
        elif bid == "activity-tab-audit":
            self._active_tab = "audit"
            self._apply_tab()
            self._fetch_audit_logs()
        elif bid == "activity-livetail-btn":
            self._live_tail = not self._live_tail
            event.button.label = tr.t("activity.liveTailOn") if self._live_tail else tr.t("activity.liveTailOff")
        elif bid.startswith("act-cat-"):
            self._category = bid.removeprefix("act-cat-")
            for cat in _CATEGORIES:
                b = self.query_one(f"#act-cat-{cat}", Button)
                if cat == self._category:
                    b.add_class("active-pill")
                else:
                    b.remove_class("active-pill")
            self._render_events_worker()
