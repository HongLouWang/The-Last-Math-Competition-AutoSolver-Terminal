"""PinTaskModal: pin or unpin a task's execution profile and optional account."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Select, Static

from tlmc_terminal.api.client import ApiError

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp


class PinTaskModal(ModalScreen[None]):
    """Modal dialog for POST /api/v1/tasks/:id/pin and POST /api/v1/tasks/:id/unpin."""

    BINDINGS = [("escape", "dismiss", "Cancel")]

    def __init__(
        self,
        task_id: str,
        *,
        current_profile: str | None = None,
        on_updated: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(id="pin-task-modal")
        self._task_id = task_id
        self._current_profile = current_profile or ""
        self._on_updated = on_updated
        self._profiles: list[dict[str, Any]] = []

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        with Vertical(classes="modal-card"):
            yield Static(tr.t("taskPin.title", id=self._task_id[:8]), classes="section-title")
            yield Label(tr.t("taskPin.profile"))
            yield Select([("Loading...", "")], value="", id="pin-profile-select")
            yield Label(tr.t("taskPin.account"))
            yield Input(value="", placeholder="Optional account name (blank = auto)", id="pin-account-input")
            with Horizontal(classes="row gap-1"):
                yield Button(tr.t("common.cancel"), id="pin-cancel-btn")
                yield Button(tr.t("taskPin.unpin"), id="pin-unpin-btn", variant="warning")
                yield Button(tr.t("taskPin.pin"), id="pin-submit-btn", variant="primary")

    def on_mount(self) -> None:
        self._load_profiles()

    @work(exclusive=True)
    async def _load_profiles(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            resp = await client.api_json("GET", "profiles")
            self._profiles = list(resp.get("items") or []) if isinstance(resp, dict) else []
        except ApiError:
            self._profiles = []
        sel = self.query_one("#pin-profile-select", Select)
        opts = [
            (f"{p.get('name')} ({p.get('coding_agent')}/{p.get('provider_id')}/{p.get('model_id')})", str(p.get("name")))
            for p in self._profiles
        ]
        if not opts:
            opts = [("(no profiles available)", "")]
        sel.set_options(opts)
        if self._current_profile and any(v == self._current_profile for _, v in opts):
            sel.value = self._current_profile
        else:
            sel.value = opts[0][1]

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "pin-cancel-btn":
            self.dismiss(None)
        elif bid == "pin-submit-btn":
            self._submit_pin()
        elif bid == "pin-unpin-btn":
            self._submit_unpin()

    @work(exclusive=True)
    async def _submit_pin(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        prof_val = self.query_one("#pin-profile-select", Select).value
        if prof_val in (Select.BLANK, ""):
            self.app.notify("Please select a profile to pin.", severity="error")
            return
        acct_name = self.query_one("#pin-account-input", Input).value.strip() or None
        payload: dict[str, Any] = {"profile_name": str(prof_val)}
        if acct_name:
            payload["account_name"] = acct_name
        try:
            await client.api_json("POST", f"tasks/{self._task_id}/pin", payload)
            self.app.notify(self.tlmc_app.translator.t("toast.actionOk"))
            if self._on_updated is not None:
                self._on_updated()
            self.dismiss(None)
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")

    @work(exclusive=True)
    async def _submit_unpin(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            await client.api_json("POST", f"tasks/{self._task_id}/unpin", {})
            self.app.notify(self.tlmc_app.translator.t("toast.actionOk"))
            if self._on_updated is not None:
                self._on_updated()
            self.dismiss(None)
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
