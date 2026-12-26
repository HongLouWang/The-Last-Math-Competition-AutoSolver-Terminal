"""AccountFormModal: unified subscription (headless OAuth / Coding Plan key) & metered API account modal."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Select, Static

from tlmc_terminal.api.client import ApiError

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp

_OAUTH_ONLY_PROVIDERS = frozenset({"agy", "claude_sub", "codex_sub"})
_CODING_PLAN_PROVIDERS = frozenset({"zai_sub", "minimax_sub"})


def _opt_int(raw: str) -> int | None:
    s = raw.strip()
    return int(s) if s else None


def _opt_float(raw: str) -> float | None:
    s = raw.strip()
    return float(s) if s else None


class AccountFormModal(ModalScreen[None]):
    """Create or edit an inference account with transient password inputs, connection test, and headless OAuth."""

    BINDINGS = [("escape", "dismiss", "Cancel")]

    def __init__(
        self,
        providers: list[dict[str, Any]],
        *,
        account: dict[str, Any] | None = None,
        on_saved: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(id="account-form-modal")
        self._providers = list(providers)
        self._account = account
        self._on_saved = on_saved
        self._is_edit = account is not None
        self._login_session_id: str | None = None

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def _provider_map(self) -> dict[str, dict[str, Any]]:
        return {str(p.get("id", "")): p for p in self._providers}

    def _auth_options_for(self, provider_id: str) -> list[tuple[str, str]]:
        if provider_id in _OAUTH_ONLY_PROVIDERS:
            return [("CLI OAuth (cli_oauth)", "cli_oauth")]
        if provider_id in _CODING_PLAN_PROVIDERS:
            return [
                ("Coding Plan Key (coding_plan_key)", "coding_plan_key"),
                ("CLI OAuth (cli_oauth)", "cli_oauth"),
            ]
        return [("API Key (api_key)", "api_key")]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        a = self._account or {}
        title = tr.t("routing.editAccount") if self._is_edit else tr.t("routing.addAccount")
        prov_opts = [
            (f"{p.get('display_name') or p.get('id')} ({p.get('id')})", str(p.get("id")))
            for p in self._providers
        ] or [("zai_sub", "zai_sub")]
        default_pid = str(a.get("provider_id") or prov_opts[0][1])
        if not any(val == default_pid for _, val in prov_opts):
            prov_opts.insert(0, (default_pid, default_pid))
        auth_opts = self._auth_options_for(default_pid)
        default_auth = str(a.get("auth_method") or auth_opts[0][1])
        if not any(val == default_auth for _, val in auth_opts):
            default_auth = auth_opts[0][1]

        with Vertical(classes="modal-card"):
            yield Static(title, classes="section-title")
            yield Label(tr.t("routing.accountName"))
            yield Input(
                value=str(a.get("name") or ""),
                placeholder="e.g. zai-prod-1",
                id="acct-name-input",
                disabled=self._is_edit,
            )
            yield Label(tr.t("routing.providerId"))
            yield Select(prov_opts, value=default_pid, id="acct-provider-select", disabled=self._is_edit)
            yield Label(tr.t("routing.authMethod"))
            yield Select(auth_opts, value=default_auth, id="acct-auth-method-select", disabled=self._is_edit)

            yield Label(tr.t("routing.apiKey") + " / " + tr.t("routing.codingPlanKey"))
            yield Input(
                value="",
                password=True,
                placeholder="Leave blank to keep existing" if self._is_edit else "Paste secret key (never saved locally)",
                id="acct-secret-input",
            )
            yield Label(tr.t("routing.monitorApiKey"))
            yield Input(value="", password=True, placeholder="Optional monitor key", id="acct-monitor-key-input")

            yield Label(tr.t("routing.region"))
            cur_region = str(a.get("region") or "")
            yield Select([("default", ""), ("cn", "cn"), ("global", "global")], value=cur_region, id="acct-region-select")

            with Horizontal(classes="row gap-1"):
                yield Label(tr.t("routing.priority"))
                yield Input(value=str(a.get("priority", 100)), id="acct-priority-input")
                yield Label(tr.t("routing.maxConcurrent"))
                yield Input(value=str(a.get("max_concurrent", 2)), id="acct-max-concurrent-input")
            with Horizontal(classes="row gap-1"):
                yield Label(tr.t("routing.roleWeeklyMin"))
                yield Input(value="" if a.get("weekly_min") is None else str(a["weekly_min"]), id="acct-weekly-min-input")
                yield Label(tr.t("routing.roleFiveHourMin"))
                yield Input(value="" if a.get("five_hour_min") is None else str(a["five_hour_min"]), id="acct-five-hour-min-input")
            with Horizontal(classes="row gap-1"):
                yield Label(tr.t("routing.dailyBudgetUsd"))
                yield Input(value="" if a.get("daily_budget_usd") is None else str(a["daily_budget_usd"]), id="acct-daily-budget-input")
                yield Label(tr.t("routing.weeklyBudgetUsd"))
                yield Input(value="" if a.get("weekly_budget_usd") is None else str(a["weekly_budget_usd"]), id="acct-weekly-budget-input")
            with Horizontal(classes="row gap-1"):
                yield Label(tr.t("routing.dailyTokenLimit"))
                yield Input(value="" if a.get("daily_token_limit") is None else str(a["daily_token_limit"]), id="acct-daily-tokens-input")
                yield Label(tr.t("routing.weeklyTokenLimit"))
                yield Input(value="" if a.get("weekly_token_limit") is None else str(a["weekly_token_limit"]), id="acct-weekly-tokens-input")
            yield Label(tr.t("routing.dailyRequestLimit"))
            yield Input(value="" if a.get("daily_request_limit") is None else str(a["daily_request_limit"]), id="acct-daily-requests-input")

            # Headless OAuth session status box
            with Vertical(id="acct-oauth-box", classes="card hidden"):
                yield Static("", id="acct-oauth-status")
                with Horizontal(classes="row gap-1"):
                    yield Input(placeholder="Paste OAuth callback/code if prompted", id="acct-oauth-input")
                    yield Button(tr.t("routing.oauthSendInput"), id="acct-oauth-send-btn")
                    yield Button(tr.t("routing.oauthCancel"), id="acct-oauth-cancel-btn", variant="error")

            yield Static("", id="acct-test-status", classes="muted")
            with Horizontal(classes="row gap-1"):
                yield Button(tr.t("common.cancel"), id="acct-cancel-btn")
                yield Button(tr.t("routing.testConnection"), id="acct-test-btn")
                yield Button(tr.t("routing.startOauth"), id="acct-start-oauth-btn", classes="hidden")
                yield Button(tr.t("common.save"), id="acct-save-btn", variant="primary")

    def on_mount(self) -> None:
        self._sync_auth_ui()

    def _current_provider_id(self) -> str:
        val = self.query_one("#acct-provider-select", Select).value
        return "" if val is Select.BLANK else str(val)

    def _current_auth_method(self) -> str:
        val = self.query_one("#acct-auth-method-select", Select).value
        return "api_key" if val is Select.BLANK else str(val)

    def _sync_auth_ui(self) -> None:
        auth = self._current_auth_method()
        is_oauth_create = (not self._is_edit) and auth == "cli_oauth"
        oauth_btn = self.query_one("#acct-start-oauth-btn", Button)
        if is_oauth_create:
            oauth_btn.remove_class("hidden")
        else:
            oauth_btn.add_class("hidden")

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "acct-provider-select" and not self._is_edit:
            pid = self._current_provider_id()
            opts = self._auth_options_for(pid)
            sel = self.query_one("#acct-auth-method-select", Select)
            sel.set_options(opts)
            sel.value = opts[0][1]
            self._sync_auth_ui()
        elif event.select.id == "acct-auth-method-select":
            self._sync_auth_ui()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "acct-cancel-btn":
            self.dismiss(None)
        elif bid == "acct-test-btn":
            self._test_connection()
        elif bid == "acct-start-oauth-btn":
            self._start_oauth()
        elif bid == "acct-oauth-send-btn":
            self._send_oauth_input()
        elif bid == "acct-oauth-cancel-btn":
            self._cancel_oauth()
        elif bid == "acct-save-btn":
            if (not self._is_edit) and self._current_auth_method() == "cli_oauth":
                self._start_oauth()
            else:
                self._submit()

    @work(exclusive=True)
    async def _test_connection(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        pid = self._current_provider_id()
        auth = self._current_auth_method()
        secret = self.query_one("#acct-secret-input", Input).value.strip()
        reg_val = self.query_one("#acct-region-select", Select).value
        region = None if reg_val in (Select.BLANK, "") else str(reg_val)

        payload: dict[str, Any] = {}
        if self._is_edit and self._account is not None:
            payload["name"] = str(self._account["name"])
        else:
            payload["provider_id"] = pid
        if secret:
            if auth == "coding_plan_key":
                payload["coding_plan_key"] = secret
            else:
                payload["api_key"] = secret
        if region is not None:
            payload["region"] = region

        status_lbl = self.query_one("#acct-test-status", Static)
        status_lbl.update("Testing connection...")
        try:
            res = await client.api_json("POST", "accounts/test-connection", payload)
            ok = bool(res.get("ok"))
            detail = str(res.get("detail") or res.get("error") or ("OK" if ok else "Failed"))
            status_lbl.update(f"{'✔' if ok else '✖'} {detail}")
        except ApiError as exc:
            status_lbl.update(f"✖ {exc.code}: {exc.detail}")

    @work(exclusive=True)
    async def _start_oauth(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        name = self.query_one("#acct-name-input", Input).value.strip()
        pid = self._current_provider_id()
        if not name or not pid:
            self.app.notify("Account name and provider are required.", severity="error")
            return
        reg_val = self.query_one("#acct-region-select", Select).value
        region = None if reg_val in (Select.BLANK, "") else str(reg_val)
        mkey = self.query_one("#acct-monitor-key-input", Input).value.strip() or None
        try:
            payload: dict[str, Any] = {
                "name": name,
                "provider_id": pid,
                "priority": int(self.query_one("#acct-priority-input", Input).value.strip() or "100"),
                "max_concurrent": int(self.query_one("#acct-max-concurrent-input", Input).value.strip() or "2"),
                "weekly_min": _opt_float(self.query_one("#acct-weekly-min-input", Input).value),
                "five_hour_min": _opt_float(self.query_one("#acct-five-hour-min-input", Input).value),
                "daily_token_limit": _opt_int(self.query_one("#acct-daily-tokens-input", Input).value),
                "weekly_token_limit": _opt_int(self.query_one("#acct-weekly-tokens-input", Input).value),
                "daily_request_limit": _opt_int(self.query_one("#acct-daily-requests-input", Input).value),
                "overwrite": True,
            }
            if mkey:
                payload["monitor_api_key"] = mkey
            if region:
                payload["region"] = region
        except ValueError as exc:
            self.app.notify(f"Invalid numeric field: {exc}", severity="error")
            return

        try:
            res = await client.api_json("POST", "accounts/login/start", payload)
            self._login_session_id = str(res.get("session_id") or "")
            self.query_one("#acct-oauth-box", Vertical).remove_class("hidden")
            self._render_oauth_status(res)
            if self._login_session_id:
                self.set_interval(2.0, self._poll_oauth_status)
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")

    def _render_oauth_status(self, res: dict[str, Any]) -> None:
        st = str(res.get("status") or "running")
        url = res.get("auth_url")
        err = res.get("error")
        lines = [f"OAuth Status: {st}"]
        if url:
            lines.append(f"Open URL: {url}")
        if err:
            lines.append(f"Error: {err}")
        self.query_one("#acct-oauth-status", Static).update("\n".join(lines))

    @work(exclusive=False)
    async def _poll_oauth_status(self) -> None:
        client = self.tlmc_app.api_client
        if client is None or not self._login_session_id or not self.is_mounted:
            return
        try:
            res = await client.api_json("GET", f"accounts/login/{quote(self._login_session_id, safe='')}")
        except ApiError:
            return
        self._render_oauth_status(res)
        st = str(res.get("status") or "")
        if st == "succeeded":
            self._login_session_id = None
            self.app.notify(self.tlmc_app.translator.t("toast.saved"))
            if self._on_saved is not None:
                self._on_saved()
            self.dismiss(None)
        elif st in ("failed", "cancelled"):
            self._login_session_id = None

    @work(exclusive=True)
    async def _send_oauth_input(self) -> None:
        client = self.tlmc_app.api_client
        if client is None or not self._login_session_id:
            return
        text = self.query_one("#acct-oauth-input", Input).value.strip()
        if not text:
            return
        try:
            res = await client.api_json(
                "POST", f"accounts/login/{quote(self._login_session_id, safe='')}/input", {"text": text}
            )
            self.query_one("#acct-oauth-input", Input).value = ""
            self._render_oauth_status(res)
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")

    @work(exclusive=True)
    async def _cancel_oauth(self) -> None:
        client = self.tlmc_app.api_client
        if client is None or not self._login_session_id:
            return
        sid = self._login_session_id
        self._login_session_id = None
        try:
            await client.api_json("POST", f"accounts/login/{quote(sid, safe='')}/cancel", {})
            self.query_one("#acct-oauth-status", Static).update("OAuth Status: cancelled")
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")

    @work(exclusive=True)
    async def _submit(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        name = self.query_one("#acct-name-input", Input).value.strip()
        pid = self._current_provider_id()
        auth = self._current_auth_method()
        secret = self.query_one("#acct-secret-input", Input).value.strip()
        mkey = self.query_one("#acct-monitor-key-input", Input).value.strip()
        reg_val = self.query_one("#acct-region-select", Select).value
        region = None if reg_val in (Select.BLANK, "") else str(reg_val)

        if not name or not pid:
            self.app.notify("Account name and provider are required.", severity="error")
            return
        try:
            priority = int(self.query_one("#acct-priority-input", Input).value.strip() or "100")
            max_concurrent = int(self.query_one("#acct-max-concurrent-input", Input).value.strip() or "2")
            weekly_min = _opt_float(self.query_one("#acct-weekly-min-input", Input).value)
            five_hour_min = _opt_float(self.query_one("#acct-five-hour-min-input", Input).value)
            daily_budget_usd = _opt_float(self.query_one("#acct-daily-budget-input", Input).value)
            weekly_budget_usd = _opt_float(self.query_one("#acct-weekly-budget-input", Input).value)
            daily_token_limit = _opt_int(self.query_one("#acct-daily-tokens-input", Input).value)
            weekly_token_limit = _opt_int(self.query_one("#acct-weekly-tokens-input", Input).value)
            daily_request_limit = _opt_int(self.query_one("#acct-daily-requests-input", Input).value)
        except ValueError as exc:
            self.app.notify(f"Invalid numeric field: {exc}", severity="error")
            return

        try:
            if self._is_edit:
                payload: dict[str, Any] = {
                    "priority": priority,
                    "max_concurrent": max_concurrent,
                    "weekly_min": weekly_min,
                    "five_hour_min": five_hour_min,
                    "daily_budget_usd": daily_budget_usd,
                    "weekly_budget_usd": weekly_budget_usd,
                    "daily_token_limit": daily_token_limit,
                    "weekly_token_limit": weekly_token_limit,
                    "daily_request_limit": daily_request_limit,
                    "region": region,
                }
                if secret:
                    if auth == "coding_plan_key":
                        payload["coding_plan_key"] = secret
                    else:
                        payload["api_key"] = secret
                if mkey:
                    payload["monitor_api_key"] = mkey
                await client.api_json("PUT", f"accounts/{quote(name, safe='')}", payload)
            else:
                if not secret:
                    self.app.notify("API Key or Coding Plan Key is required.", severity="error")
                    return
                payload = {
                    "name": name,
                    "provider_id": pid,
                    "auth_method": auth,
                    "priority": priority,
                    "max_concurrent": max_concurrent,
                    "weekly_min": weekly_min,
                    "five_hour_min": five_hour_min,
                    "daily_budget_usd": daily_budget_usd,
                    "weekly_budget_usd": weekly_budget_usd,
                    "daily_token_limit": daily_token_limit,
                    "weekly_token_limit": weekly_token_limit,
                    "daily_request_limit": daily_request_limit,
                    "overwrite": False,
                }
                if auth == "coding_plan_key":
                    payload["coding_plan_key"] = secret
                else:
                    payload["api_key"] = secret
                if mkey:
                    payload["monitor_api_key"] = mkey
                if region:
                    payload["region"] = region
                await client.api_json("POST", "accounts", payload)
            self.app.notify(self.tlmc_app.translator.t("toast.saved"))
            if self._on_saved is not None:
                self._on_saved()
            self.dismiss(None)
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
