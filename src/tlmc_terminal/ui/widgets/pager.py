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
        self.limit = limit
        self.offset = 0
        self.total = 0

    def compose(self) -> ComposeResult:
        yield Button("◀ Prev", id="pager-prev", variant="default")
        yield Static("0–0 / 0", id="pager-summary")
        yield Button("Next ▶", id="pager-next", variant="default")

    def update_state(self, *, offset: int, limit: int, total: int) -> None:
        self.offset = max(0, offset)
        self.limit = max(1, limit)
        self.total = max(0, total)
        start = 0 if self.total == 0 else self.offset + 1
        end = min(self.total, self.offset + self.limit)
        self.query_one("#pager-summary", Static).update(f" {start}–{end} / {self.total} ")
        self.query_one("#pager-prev", Button).disabled = self.offset <= 0
        self.query_one("#pager-next", Button).disabled = (self.offset + self.limit) >= self.total

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "pager-prev" and self.offset > 0:
            event.stop()
            self.post_message(self.PageChanged(self, max(0, self.offset - self.limit)))
        elif event.button.id == "pager-next" and (self.offset + self.limit) < self.total:
            event.stop()
            self.post_message(self.PageChanged(self, self.offset + self.limit))
