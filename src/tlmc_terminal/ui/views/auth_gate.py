"""AuthGateScreen: IP:Port (80/443 & HTTP/HTTPS) discovery, TOFU TLS prompt, and Access Key login."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Button, Checkbox, Input, Label, Select, Static

from tlmc_terminal.api.client import ApiError, TlmcApiClient
from tlmc_terminal.api.discovery import discover_endpoint, probe_candidates
from tlmc_terminal.api.tls import TlsPolicy
from tlmc_terminal.config.settings import ServerProfile
from tlmc_terminal.ui.modals.tls_trust import TlsTrustDecision, TlsTrustModal

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp

_NEW_SERVER_SENTINEL = "__new__"


class AuthGateScreen(Screen[None]):
    """Access-key authentication gate supporting multi-server profiles and 80/443 auto-probing."""

    def __init__(
        self,
        *,
        initial_server: str = "",
        initial_error: str = "",
        initial_key: str = "",
        initial_remember: bool = False,
    ) -> None:
        super().__init__(id="auth-gate-screen")
        self._initial_server = initial_server
        self._initial_error = initial_error
        self._initial_key = initial_key
        self._initial_remember = initial_remember
        self._busy = False
        self._key_visible = False

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def _profile_options(self) -> list[tuple[str, str]]:
        tr = self.tlmc_app.translator
        opts: list[tuple[str, str]] = [(tr.t("auth.newServer"), _NEW_SERVER_SENTINEL)]
        for prof in self.tlmc_app.config_store.list_profiles():
            opts.append((f"{prof.label} ({prof.base_url})", prof.id))
        return opts

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        with Horizontal(id="auth-topbar", classes="gap-1"):
            yield Button(
                "EN / 中文",
                id="auth-lang-toggle",
                variant="default",
            )
            yield Button(
                tr.t(f"theme.{self.tlmc_app.settings.theme}"),
                id="auth-theme-toggle",
                variant="default",
            )
        with Vertical(id="auth-center"):
            with Vertical(id="auth-card"):
                yield Static(f"[bold #0ea5e9]Σ[/][bold #10b981]▪[/]  {tr.t('app.title')}", id="auth-title")
                yield Static(tr.t("app.subtitle"), classes="muted")
                yield Label(tr.t("auth.savedServer"))
                yield Select(self._profile_options(), value=_NEW_SERVER_SENTINEL, id="server-profile-select")
                yield Label(tr.t("auth.serverLabel"))
                yield Input(
                    value=self._initial_server,
                    placeholder=tr.t("auth.serverPlaceholder"),
                    id="server-address-input",
                )
                yield Label(tr.t("auth.keyLabel"))
                with Horizontal(classes="row gap-1"):
                    yield Input(
                        value=self._initial_key,
                        password=True,
                        placeholder=tr.t("auth.keyPlaceholder"),
                        id="access-key-input",
                    )
                    yield Button(tr.t("auth.showKey"), id="toggle-key-visibility-btn")
                yield Checkbox(
                    tr.t("auth.rememberKey"),
                    value=self._initial_remember,
                    id="remember-key-checkbox",
                )
                yield Static(
                    self._initial_error,
                    id="auth-error-banner",
                    classes="" if self._initial_error else "hidden",
                )
                with Horizontal(classes="row gap-1"):
                    yield Button(tr.t("auth.unlock"), id="unlock-btn", variant="primary")
                    yield Button(tr.t("auth.forgetProfile"), id="forget-profile-btn", variant="default")
                with Vertical(id="auth-footer"):
                    yield Static("", id="auth-health-label", classes="muted")
                    yield Static(
                        tr.t("auth.vaultLabel", backend=self.tlmc_app.credential_store.backend_label),
                        id="auth-vault-label",
                        classes="muted",
                    )

    def on_mount(self) -> None:
        if self._initial_server:
            prof = self.tlmc_app.config_store.get_profile(self._initial_server)
            if prof is not None:
                self.query_one("#server-profile-select", Select).value = prof.id
                self.query_one("#server-address-input", Input).value = prof.raw_input or prof.base_url
                self.query_one("#remember-key-checkbox", Checkbox).value = prof.remember_key
        self.query_one("#access-key-input", Input).focus()

    def _set_error(self, message: str) -> None:
        banner = self.query_one("#auth-error-banner", Static)
        banner.update(message)
        if message:
            banner.remove_class("hidden")
        else:
            banner.add_class("hidden")

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id != "server-profile-select":
            return
        val = str(event.value) if event.value is not Select.BLANK else _NEW_SERVER_SENTINEL
        if val == _NEW_SERVER_SENTINEL:
            return
        prof = self.tlmc_app.config_store.get_profile(val)
        if prof is not None:
            self.query_one("#server-address-input", Input).value = prof.raw_input or prof.base_url
            self.query_one("#remember-key-checkbox", Checkbox).value = prof.remember_key
            self._set_error("")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id in ("server-address-input", "access-key-input"):
            self._begin_connect()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id
        if bid == "toggle-key-visibility-btn":
            self._key_visible = not self._key_visible
            inp = self.query_one("#access-key-input", Input)
            inp.password = not self._key_visible
            tr = self.tlmc_app.translator
            event.button.label = tr.t("auth.hideKey") if self._key_visible else tr.t("auth.showKey")
        elif bid == "auth-lang-toggle":
            cur_srv = self.query_one("#server-address-input", Input).value
            cur_key = self.query_one("#access-key-input", Input).value
            cur_rem = self.query_one("#remember-key-checkbox", Checkbox).value
            cur_err = str(self.query_one("#auth-error-banner", Static).render())
            self.tlmc_app.toggle_locale()
            self.tlmc_app.show_auth_gate(
                initial_server=cur_srv,
                initial_error=cur_err,
                initial_key=cur_key,
                initial_remember=cur_rem,
            )
        elif bid == "auth-theme-toggle":
            self.tlmc_app.cycle_theme()
            event.button.label = self.tlmc_app.translator.t(f"theme.{self.tlmc_app.settings.theme}")
        elif bid == "forget-profile-btn":
            sel = self.query_one("#server-profile-select", Select)
            if sel.value not in (Select.BLANK, _NEW_SERVER_SENTINEL):
                prof = self.tlmc_app.config_store.get_profile(str(sel.value))
                if prof is not None:
                    self.tlmc_app.credential_store.purge_server(prof.base_url)
                    self.tlmc_app.config_store.remove_profile(prof.id)
                    sel.set_options(self._profile_options())
                    sel.value = _NEW_SERVER_SENTINEL
                    self.tlmc_app.notify("Profile forgotten.")
        elif bid == "unlock-btn":
            self._begin_connect()

    def _begin_connect(self) -> None:
        if self._busy:
            return
        tr = self.tlmc_app.translator
        raw_server = self.query_one("#server-address-input", Input).value.strip()
        key = self.query_one("#access-key-input", Input).value.strip()
        remember = self.query_one("#remember-key-checkbox", Checkbox).value
        if not raw_server:
            self._set_error(tr.t("auth.errEmptyServer"))
            return
        if not key:
            self._set_error(tr.t("auth.errEmptyKey"))
            return
        self._set_error("")
        self._connect_worker(raw_server, key, remember)

    @work(exclusive=True)
    async def _connect_worker(self, raw_server: str, key: str, remember: bool) -> None:
        tr = self.tlmc_app.translator
        self._busy = True
        unlock_btn = self.query_one("#unlock-btn", Button)
        health_lbl = self.query_one("#auth-health-label", Static)
        unlock_btn.disabled = True
        unlock_btn.label = tr.t("auth.unlocking")
        health_lbl.update(tr.t("auth.healthChecking"))

        try:
            existing = self.tlmc_app.config_store.get_profile(raw_server)
            if existing is not None:
                tls_policy = TlsPolicy(
                    mode=existing.tls_mode,
                    pin_sha256=existing.tls_pin_sha256,
                    ca_bundle_path=existing.ca_bundle_path or self.tlmc_app.ca_bundle_override,
                )
            elif self.tlmc_app.ca_bundle_override:
                tls_policy = TlsPolicy(mode="custom_ca", ca_bundle_path=self.tlmc_app.ca_bundle_override)
            else:
                tls_policy = TlsPolicy()

            outcome = await discover_endpoint(raw_server, tls_policy=tls_policy)

            while outcome.tls_challenge is not None:
                challenge = outcome.tls_challenge
                decision: TlsTrustDecision = await self.app.push_screen_wait(TlsTrustModal(challenge))
                if decision.action == "cancel":
                    self._set_error("TLS certificate not trusted; connection cancelled.")
                    return
                if decision.action == "pin" and decision.pin_sha256:
                    tls_policy = TlsPolicy(mode="pinned_sha256", pin_sha256=decision.pin_sha256)
                    outcome = await probe_candidates([challenge.candidate_url], tls_policy=tls_policy)
                elif decision.action == "custom_ca" and decision.ca_bundle_path:
                    tls_policy = TlsPolicy(mode="custom_ca", ca_bundle_path=decision.ca_bundle_path)
                    outcome = await probe_candidates([challenge.candidate_url], tls_policy=tls_policy)
                elif decision.action == "try_http":
                    outcome = await probe_candidates(challenge.remaining_candidates, tls_policy=TlsPolicy())
                else:
                    return

            if not outcome.resolved_base_url:
                details = "; ".join(f"{u}: {e}" for u, e in outcome.attempt_errors[:4])
                health_lbl.update(tr.t("auth.healthUnreachable"))
                self._set_error(f"{tr.t('auth.healthUnreachable')}: {details}")
                return

            base_url = outcome.resolved_base_url
            hl = outcome.health or {}
            pg_ok = (hl.get("postgres") or {}).get("ok", True) if isinstance(hl, dict) else True
            rd_ok = (hl.get("redis") or {}).get("ok", True) if isinstance(hl, dict) else True
            if isinstance(hl, dict) and (hl.get("status") != "ok" or not pg_ok or not rd_ok):
                health_lbl.update(tr.t("auth.healthDegraded", url=base_url))
            else:
                health_lbl.update(tr.t("auth.healthOk", url=base_url))

            client = TlmcApiClient(
                base_url=base_url,
                credential_store=self.tlmc_app.credential_store,
                tls_policy=tls_policy,
                on_unauthorized=self.tlmc_app.handle_unauthorized,
                env_access_key=self.tlmc_app.env_access_key,
                env_token=self.tlmc_app.env_token,
            )
            try:
                await client.login(key, remember_key=remember)
            except ApiError as exc:
                await client.aclose()
                if exc.status == 401:
                    self._set_error(tr.t("auth.errInvalidKey"))
                elif exc.status == 429:
                    self._set_error(tr.t("auth.errRateLimited", seconds=exc.retry_after or 60))
                elif exc.status == 503:
                    self._set_error(tr.t("auth.errNotConfigured"))
                else:
                    self._set_error(f"{exc.code}: {exc.detail}".strip(": "))
                return

            profile = ServerProfile.create(
                raw_input=raw_server,
                base_url=base_url,
                remember_key=remember,
                tls_mode=tls_policy.mode,
                tls_pin_sha256=tls_policy.pin_sha256,
                ca_bundle_path=tls_policy.ca_bundle_path,
                last_connected_at=datetime.now(UTC).isoformat(),
            )
            saved = self.tlmc_app.config_store.upsert_profile(profile)
            self.tlmc_app.settings.active_profile_id = saved.id
            self.tlmc_app.config_store.save_settings(self.tlmc_app.settings)
            await self.tlmc_app.enter_authenticated_shell(client, saved)
        finally:
            self._busy = False
            if self.is_mounted:
                unlock_btn.disabled = False
                unlock_btn.label = tr.t("auth.unlock")
