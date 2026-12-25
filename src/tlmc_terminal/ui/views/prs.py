"""PullRequestsView: PR state filtering, pagination, and shared PrDetailDrawer."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Static

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.ui.drawers.pr_detail import PrDetailDrawer
from tlmc_terminal.ui.widgets.pager import DataTablePager
from tlmc_terminal.ui.widgets.status_badge import status_text

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp

_PR_STATES = ("", "open", "merged", "closed", "superseded")


class PullRequestsView(Vertical):
    """Filterable, paginated Pull Requests list wired to PrDetailDrawer."""

    def __init__(self, *, initial_state: dict[str, Any] | None = None) -> None:
        super().__init__(id="prs-view")
        st = initial_state or {}
        self._state_filter: str = str(st.get("state") or "")
        self._offset: int = int(st.get("offset") or 0)
        self._limit: int = 50
        self._items: list[dict[str, Any]] = []

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def export_state(self) -> dict[str, Any]:
        return {"state": self._state_filter, "offset": self._offset}

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        yield Static(tr.t("prs.title"), classes="section-title")
        with Horizontal(classes="row gap-1"):
            for st in _PR_STATES:
                lbl = tr.t("common.all") if not st else st
                cls = "pill-btn active-pill" if st == self._state_filter else "pill-btn"
                yield Button(lbl, id=f"pr-pill-{st or 'all'}", classes=cls)
        yield DataTable(id="prs-table", cursor_type="row")
        yield Horizontal(id="prs-quick-actions", classes="row gap-1")
        yield DataTablePager(limit=self._limit, id="prs-pager")

    def on_mount(self) -> None:
        tbl = self.query_one("#prs-table", DataTable)
        tbl.add_columns("PR", "Problem", "Attempt", "State", "Branch", "Comments", "Rejection", "Created")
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
        for item in self._items:
            sid = int(item["id"])
            pr_lbl = f"#{item['pr_number']}" if item.get("pr_number") is not None else f"sub-{sid}"
            rej = item.get("rejection")
            rej_lbl = f"{rej.get('status')} ({rej.get('category') or '-'})" if isinstance(rej, dict) else "-"
            tbl.add_row(
                pr_lbl,
                str(item.get("problem_id") or "-"),
                f"#{item.get('attempt_no', 1)}",
                status_text(str(item.get("pr_state", "")), tr),
                str(item.get("branch") or "-")[:28],
                str(item.get("comments_count", 0)),
                rej_lbl,
                str(item.get("created_at") or "-")[:16].replace("T", " "),
                key=str(sid),
            )
            actions.mount(Button(f"{pr_lbl} {tr.t('common.details')}", id=f"pr-details-btn-{sid}", classes="pill-btn"))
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

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id == "prs-table":
            self.app.push_screen(PrDetailDrawer(int(event.row_key.value), on_mutated=self.refresh_data))

    def on_data_table_pager_page_changed(self, event: DataTablePager.PageChanged) -> None:
        self._offset = event.offset
        self.refresh_data()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid.startswith("pr-pill-"):
            raw = bid.removeprefix("pr-pill-")
            self._state_filter = "" if raw == "all" else raw
            self._offset = 0
            self._update_pills()
            self.refresh_data()
        elif bid.startswith("pr-details-btn-"):
            sid = int(bid.removeprefix("pr-details-btn-"))
            self.app.push_screen(PrDetailDrawer(sid, on_mutated=self.refresh_data))
