"""Generic modal to inspect and copy untruncated JSON / error / SHA details."""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Static, TextArea

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp


class TextDetailModal(ModalScreen[None]):
    """Read-only modal displaying untruncated text or JSON with one-click copy."""

    BINDINGS = [("escape", "dismiss", "Close")]

    def __init__(self, title: str, body: str) -> None:
        super().__init__(id="text-detail-modal")
        self._title = title
        self._body = body

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        with Vertical(classes="modal-card"):
            yield Static(self._title, classes="section-title", markup=False)
            yield TextArea(self._body, read_only=True, id="text-detail-body")
            with Horizontal(classes="row gap-1"):
                yield Button(tr.t("common.copy"), id="text-detail-copy-btn", variant="primary")
                yield Button(tr.t("common.close"), id="text-detail-close-btn")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "text-detail-copy-btn":
            self.tlmc_app.copy_text(self._body)
        elif event.button.id == "text-detail-close-btn":
            self.dismiss(None)
