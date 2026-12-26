"""Dual-mode (local .json file + clipboard) Routing Topology Export & Import modals."""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Label, Static, TextArea

from tlmc_terminal.api.client import ApiError

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp


def _write_text_atomic(dest: Path, text: str) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tlmc-topology-", suffix=".tmp", dir=str(dest.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp_name, dest)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


class RoutingExportModal(ModalScreen[None]):
    """Export redacted routing topology to clipboard and/or a local .json file."""

    BINDINGS = [("escape", "dismiss", "Close")]

    def __init__(self, bundle_text: str) -> None:
        super().__init__(id="routing-export-modal")
        self._bundle_text = bundle_text

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        default_path = str(Path.cwd() / "tlmc-routing-topology.json")
        with Vertical(classes="modal-card"):
            yield Static(tr.t("routing.exportTopology"), classes="section-title")
            yield Static(tr.t("routing.exportHint"), classes="muted")
            yield TextArea(self._bundle_text, read_only=True, id="routing-export-preview")
            yield Label(tr.t("routing.filePathLabel"))
            with Horizontal(classes="row gap-1"):
                yield Input(value=default_path, id="routing-export-path-input")
                yield Button(tr.t("routing.saveToFile"), id="routing-export-save-btn", variant="primary")
            with Horizontal(classes="row gap-1"):
                yield Button(tr.t("routing.copyToClipboard"), id="routing-export-copy-btn")
                yield Button(tr.t("common.close"), id="routing-export-close-btn")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "routing-export-close-btn":
            self.dismiss(None)
        elif bid == "routing-export-copy-btn":
            self.tlmc_app.copy_text(self._bundle_text)
        elif bid == "routing-export-save-btn":
            raw_path = self.query_one("#routing-export-path-input", Input).value.strip()
            if not raw_path:
                self.app.notify(self.tlmc_app.translator.t("routing.filePathRequired"), severity="error")
                return
            dest = Path(raw_path).expanduser()
            try:
                _write_text_atomic(dest, self._bundle_text + "\n")
                self.app.notify(self.tlmc_app.translator.t("routing.exportSaved", path=str(dest)))
            except OSError as exc:
                self.app.notify(f"{exc}", severity="error")


class RoutingImportModal(ModalScreen[None]):
    """Import redacted routing topology from a local .json file or pasted JSON (POST /api/v1/routing/import)."""

    BINDINGS = [("escape", "dismiss", "Cancel")]

    def __init__(self, *, on_imported: Callable[[], None] | None = None) -> None:
        super().__init__(id="routing-import-modal")
        self._on_imported = on_imported

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        with Vertical(classes="modal-card"):
            yield Static(tr.t("routing.importTopology"), classes="section-title")
            yield Static(tr.t("routing.importHint"), classes="muted")
            yield Label(tr.t("routing.filePathLabel"))
            with Horizontal(classes="row gap-1"):
                yield Input(placeholder="/path/to/tlmc-routing-topology.json", id="routing-import-path-input")
                yield Button(tr.t("routing.loadFromFile"), id="routing-import-load-file-btn")
            yield Label(tr.t("routing.importJsonLabel"))
            yield TextArea("", id="routing-import-textarea")
            yield Checkbox(tr.t("routing.importOverwrite"), value=False, id="routing-import-overwrite")
            yield Static("", id="routing-import-error", classes="card-err hidden", markup=False)
            with Horizontal(classes="row gap-1"):
                yield Button(tr.t("common.cancel"), id="routing-import-cancel-btn")
                yield Button(tr.t("routing.importApply"), id="routing-import-submit-btn", variant="primary")

    def _set_error(self, msg: str) -> None:
        err = self.query_one("#routing-import-error", Static)
        if msg:
            err.update(msg)
            err.remove_class("hidden")
        else:
            err.update("")
            err.add_class("hidden")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "routing-import-cancel-btn":
            self.dismiss(None)
        elif bid == "routing-import-load-file-btn":
            self._load_file()
        elif bid == "routing-import-submit-btn":
            self._submit()

    def _load_file(self) -> None:
        raw_path = self.query_one("#routing-import-path-input", Input).value.strip()
        if not raw_path:
            self._set_error(self.tlmc_app.translator.t("routing.filePathRequired"))
            return
        src = Path(raw_path).expanduser()
        try:
            content = src.read_text(encoding="utf-8")
        except OSError as exc:
            self._set_error(str(exc))
            return
        self.query_one("#routing-import-textarea", TextArea).load_text(content)
        self._set_error("")

    @work(exclusive=True)
    async def _submit(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        raw_json = self.query_one("#routing-import-textarea", TextArea).text.strip()
        if not raw_json:
            self._set_error(self.tlmc_app.translator.t("routing.importInvalidJson"))
            return
        try:
            parsed: Any = json.loads(raw_json)
            if not isinstance(parsed, dict):
                raise ValueError("JSON root must be an object")
        except ValueError as exc:
            self._set_error(f"{self.tlmc_app.translator.t('routing.importInvalidJson')}: {exc}")
            return
        overwrite = self.query_one("#routing-import-overwrite", Checkbox).value
        self._set_error("")
        try:
            await client.api_json("POST", "routing/import", {"bundle": parsed, "overwrite": overwrite})
            self.app.notify(self.tlmc_app.translator.t("routing.importSuccess"))
            if self._on_imported is not None:
                self._on_imported()
            self.dismiss(None)
        except ApiError as exc:
            self._set_error(f"{exc.code}: {exc.detail}")
