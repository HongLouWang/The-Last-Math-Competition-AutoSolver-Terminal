"""Root Textual Application orchestrating startup reconnect, themes, i18n, and client lifecycle."""

from __future__ import annotations

from pathlib import Path

from textual import work
from textual.app import App

from tlmc_terminal.api.client import ApiError, TlmcApiClient
from tlmc_terminal.api.discovery import discover_endpoint
from tlmc_terminal.api.tls import TlsPolicy
from tlmc_terminal.auth.keyring_store import CredentialStore
from tlmc_terminal.config.settings import LocalConfigStore, ServerProfile, UserSettings
from tlmc_terminal.i18n.translator import Translator, detect_default_locale
from tlmc_terminal.state.telemetry import TelemetryStore
from tlmc_terminal.types import LocaleCode, ThemeMode
from tlmc_terminal.ui.shell import AppShellScreen, TlmcCommandProvider
from tlmc_terminal.ui.theme import APP_TCSS, TLMC_DARK_THEME, TLMC_LIGHT_THEME
from tlmc_terminal.ui.views.auth_gate import AuthGateScreen
from tlmc_terminal.utils.clipboard import copy_to_clipboard
from tlmc_terminal.utils.external import open_external_url, open_local_file


class TlmcTerminalApp(App[None]):
    """Cross-platform Rich + Textual TUI client for TLMC AutoSolver."""

    CSS = APP_TCSS
    COMMANDS = {TlmcCommandProvider}

    def __init__(
        self,
        *,
        config_store: LocalConfigStore | None = None,
        credential_store: CredentialStore | None = None,
        server_override: str | None = None,
        profile_override: str | None = None,
        lang_override: LocaleCode | None = None,
        theme_override: ThemeMode | None = None,
        ca_bundle_override: str | None = None,
        env_access_key: str | None = None,
        env_token: str | None = None,
    ) -> None:
        super().__init__()
        self.config_store = config_store or LocalConfigStore()
        self.credential_store = credential_store or CredentialStore.create_default()
        self.settings: UserSettings = self.config_store.load_settings()
        self.server_override = server_override
        self.profile_override = profile_override
        self.ca_bundle_override = ca_bundle_override
        self.env_access_key = env_access_key
        self.env_token = env_token

        initial_locale: LocaleCode = lang_override or self.settings.locale or detect_default_locale()
        self.translator = Translator(initial_locale)
        if theme_override is not None:
            self.settings.theme = theme_override

        self.api_client: TlmcApiClient | None = None
        self.telemetry: TelemetryStore | None = None
        self.active_profile: ServerProfile | None = None
        self._handling_unauth = False

    def on_mount(self) -> None:
        self.register_theme(TLMC_DARK_THEME)
        self.register_theme(TLMC_LIGHT_THEME)
        self._apply_theme_mode(self.settings.theme)
        self.push_screen(AuthGateScreen(initial_server=self._resolve_initial_server_hint()))
        self._attempt_startup_reconnect()

    def _resolve_initial_server_hint(self) -> str:
        if self.server_override:
            return self.server_override
        if self.profile_override:
            prof = self.config_store.get_profile(self.profile_override)
            if prof is not None:
                return prof.raw_input or prof.base_url
        if self.settings.active_profile_id:
            prof = self.config_store.get_profile(self.settings.active_profile_id)
            if prof is not None:
                return prof.raw_input or prof.base_url
        return ""

    def _apply_theme_mode(self, mode: ThemeMode) -> None:
        if mode == "light":
            self.theme = "tlmc-light"
        else:
            self.theme = "tlmc-dark"

    def cycle_theme(self) -> None:
        order: list[ThemeMode] = ["dark", "light", "system"]
        idx = order.index(self.settings.theme) if self.settings.theme in order else 0
        self.settings.theme = order[(idx + 1) % len(order)]
        self.config_store.save_settings(self.settings)
        self._apply_theme_mode(self.settings.theme)

    def toggle_locale(self) -> None:
        next_loc: LocaleCode = "zh" if self.translator.locale == "en" else "en"
        self.translator = Translator(next_loc)
        self.settings.locale = next_loc
        self.config_store.save_settings(self.settings)

    def toggle_locale_and_refresh(self) -> None:
        self.toggle_locale()
        if isinstance(self.screen, AppShellScreen):
            history = self.screen.export_history()
            self.switch_screen(AppShellScreen(initial_history=history))

    def copy_text(self, value: str) -> None:
        copy_to_clipboard(value)
        self.notify(self.translator.t("common.copied"))

    def open_url(self, url: str) -> None:
        if not open_external_url(url):
            copy_to_clipboard(url)
            self.notify(self.translator.t("toast.browserFallback"))

    def open_pdf_file(self, path: Path) -> None:
        if not open_local_file(path):
            copy_to_clipboard(str(path))
            self.notify(self.translator.t("toast.pdfSaved", path=str(path)))

    def show_auth_gate(
        self,
        *,
        initial_server: str = "",
        initial_error: str = "",
        initial_key: str = "",
        initial_remember: bool = False,
    ) -> None:
        self.switch_screen(
            AuthGateScreen(
                initial_server=initial_server or self._resolve_initial_server_hint(),
                initial_error=initial_error,
                initial_key=initial_key,
                initial_remember=initial_remember,
            )
        )

    @work(exclusive=True)
    async def _attempt_startup_reconnect(self) -> None:
        profile: ServerProfile | None = None
        if self.profile_override:
            profile = self.config_store.get_profile(self.profile_override)
        elif self.server_override:
            profile = self.config_store.get_profile(self.server_override)
            if profile is None:
                outcome = await discover_endpoint(self.server_override)
                if outcome.resolved_base_url:
                    profile = ServerProfile.create(
                        raw_input=self.server_override,
                        base_url=outcome.resolved_base_url,
                    )
        elif self.settings.active_profile_id:
            profile = self.config_store.get_profile(self.settings.active_profile_id)

        if profile is None:
            return

        sess = self.credential_store.load_session(profile.base_url)
        remembered_key = self.credential_store.load_access_key(profile.base_url) or self.env_access_key
        if sess is None and not self.env_token and not remembered_key:
            return

        tls_policy = TlsPolicy(
            mode=profile.tls_mode,
            pin_sha256=profile.tls_pin_sha256,
            ca_bundle_path=profile.ca_bundle_path or self.ca_bundle_override,
        )
        client = TlmcApiClient(
            base_url=profile.base_url,
            credential_store=self.credential_store,
            tls_policy=tls_policy,
            on_unauthorized=self.handle_unauthorized,
            env_access_key=self.env_access_key,
            env_token=self.env_token,
        )
        try:
            ok = await client.check_session()
            if not ok and remembered_key:
                await client.login(remembered_key, remember_key=profile.remember_key)
                ok = True
            if ok:
                await self.enter_authenticated_shell(client, profile)
                return
        except ApiError:
            pass
        await client.aclose()

    async def enter_authenticated_shell(self, client: TlmcApiClient, profile: ServerProfile) -> None:
        if self.api_client is not None and self.api_client is not client:
            await self.api_client.aclose()
        self.api_client = client
        self.active_profile = profile
        self.telemetry = TelemetryStore(client, auto_poll=self.settings.auto_poll)
        self._handling_unauth = False
        self.switch_screen(AppShellScreen())

    def handle_unauthorized(self) -> None:
        if self._handling_unauth:
            return
        self._handling_unauth = True
        self.call_later(
            self.show_auth_gate,
            initial_server=self.active_profile.raw_input if self.active_profile else "",
            initial_error=self.translator.t("auth.errSessionExpired"),
        )

    async def logout_and_return_to_gate(self) -> None:
        server_hint = self.active_profile.raw_input if self.active_profile else ""
        if self.api_client is not None:
            await self.api_client.logout(forget_key=True)
            await self.api_client.aclose()
            self.api_client = None
        self.telemetry = None
        self.show_auth_gate(initial_server=server_hint)

    async def on_unmount(self) -> None:
        if self.api_client is not None:
            await self.api_client.aclose()
            self.api_client = None
