"""RebindAccountModal: 3-mode prover account rebinding (auto / listed / manual)."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, RadioButton, RadioSet, Static

from tlmc_terminal.api.client import ApiError

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp


class RebindAccountModal(ModalScreen[None]):
    """Modal dialog for POST /api/v1/tasks/:id/rebind-account."""

    BINDINGS = [("escape", "dismiss", "Cancel")]

    def __init__(self, task_id: str, *, on_rebound: Callable[[], None] | None = None) -> None:
        super().__init__(id="rebind-account-modal")
        self._task_id = task_id
        self._on_rebound = on_rebound
        self._accounts: list[dict[str, Any]] = []
        self._selected_mode = "auto"
        self._selected_account = ""

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        with Vertical(classes="modal-card"):
            yield Static(tr.t("taskDetail.rebindTitle", id=self._task_id[:8]), classes="section-title")
            yield Vertical(id="rebind-radio-host")
            yield Input(placeholder=tr.t("taskDetail.rebindManual"), id="rebind-manual-input")
            with Horizontal(classes="row gap-1"):
                yield Button(tr.t("common.cancel"), id="rebind-cancel-btn")
                yield Button(tr.t("common.save"), id="rebind-submit-btn", variant="primary")

    def on_mount(self) -> None:
        self._load_accounts()

    @work(exclusive=True)
    async def _load_accounts(self) -> None:
        client = self.tlmc_app.api_client
        if client is not None:
            try:
                resp = await client.api_json("GET", "accounts?role=prover")
                self._accounts = list(resp.get("accounts") or [])
            except ApiError:
                self._accounts = []
        host = self.query_one("#rebind-radio-host", Vertical)
        await host.remove_children()
        tr = self.tlmc_app.translator
        buttons: list[RadioButton] = [
            RadioButton(tr.t("taskDetail.rebindAuto"), value=True, id="rebind-opt-auto")
        ]
        for acct in self._accounts:
            name = str(acct.get("name", ""))
            buttons.append(
                RadioButton(f"{name} ({acct.get('provider', '-')} · {acct.get('status', '-')})", id=f"rebind-opt-acct-{name}")
            )
        buttons.append(RadioButton(tr.t("taskDetail.rebindManual"), id="rebind-opt-manual"))
        await host.mount(RadioSet(*buttons, id="rebind-radio-set"))

    def on_radio_set_changed(self, event: RadioSet.Changed) -> None:
        rid = event.pressed.id or ""
        if rid == "rebind-opt-auto":
            self._selected_mode = "auto"
        elif rid == "rebind-opt-manual":
            self._selected_mode = "manual"
        elif rid.startswith("rebind-opt-acct-"):
            self._selected_mode = "listed"
            self._selected_account = rid.removeprefix("rebind-opt-acct-")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "rebind-cancel-btn":
            self.dismiss(None)
        elif event.button.id == "rebind-submit-btn":
            self._submit()

    @work(exclusive=True)
    async def _submit(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        if self._selected_mode == "auto":
            payload: dict[str, Any] = {"auto": True}
        elif self._selected_mode == "listed":
            payload = {"account": self._selected_account}
        else:
            manual = self.query_one("#rebind-manual-input", Input).value.strip()
            if not manual:
                self.app.notify("Please enter an account name.", severity="error")
                return
            payload = {"account": manual}
        try:
            await client.api_json("POST", f"tasks/{self._task_id}/rebind-account", payload)
            self.app.notify(self.tlmc_app.translator.t("toast.actionOk"))
            if self._on_rebound is not None:
                self._on_rebound()
            self.dismiss(None)
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
