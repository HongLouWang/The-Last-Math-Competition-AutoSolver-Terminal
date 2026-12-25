"""Structured modal editor for decoupled agent_profiles (CodingAgent + AccountProvider + Model + Thinking Effort)."""

from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Select, Static, Switch

from tlmc_terminal.types import (
    CODING_AGENT_IDS,
    NATIVE_THINKING_EFFORTS,
    OPEN_ACCOUNT_PROVIDERS,
    PROPRIETARY_AGENT_PROVIDERS,
    agy_model_has_tier_suffix,
)


def _provider_options_for_agent(coding_agent: str) -> tuple[list[tuple[str, str]], str | None]:
    locked = PROPRIETARY_AGENT_PROVIDERS.get(coding_agent)
    if locked:
        return [(f"{locked} (official subscription)", locked)], locked
    opts: list[tuple[str, str]] = [("(auto / any compatible)", "")] + [(p, p) for p in OPEN_ACCOUNT_PROVIDERS]
    return opts, None


def _effort_options_for_agent(coding_agent: str) -> list[tuple[str, str]]:
    efforts = NATIVE_THINKING_EFFORTS.get(coding_agent, ())
    return [("(default / unset)", "")] + [(e, e) for e in efforts]


class AgentProfilesModal(ModalScreen[None]):
    """Create, edit, and delete decoupled agent_profiles with proprietary lock & thinking effort guards."""

    BINDINGS = [("escape", "dismiss", "Cancel")]

    def __init__(
        self,
        initial: dict[str, dict[str, Any]],
        *,
        on_apply: Callable[[dict[str, dict[str, Any]]], None],
    ) -> None:
        super().__init__(id="agent-profiles-modal")
        self._profiles: dict[str, dict[str, Any]] = {
            str(k): copy.deepcopy(v) for k, v in (initial or {}).items() if isinstance(v, dict)
        }
        self._on_apply = on_apply
        self._syncing = False
        self._ordered_names: list[str] = []

    def compose(self) -> ComposeResult:
        p_opts, _ = _provider_options_for_agent("zcode")
        e_opts = _effort_options_for_agent("zcode")
        with Vertical(classes="modal-card"):
            yield Static("Agent Profiles (Decoupled CLI + Provider + Model + Thinking Effort)", classes="section-title")
            yield Vertical(id="ap-list-host")
            with Vertical(classes="card", id="ap-form-card"):
                yield Label("Profile Name")
                yield Input(placeholder="e.g. prover_codex_high", id="ap-name")
                with Horizontal(classes="row gap-1"):
                    yield Select([(c, c) for c in CODING_AGENT_IDS], value="zcode", id="ap-coding-agent")
                    yield Select(p_opts, value="", id="ap-account-provider")
                yield Static("", id="ap-lock-hint", classes="muted")
                yield Label("Model")
                yield Input(placeholder="e.g. glm-5, gpt-5.4, claude-opus-4-6, gemini-3.1-pro-high", id="ap-model")
                with Horizontal(classes="row gap-1"):
                    yield Static("Disable Thinking Effort")
                    yield Switch(value=False, id="ap-disable-effort")
                    yield Select(e_opts, value="", id="ap-thinking-effort")
                yield Static("", id="ap-effort-hint", classes="muted")
                yield Button("+ Save Profile", id="ap-save-item-btn", variant="primary")
            with Horizontal(classes="row gap-1"):
                yield Button("Cancel", id="ap-cancel-btn")
                yield Button("Apply", id="ap-apply-btn", variant="primary")

    def on_mount(self) -> None:
        self.call_after_refresh(self._refresh_list)
        self._sync_controls()

    async def _refresh_list(self) -> None:
        host = self.query_one("#ap-list-host", Vertical)
        await host.remove_children()
        self._ordered_names = sorted(self._profiles.keys())
        if not self._ordered_names:
            await host.mount(Static("No agent profiles configured.", classes="muted"))
            return
        for idx, name in enumerate(self._ordered_names):
            spec = self._profiles[name]
            cli = spec.get("coding_agent") or "-"
            prov = spec.get("account_provider") or "auto"
            model = spec.get("model") or "-"
            if spec.get("disable_thinking_effort"):
                eff = "disabled"
            else:
                eff = str(spec.get("thinking_effort") or "default")
            desc = f"{name}: {cli} · {prov} · {model} · effort={eff}"
            await host.mount(
                Horizontal(
                    Static(desc),
                    Button("Edit", id=f"ap-edit-{idx}"),
                    Button("✕", id=f"ap-del-{idx}", variant="error"),
                    classes="row gap-1",
                )
            )

    def _current_cli(self) -> str:
        val = self.query_one("#ap-coding-agent", Select).value
        return str(val) if val not in (Select.BLANK, None, "") else "zcode"

    def _sync_controls(
        self,
        *,
        desired_provider: str | None = None,
        desired_effort: str | None = None,
        desired_disable: bool | None = None,
    ) -> None:
        self._syncing = True
        try:
            cli = self._current_cli()
            model = self.query_one("#ap-model", Input).value.strip()

            # 1. Proprietary account provider lock
            prov_sel = self.query_one("#ap-account-provider", Select)
            lock_hint = self.query_one("#ap-lock-hint", Static)
            p_opts, locked_provider = _provider_options_for_agent(cli)
            prev_prov = "" if prov_sel.value in (Select.BLANK, None) else str(prov_sel.value)
            prov_sel.set_options(p_opts)
            if locked_provider:
                prov_sel.value = locked_provider
                prov_sel.disabled = True
                lock_hint.update(f"Proprietary CLI: locked to official subscription '{locked_provider}'.")
            else:
                valid_p = {v for _, v in p_opts}
                target_p = desired_provider if desired_provider is not None else prev_prov
                prov_sel.value = target_p if target_p in valid_p else ""
                prov_sel.disabled = False
                lock_hint.update("Open CLI: compatible with shared API providers (blank = auto).")

            # 2. Thinking effort disable switch & agy tier suffix auto-lock
            disable_sw = self.query_one("#ap-disable-effort", Switch)
            effort_sel = self.query_one("#ap-thinking-effort", Select)
            effort_hint = self.query_one("#ap-effort-hint", Static)

            suffix_locked = cli == "agy" and agy_model_has_tier_suffix(model)
            if suffix_locked:
                disable_sw.value = True
                disable_sw.disabled = True
                effort_hint.update("Model encodes an agy tier suffix; thinking effort is locked disabled.")
            else:
                disable_sw.disabled = False
                if desired_disable is not None:
                    disable_sw.value = bool(desired_disable)
                effort_hint.update("")

            e_opts = _effort_options_for_agent(cli)
            prev_eff = "" if effort_sel.value in (Select.BLANK, None) else str(effort_sel.value)
            effort_sel.set_options(e_opts)
            if disable_sw.value:
                effort_sel.value = ""
                effort_sel.disabled = True
            else:
                valid_e = {v for _, v in e_opts}
                target_e = desired_effort if desired_effort is not None else prev_eff
                effort_sel.value = target_e if target_e in valid_e else ""
                effort_sel.disabled = False
        finally:
            self._syncing = False

    def on_select_changed(self, event: Select.Changed) -> None:
        if self._syncing:
            return
        if event.select.id == "ap-coding-agent":
            self._sync_controls()

    def on_input_changed(self, event: Input.Changed) -> None:
        if self._syncing:
            return
        if event.input.id == "ap-model":
            self._sync_controls()

    def on_switch_changed(self, event: Switch.Changed) -> None:
        if self._syncing:
            return
        if event.switch.id == "ap-disable-effort":
            self._sync_controls()

    def _load_profile_into_form(self, name: str) -> None:
        spec = self._profiles.get(name)
        if not spec:
            return
        self._syncing = True
        try:
            self.query_one("#ap-name", Input).value = name
            cli = str(spec.get("coding_agent") or "zcode")
            if cli not in CODING_AGENT_IDS:
                cli = "zcode"
            self.query_one("#ap-coding-agent", Select).value = cli
            self.query_one("#ap-model", Input).value = str(spec.get("model") or "")
        finally:
            self._syncing = False
        self._sync_controls(
            desired_provider=str(spec.get("account_provider") or ""),
            desired_effort=str(spec.get("thinking_effort") or ""),
            desired_disable=bool(spec.get("disable_thinking_effort", False)),
        )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "ap-cancel-btn":
            self.dismiss(None)
        elif bid == "ap-apply-btn":
            self._on_apply(copy.deepcopy(self._profiles))
            self.dismiss(None)
        elif bid == "ap-save-item-btn":
            name = self.query_one("#ap-name", Input).value.strip()
            model = self.query_one("#ap-model", Input).value.strip()
            if not name:
                self.app.notify("Profile name is required.", severity="error")
                return
            if not model:
                self.app.notify("Model name is required.", severity="error")
                return
            cli = self._current_cli()
            locked_provider = PROPRIETARY_AGENT_PROVIDERS.get(cli)
            prov_val = self.query_one("#ap-account-provider", Select).value
            account_provider: str | None = (
                locked_provider
                if locked_provider
                else (None if prov_val in (Select.BLANK, None, "") else str(prov_val))
            )
            suffix_locked = cli == "agy" and agy_model_has_tier_suffix(model)
            disable_effort = True if suffix_locked else bool(self.query_one("#ap-disable-effort", Switch).value)
            eff_val = self.query_one("#ap-thinking-effort", Select).value
            thinking_effort: str | None = (
                None if (disable_effort or eff_val in (Select.BLANK, None, "")) else str(eff_val)
            )
            entry: dict[str, Any] = {
                "coding_agent": cli,
                "account_provider": account_provider,
                "model": model,
                "thinking_effort": thinking_effort,
                "disable_thinking_effort": disable_effort,
            }
            self._profiles[name] = entry
            self.call_after_refresh(self._refresh_list)
        elif bid.startswith("ap-edit-"):
            idx = int(bid.removeprefix("ap-edit-"))
            if 0 <= idx < len(self._ordered_names):
                self._load_profile_into_form(self._ordered_names[idx])
        elif bid.startswith("ap-del-"):
            idx = int(bid.removeprefix("ap-del-"))
            if 0 <= idx < len(self._ordered_names):
                self._profiles.pop(self._ordered_names[idx], None)
                self.call_after_refresh(self._refresh_list)
