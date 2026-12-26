"""PinTaskModal: pin or unpin a task's execution profile and compatible account."""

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
        self._accounts: list[dict[str, Any]] = []

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        with Vertical(classes="modal-card"):
            yield Static(tr.t("taskPin.title", id=self._task_id[:8]), classes="section-title")
            yield Static(tr.t("taskPin.desc"), classes="muted")
            yield Label(tr.t("taskPin.profile"))
            yield Select([("Loading...", "")], value="", id="pin-profile-select")
            yield Label(tr.t("taskPin.account"))
            yield Select([(tr.t("taskPin.accountAuto"), "")], value="", id="pin-account-select")
            yield Input(value="", placeholder="Optional account name (blank = auto)", id="pin-account-input")
            with Horizontal(classes="row gap-1"):
                yield Button(tr.t("common.cancel"), id="pin-cancel-btn")
                if self._current_profile:
                    yield Button(tr.t("taskPin.unpin"), id="pin-unpin-btn", variant="warning")
                yield Button(tr.t("taskPin.pin"), id="pin-submit-btn", variant="primary")

    def on_mount(self) -> None:
        self._load_profiles_and_accounts()

    @work(exclusive=True)
    async def _load_profiles_and_accounts(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            resp = await client.api_json("GET", "profiles")
            self._profiles = list(resp.get("items") or []) if isinstance(resp, dict) else []
        except ApiError:
            self._profiles = []
        try:
            acct_resp = await client.api_json("GET", "accounts")
            self._accounts = list(acct_resp.get("accounts") or []) if isinstance(acct_resp, dict) else []
        except Exception:  # noqa: BLE001
            self._accounts = []
        sel = self.query_one("#pin-profile-select", Select)
        opts = [
            (f"{p.get('name')} ({p.get('coding_agent')}/{p.get('provider_id')}/{p.get('model_id')})", str(p.get("name")))
            for p in self._profiles
        ]
        if not opts:
            opts = [("(no profiles available)", "")]
        with sel.prevent(Select.Changed):
            sel.set_options(opts)
            if self._current_profile and any(v == self._current_profile for _, v in opts):
                sel.value = self._current_profile
            else:
                sel.value = opts[0][1]
        self._sync_compatible_accounts(reset_input=False)

    def _sync_compatible_accounts(self, *, reset_input: bool) -> None:
        tr = self.tlmc_app.translator
        prof_val = self.query_one("#pin-profile-select", Select).value
        pname = "" if prof_val is Select.BLANK else str(prof_val)
        prof = next((p for p in self._profiles if str(p.get("name")) == pname), None)
        compat: list[dict[str, Any]] = []
        if prof is not None:
            pid = str(prof.get("provider_id") or "")
            allowed = set(str(x) for x in (prof.get("allowed_accounts") or []))
            for a in self._accounts:
                if str(a.get("provider_id") or "") != pid:
                    continue
                if allowed and str(a.get("name") or "") not in allowed:
                    continue
                compat.append(a)
        aopts: list[tuple[str, str]] = [(tr.t("taskPin.accountAuto"), "")] + [
            (f"{a.get('name')} ({a.get('status')})", str(a.get("name"))) for a in compat
        ]
        asel = self.query_one("#pin-account-select", Select)
        with asel.prevent(Select.Changed):
            asel.set_options(aopts)
            asel.value = ""
        if reset_input:
            self.query_one("#pin-account-input", Input).value = ""

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "pin-profile-select":
            self._sync_compatible_accounts(reset_input=True)
        elif event.select.id == "pin-account-select":
            val = "" if event.value is Select.BLANK else str(event.value)
            self.query_one("#pin-account-input", Input).value = val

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
