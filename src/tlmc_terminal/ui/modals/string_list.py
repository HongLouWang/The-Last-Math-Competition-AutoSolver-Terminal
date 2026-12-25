"""Structured modal editor for string_list config keys (e.g. isolation.blocked_urls)."""

from __future__ import annotations

from collections.abc import Callable

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Static


class StringListModal(ModalScreen[None]):
    """Add, reorder, and delete entries in a list[str] configuration field."""

    BINDINGS = [("escape", "dismiss", "Cancel")]

    def __init__(
        self,
        field_path: str,
        initial: list[str],
        *,
        on_apply: Callable[[list[str]], None],
    ) -> None:
        super().__init__(id="string-list-modal")
        self._field_path = field_path
        self._items: list[str] = [str(x) for x in initial]
        self._on_apply = on_apply

    def compose(self) -> ComposeResult:
        with Vertical(classes="modal-card"):
            yield Static(f"Edit List: {self._field_path}", classes="section-title")
            yield Vertical(id="sl-list-host")
            with Horizontal(classes="row gap-1"):
                yield Input(placeholder="New entry...", id="sl-new-item")
                yield Button("+ Add", id="sl-add-btn", variant="primary")
            with Horizontal(classes="row gap-1"):
                yield Button("Cancel", id="sl-cancel-btn")
                yield Button("Apply", id="sl-apply-btn", variant="primary")

    def on_mount(self) -> None:
        self.call_after_refresh(self._refresh_list)

    async def _refresh_list(self) -> None:
        host = self.query_one("#sl-list-host", Vertical)
        await host.remove_children()
        if not self._items:
            await host.mount(Static("List is empty.", classes="muted"))
            return
        for idx, val in enumerate(self._items):
            await host.mount(
                Horizontal(
                    Static(f"{idx + 1}. {val}"),
                    Button("✕", id=f"sl-del-{idx}", variant="error"),
                    classes="row gap-1",
                )
            )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "sl-cancel-btn":
            self.dismiss(None)
        elif bid == "sl-apply-btn":
            self._on_apply(self._items)
            self.dismiss(None)
        elif bid == "sl-add-btn":
            val = self.query_one("#sl-new-item", Input).value.strip()
            if val:
                self._items.append(val)
                self.query_one("#sl-new-item", Input).value = ""
                self.call_after_refresh(self._refresh_list)
        elif bid.startswith("sl-del-"):
            i = int(bid.removeprefix("sl-del-"))
            if 0 <= i < len(self._items):
                self._items.pop(i)
                self.call_after_refresh(self._refresh_list)
