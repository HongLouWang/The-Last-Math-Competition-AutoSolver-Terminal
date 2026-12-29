"""Modal collecting an ISO-8601 custom range for the Statistics view."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Static


def _valid_iso(raw: str) -> bool:
    try:
        datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


class StatsRangeModal(ModalScreen[tuple[str, str | None] | None]):
    """Ask for `since` (required) and `until` (optional) ISO-8601 datetimes."""

    BINDINGS = [("escape", "dismiss", "Cancel")]

    def __init__(self, translator: Any, *, since: str | None = None, until: str | None = None) -> None:
        super().__init__(id="stats-range-modal")
        self._tr = translator
        self._since = since or ""
        self._until = until or ""

    def compose(self) -> ComposeResult:
        with Vertical(classes="modal-card"):
            yield Static(self._tr.t("stats.custom.title"), classes="section-title")
            yield Input(value=self._since, placeholder=self._tr.t("stats.custom.since"), id="stats-since")
            yield Input(value=self._until, placeholder=self._tr.t("stats.custom.until"), id="stats-until")
            with Horizontal(classes="row gap-1"):
                yield Button(self._tr.t("common.cancel"), id="stats-cancel")
                yield Button(self._tr.t("stats.custom.apply"), id="stats-apply", variant="primary")

    def on_mount(self) -> None:
        self.query_one("#stats-since", Input).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "stats-cancel":
            self.dismiss(None)
            return
        if event.button.id == "stats-apply":
            self._apply()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self._apply()

    def _apply(self) -> None:
        since = self.query_one("#stats-since", Input).value.strip()
        until = self.query_one("#stats-until", Input).value.strip() or None
        if not since or not _valid_iso(since) or (until is not None and not _valid_iso(until)):
            self.app.notify(self._tr.t("stats.custom.invalid"), severity="error")
            return
        self.dismiss((since, until))
