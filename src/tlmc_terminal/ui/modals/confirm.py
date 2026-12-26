"""Reusable guarded ConfirmModal with optional input and checkbox slots."""

from __future__ import annotations

from dataclasses import dataclass

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Label, Static


@dataclass(frozen=True)
class ConfirmResult:
    confirmed: bool
    text: str = ""
    checked: bool = False


class ConfirmModal(ModalScreen[ConfirmResult | None]):
    """Centered confirmation dialog for high-impact write mutations."""

    BINDINGS = [("escape", "cancel", "Cancel")]

    def __init__(
        self,
        *,
        title: str,
        description: str = "",
        confirm_label: str | None = None,
        cancel_label: str | None = None,
        destructive: bool = False,
        input_label: str | None = None,
        input_placeholder: str = "",
        input_required: bool = False,
        checkbox_label: str | None = None,
        checkbox_default: bool = False,
    ) -> None:
        super().__init__(id="confirm-modal")
        self._title = title
        self._description = description
        self._confirm_label = confirm_label
        self._cancel_label = cancel_label
        self._destructive = destructive
        self._input_label = input_label
        self._input_placeholder = input_placeholder
        self._input_required = input_required
        self._checkbox_label = checkbox_label
        self._checkbox_default = checkbox_default

    def compose(self) -> ComposeResult:
        tr = getattr(self.app, "translator", None)
        confirm_lbl = self._confirm_label or (tr.t("common.confirm") if tr is not None else "Confirm")
        cancel_lbl = self._cancel_label or (tr.t("common.cancel") if tr is not None else "Cancel")
        with Vertical(classes="modal-card"):
            yield Static(self._title, classes="section-title")
            if self._description:
                yield Static(self._description, classes="muted")
            if self._input_label is not None:
                yield Label(self._input_label)
                yield Input(placeholder=self._input_placeholder, id="confirm-modal-input")
            if self._checkbox_label is not None:
                yield Checkbox(self._checkbox_label, value=self._checkbox_default, id="confirm-modal-checkbox")
            yield Static("", id="confirm-modal-error", classes="hidden")
            with Horizontal(classes="row gap-1"):
                yield Button(cancel_lbl, id="confirm-cancel-btn", variant="default")
                yield Button(
                    confirm_lbl,
                    id="confirm-accept-btn",
                    variant="error" if self._destructive else "primary",
                )

    def action_cancel(self) -> None:
        self.dismiss(None)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "confirm-cancel-btn":
            self.dismiss(None)
            return
        if event.button.id == "confirm-accept-btn":
            text_val = ""
            if self._input_label is not None:
                text_val = self.query_one("#confirm-modal-input", Input).value.strip()
                if self._input_required and not text_val:
                    tr = getattr(self.app, "translator", None)
                    err = self.query_one("#confirm-modal-error", Static)
                    err.update(tr.t("common.required") if tr is not None else "This field is required.")
                    err.remove_class("hidden")
                    return
            checked_val = False
            if self._checkbox_label is not None:
                checked_val = self.query_one("#confirm-modal-checkbox", Checkbox).value
            self.dismiss(ConfirmResult(confirmed=True, text=text_val, checked=checked_val))
