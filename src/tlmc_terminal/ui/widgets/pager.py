"""Reusable pagination bar widget for DataTables."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.message import Message
from textual.widgets import Button, Static


class DataTablePager(Horizontal):
    """Prev/Next pagination control emitting PageChanged(offset)."""

    class PageChanged(Message):
        def __init__(self, pager: DataTablePager, offset: int) -> None:
            super().__init__()
            self.pager = pager
            self.offset = offset

    def __init__(self, *, limit: int = 50, id: str | None = None) -> None:
        super().__init__(id=id, classes="row gap-1")
        self.page_limit = limit
        self.page_offset = 0
        self.page_total = 0

    def compose(self) -> ComposeResult:
        tr = getattr(self.app, "translator", None)
        prev_lbl = tr.t("pager.prev") if tr is not None else "◀ Prev"
        next_lbl = tr.t("pager.next") if tr is not None else "Next ▶"
        yield Button(prev_lbl, id="pager-prev", variant="default")
        yield Static("0–0 / 0", id="pager-summary")
        yield Button(next_lbl, id="pager-next", variant="default")

    def update_state(self, *, offset: int, limit: int, total: int) -> None:
        self.page_offset = max(0, offset)
        self.page_limit = max(1, limit)
        self.page_total = max(0, total)
        start = 0 if self.page_total == 0 else self.page_offset + 1
        end = min(self.page_total, self.page_offset + self.page_limit)
        self.query_one("#pager-summary", Static).update(f" {start}–{end} / {self.page_total} ")
        self.query_one("#pager-prev", Button).disabled = self.page_offset <= 0
        self.query_one("#pager-next", Button).disabled = (self.page_offset + self.page_limit) >= self.page_total

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "pager-prev" and self.page_offset > 0:
            event.stop()
            self.post_message(self.PageChanged(self, max(0, self.page_offset - self.page_limit)))
        elif event.button.id == "pager-next" and (self.page_offset + self.page_limit) < self.page_total:
            event.stop()
            self.post_message(self.PageChanged(self, self.page_offset + self.page_limit))
