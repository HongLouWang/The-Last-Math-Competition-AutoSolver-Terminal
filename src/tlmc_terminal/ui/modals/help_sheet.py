"""Keyboard shortcuts cheat-sheet modal."""

from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Static

_HELP_TEXT = """\
Navigation & Views:
  1  Overview          6  Activity & Audit
  2  Problems          7  AI & Routing
  3  Tasks             g  GitHub PAT Pool
  4  Pull Requests     8  PR Rework
  5  Context Search    9  System & Sessions
                       0  Configuration

Global Controls:
  Ctrl+P     Command Palette (views, pause, theme, language, logout)
  [ / Ctrl+B Toggle collapsible sidebar
  r / F5     Refresh global telemetry & active view
  Esc        Close drawer/modal or go back (restores list filters)
  /          Focus search / filter bar
  y          Copy selected ID or snippet (OS clipboard + OSC 52)
  o          Open external GitHub URL / PDF viewer
  ?          Show / hide this shortcut sheet
"""


class HelpSheetModal(ModalScreen[None]):
    BINDINGS = [("escape", "dismiss", "Close"), ("?", "dismiss", "Close")]

    def compose(self) -> ComposeResult:
        with Vertical(classes="modal-card"):
            yield Static("Keyboard Shortcuts", classes="section-title")
            yield Static(_HELP_TEXT)
            yield Button("Close", id="help-close-btn", variant="primary")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "help-close-btn":
            self.dismiss(None)
