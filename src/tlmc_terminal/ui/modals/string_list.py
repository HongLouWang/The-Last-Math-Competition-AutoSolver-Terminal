"""Structured modal editor/viewer for string_list config keys (e.g. isolation.blocked_urls)."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Static

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp


class StringListModal(ModalScreen[None]):
    """View, add, edit inline, reorder (up/down), and delete entries in a list[str] config field."""

    BINDINGS = [("escape", "dismiss", "Cancel")]

    def __init__(
        self,
        field_path: str,
        initial: list[str],
        *,
        on_apply: Callable[[list[str]], None] | None = None,
        read_only: bool = False,
    ) -> None:
        super().__init__(id="string-list-modal")
        self._field_path = field_path
        self._items: list[str] = [str(x) for x in initial]
        self._on_apply = on_apply
        self._read_only = read_only

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        title_key = "config.viewListTitle" if self._read_only else "config.editListTitle"
        with Vertical(classes="modal-card"):
            yield Static(tr.t(title_key, field=self._field_path), classes="section-title")
            yield Vertical(id="sl-list-host")
            if not self._read_only:
                with Horizontal(classes="row gap-1"):
                    yield Input(placeholder=tr.t("config.newEntryPlaceholder"), id="sl-new-item")
                    yield Button(tr.t("config.addEntry"), id="sl-add-btn", variant="primary", disabled=True)
            with Horizontal(classes="row gap-1"):
                yield Button(tr.t("common.close" if self._read_only else "common.cancel"), id="sl-cancel-btn")
                if not self._read_only:
                    yield Button(tr.t("config.applyList"), id="sl-apply-btn", variant="primary")

    def on_mount(self) -> None:
        self.call_after_refresh(self._refresh_list)

    async def _refresh_list(self) -> None:
        tr = self.tlmc_app.translator
        host = self.query_one("#sl-list-host", Vertical)
        await host.remove_children()
        if not self._items:
            await host.mount(Static(tr.t("config.listEmpty"), classes="muted"))
            return
        for idx, val in enumerate(self._items):
            if self._read_only:
                await host.mount(Static(f"{idx + 1}. {val}", markup=False))
            else:
                await host.mount(
                    Horizontal(
                        Static(f"{idx + 1}.", classes="muted"),
                        Input(value=val, id=f"sl-edit-{idx}"),
                        Button("↑", id=f"sl-up-{idx}", disabled=idx == 0),
                        Button("↓", id=f"sl-down-{idx}", disabled=idx == len(self._items) - 1),
                        Button("✕", id=f"sl-del-{idx}", variant="error"),
                        classes="row gap-1",
                    )
                )

    def _add_current_entry(self) -> None:
        inp = self.query_one("#sl-new-item", Input)
        val = inp.value.strip()
        if val:
            self._items.append(val)
            inp.value = ""
            self.query_one("#sl-add-btn", Button).disabled = True
            self.call_after_refresh(self._refresh_list)

    def on_input_changed(self, event: Input.Changed) -> None:
        iid = event.input.id or ""
        if iid == "sl-new-item" and not self._read_only:
            self.query_one("#sl-add-btn", Button).disabled = not bool(event.value.strip())
        elif iid.startswith("sl-edit-"):
            idx = int(iid.removeprefix("sl-edit-"))
            if 0 <= idx < len(self._items):
                self._items[idx] = event.value

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "sl-new-item" and not self._read_only:
            self._add_current_entry()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "sl-cancel-btn":
            self.dismiss(None)
        elif bid == "sl-apply-btn":
            cleaned = [x.strip() for x in self._items if x.strip()]
            if self._on_apply is not None:
                self._on_apply(cleaned)
            self.dismiss(None)
        elif bid == "sl-add-btn":
            self._add_current_entry()
        elif bid.startswith("sl-up-"):
            i = int(bid.removeprefix("sl-up-"))
            if 0 < i < len(self._items):
                self._items[i - 1], self._items[i] = self._items[i], self._items[i - 1]
                self.call_after_refresh(self._refresh_list)
        elif bid.startswith("sl-down-"):
            i = int(bid.removeprefix("sl-down-"))
            if 0 <= i < len(self._items) - 1:
                self._items[i + 1], self._items[i] = self._items[i], self._items[i + 1]
                self.call_after_refresh(self._refresh_list)
        elif bid.startswith("sl-del-"):
            i = int(bid.removeprefix("sl-del-"))
            if 0 <= i < len(self._items):
                self._items.pop(i)
                self.call_after_refresh(self._refresh_list)
