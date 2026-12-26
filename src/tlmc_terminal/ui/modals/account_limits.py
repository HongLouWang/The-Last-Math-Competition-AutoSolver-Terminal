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


def _is_api_key_account(acct: dict[str, Any]) -> bool:
    if acct.get("is_api_key"):
        return True
    meta = acct.get("metadata") if isinstance(acct.get("metadata"), dict) else {}
    if meta.get("auth_mode") == "api_key":
        return True
    return str(acct.get("provider") or "") in ("openai_compat", "anthropic_compat", "gemini_api")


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
        is_api_key = _is_api_key_account(a)
        is_open = str(a.get("provider") or "") in OPEN_ACCOUNT_PROVIDERS
        meta = a.get("metadata") if isinstance(a.get("metadata"), dict) else {}
        models_csv = ", ".join(str(m) for m in (meta.get("models") or [])) if isinstance(meta.get("models"), list) else ""
        pricing = a.get("pricing") if isinstance(a.get("pricing"), dict) else (meta.get("pricing") if isinstance(meta.get("pricing"), dict) else {})
        d_budget = a.get("daily_budget_usd") if a.get("daily_budget_usd") is not None else meta.get("daily_budget_usd")
        w_budget = a.get("weekly_budget_usd") if a.get("weekly_budget_usd") is not None else meta.get("weekly_budget_usd")
        with Vertical(classes="modal-card"):
            yield Static(f"Edit Limits: {a.get('name', '')}", classes="section-title")
            yield Static("Leave optional fields blank to clear (null / unlimited).", classes="muted")
            with Horizontal(classes="row gap-1"):
                for r in _ROLES:
                    yield Checkbox(r, value=r in roles, id=f"lim-role-{r}")
            yield Label("Priority (>=0)")
            yield Input(value=str(a.get("priority", 0)), id="lim-priority")
            yield Label("Max Concurrent (>=0)")
            yield Input(value=str(a.get("max_concurrent", 1)), id="lim-max-concurrent")
            if is_api_key:
                yield Label("Input Price (USD / 1M tokens)")
                yield Input(value="" if pricing.get("input_per_1m_usd") is None else str(pricing["input_per_1m_usd"]), id="lim-price-in")
                yield Label("Output Price (USD / 1M tokens)")
                yield Input(value="" if pricing.get("output_per_1m_usd") is None else str(pricing["output_per_1m_usd"]), id="lim-price-out")
                yield Label("Cache Hit Price (USD / 1M tokens)")
                yield Input(value="" if pricing.get("cache_hit_per_1m_usd") is None else str(pricing["cache_hit_per_1m_usd"]), id="lim-price-hit")
                yield Label("Cache Miss Price (USD / 1M tokens)")
                yield Input(value="" if pricing.get("cache_miss_per_1m_usd") is None else str(pricing["cache_miss_per_1m_usd"]), id="lim-price-miss")
                yield Label("Daily Budget Limit (USD)")
                yield Input(value="" if not d_budget else str(d_budget), id="lim-daily-usd")
                yield Label("Weekly Budget Limit (USD)")
                yield Input(value="" if not w_budget else str(w_budget), id="lim-weekly-usd")
            else:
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
                "daily_request_limit": _opt_int(self.query_one("#lim-daily-req", Input).value),
            }
            if _is_api_key_account(self._account):
                pricing: dict[str, float] = {}
                p_in = _opt_float(self.query_one("#lim-price-in", Input).value)
                p_out = _opt_float(self.query_one("#lim-price-out", Input).value)
                p_hit = _opt_float(self.query_one("#lim-price-hit", Input).value)
                p_miss = _opt_float(self.query_one("#lim-price-miss", Input).value)
                if p_in is not None:
                    pricing["input_per_1m_usd"] = p_in
                if p_out is not None:
                    pricing["output_per_1m_usd"] = p_out
                if p_hit is not None:
                    pricing["cache_hit_per_1m_usd"] = p_hit
                if p_miss is not None:
                    pricing["cache_miss_per_1m_usd"] = p_miss
                payload["pricing"] = pricing
                payload["daily_budget_usd"] = _opt_float(self.query_one("#lim-daily-usd", Input).value)
                payload["weekly_budget_usd"] = _opt_float(self.query_one("#lim-weekly-usd", Input).value)
            else:
                payload["weekly_min"] = _opt_float(self.query_one("#lim-weekly-min", Input).value)
                payload["five_hour_min"] = _opt_float(self.query_one("#lim-five-hour-min", Input).value)
                payload["daily_token_limit"] = _opt_int(self.query_one("#lim-daily-tok", Input).value)
                payload["weekly_token_limit"] = _opt_int(self.query_one("#lim-weekly-tok", Input).value)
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
