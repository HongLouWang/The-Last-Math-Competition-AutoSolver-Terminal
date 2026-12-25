"""AccountLimitsModal: edit roles, priority, concurrency, quota floors, and token/request caps."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Label, Static

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.types import OPEN_ACCOUNT_PROVIDERS

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp

_ROLES = ("triage", "prover", "reviewer", "sync", "submit")


def _opt_int(raw: str) -> int | None:
    s = raw.strip()
    return int(s) if s else None


def _opt_float(raw: str) -> float | None:
    s = raw.strip()
    return float(s) if s else None


class AccountLimitsModal(ModalScreen[None]):
    """Modal editor for PUT /api/v1/accounts/:name/limits."""

    BINDINGS = [("escape", "dismiss", "Cancel")]

    def __init__(self, account: dict[str, Any], *, on_saved: Callable[[], None] | None = None) -> None:
        super().__init__(id="account-limits-modal")
        self._account = account
        self._on_saved = on_saved

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        a = self._account
        roles = set(a.get("roles") or [])
        is_open = str(a.get("provider") or "") in OPEN_ACCOUNT_PROVIDERS
        meta = a.get("metadata") if isinstance(a.get("metadata"), dict) else {}
        models_csv = ", ".join(str(m) for m in (meta.get("models") or [])) if isinstance(meta.get("models"), list) else ""
        with Vertical(classes="modal-card"):
            yield Static(f"Edit Limits: {a.get('name', '')}", classes="section-title")
            yield Static("Leave optional floor/cap fields blank to clear (null).", classes="muted")
            with Horizontal(classes="row gap-1"):
                for r in _ROLES:
                    yield Checkbox(r, value=r in roles, id=f"lim-role-{r}")
            yield Label("Priority (>=0)")
            yield Input(value=str(a.get("priority", 0)), id="lim-priority")
            yield Label("Max Concurrent (>=0)")
            yield Input(value=str(a.get("max_concurrent", 1)), id="lim-max-concurrent")
            yield Label("Weekly Floor (0.0–1.0)")
            yield Input(value="" if a.get("weekly_min") is None else str(a["weekly_min"]), id="lim-weekly-min")
            yield Label("5-Hour Floor (0.0–1.0)")
            yield Input(value="" if a.get("five_hour_min") is None else str(a["five_hour_min"]), id="lim-five-hour-min")
            yield Label("Daily Token Limit")
            yield Input(value="" if a.get("daily_token_limit") is None else str(a["daily_token_limit"]), id="lim-daily-tok")
            yield Label("Weekly Token Limit")
            yield Input(value="" if a.get("weekly_token_limit") is None else str(a["weekly_token_limit"]), id="lim-weekly-tok")
            yield Label("Daily Request Limit")
            yield Input(value="" if a.get("daily_request_limit") is None else str(a["daily_request_limit"]), id="lim-daily-req")
            if is_open:
                yield Label("Models Whitelist (comma-separated, blank = any)")
                yield Input(value=models_csv, placeholder="e.g. glm-5, deepseek-r1", id="lim-models")
            with Horizontal(classes="row gap-1"):
                yield Button("Cancel", id="lim-cancel-btn")
                yield Button("Save", id="lim-save-btn", variant="primary")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "lim-cancel-btn":
            self.dismiss(None)
        elif event.button.id == "lim-save-btn":
            self._save_limits()

    @work(exclusive=True)
    async def _save_limits(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            roles = [r for r in _ROLES if self.query_one(f"#lim-role-{r}", Checkbox).value]
            payload: dict[str, Any] = {
                "roles": roles,
                "priority": int(self.query_one("#lim-priority", Input).value.strip() or self._account.get("priority", 0)),
                "max_concurrent": int(
                    self.query_one("#lim-max-concurrent", Input).value.strip() or self._account.get("max_concurrent", 1)
                ),
                "weekly_min": _opt_float(self.query_one("#lim-weekly-min", Input).value),
                "five_hour_min": _opt_float(self.query_one("#lim-five-hour-min", Input).value),
                "daily_token_limit": _opt_int(self.query_one("#lim-daily-tok", Input).value),
                "weekly_token_limit": _opt_int(self.query_one("#lim-weekly-tok", Input).value),
                "daily_request_limit": _opt_int(self.query_one("#lim-daily-req", Input).value),
            }
            if str(self._account.get("provider") or "") in OPEN_ACCOUNT_PROVIDERS:
                raw_models = self.query_one("#lim-models", Input).value
                payload["models"] = [m.strip() for m in raw_models.split(",") if m.strip()]
        except ValueError as exc:
            self.app.notify(f"Invalid number: {exc}", severity="error")
            return
        name = str(self._account.get("name", ""))
        try:
            await client.api_json("PUT", f"accounts/{quote(name, safe='')}/limits", payload)
            self.app.notify(self.tlmc_app.translator.t("toast.saved"))
            if self._on_saved is not None:
                self._on_saved()
            self.dismiss(None)
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
