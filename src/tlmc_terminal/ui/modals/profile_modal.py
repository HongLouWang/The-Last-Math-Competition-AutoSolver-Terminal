"""ProfileEditModal: create or edit a decoupled AgentProfile (CLI + Provider + Model + Effort + Accounts)."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Select, SelectionList, Static
from textual.widgets.selection_list import Selection

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.types import (
    CODING_AGENT_IDS,
    NATIVE_THINKING_EFFORTS,
    PROPRIETARY_AGENT_PROVIDERS,
    agy_model_has_tier_suffix,
)

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp


class ProfileEditModal(ModalScreen[None]):
    """Modal for POST /api/v1/profiles and PUT /api/v1/profiles/:name."""

    BINDINGS = [("escape", "dismiss", "Cancel")]

    def __init__(
        self,
        providers: list[dict[str, Any]],
        *,
        accounts: list[dict[str, Any]] | None = None,
        capabilities: dict[str, Any] | None = None,
        profile: dict[str, Any] | None = None,
        on_saved: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(id="profile-edit-modal")
        self._providers = list(providers)
        self._accounts = list(accounts or [])
        self._capabilities = dict(capabilities or {})
        self._profile = profile
        self._on_saved = on_saved
        self._is_edit = profile is not None
        self._orig_name = str(profile.get("name") or "") if profile else ""
        self._initial_allowed: set[str] = {str(x) for x in ((profile or {}).get("allowed_accounts") or [])}

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def _coding_agents(self) -> tuple[str, ...]:
        raw = self._capabilities.get("coding_agents")
        if isinstance(raw, list) and raw:
            return tuple(str(x) for x in raw)
        return CODING_AGENT_IDS

    def _proprietary_locks(self) -> dict[str, str]:
        raw = self._capabilities.get("builtin_proprietary_locks")
        if isinstance(raw, dict) and raw:
            return {str(k): str(v) for k, v in raw.items()}
        return PROPRIETARY_AGENT_PROVIDERS

    def _provider_options_for(self, agent: str) -> list[tuple[str, str]]:
        locks = self._proprietary_locks()
        locked = locks.get(agent)
        proprietary_ids = set(locks.values())
        filtered: list[dict[str, Any]] = []
        for pr in self._providers:
            pid = str(pr.get("id") or "")
            if locked:
                if pid == locked:
                    filtered.append(pr)
            elif pid not in proprietary_ids:
                filtered.append(pr)
        opts = [
            (f"{pr.get('display_name') or pr.get('id')} ({pr.get('id')})", str(pr.get("id")))
            for pr in filtered
        ]
        if not opts:
            fallback = locked or "zai_sub"
            opts = [(fallback, fallback)]
        return opts

    def _models_for_provider(self, provider_id: str) -> list[str]:
        prov = next((p for p in self._providers if str(p.get("id")) == provider_id), None)
        if not prov:
            return []
        return [str(m.get("model_id")) for m in (prov.get("models") or []) if m.get("model_id")]

    def _effort_options(self, agent: str) -> list[tuple[str, str]]:
        caps_eff = self._capabilities.get("native_thinking_efforts")
        if isinstance(caps_eff, dict) and isinstance(caps_eff.get(agent), list):
            effs = tuple(str(e) for e in caps_eff[agent])
        else:
            effs = NATIVE_THINKING_EFFORTS.get(agent, ())
        return [("default (none)", "")] + [(e, e) for e in effs]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        p = self._profile or {}
        title = tr.t("routing.editProfile") if self._is_edit else tr.t("routing.addProfile")
        agents = self._coding_agents()
        agent = str(p.get("coding_agent") or "zcode")
        if agent not in agents:
            agent = agents[0]
        prov_opts = self._provider_options_for(agent)
        default_pid = str(p.get("provider_id") or self._proprietary_locks().get(agent) or prov_opts[0][1])
        if not any(val == default_pid for _, val in prov_opts):
            prov_opts.insert(0, (default_pid, default_pid))
        eff_opts = self._effort_options(agent)
        cur_eff = str(p.get("thinking_effort") or "")
        if cur_eff and not any(val == cur_eff for _, val in eff_opts):
            eff_opts.append((cur_eff, cur_eff))

        with Vertical(classes="modal-card"):
            yield Static(title, classes="section-title")
            yield Label(tr.t("routing.profileName"))
            yield Input(value=str(p.get("name") or ""), placeholder="e.g. prover_deepseek", id="prof-name-input")
            yield Label(tr.t("routing.codingAgent"))
            yield Select([(a, a) for a in agents], value=agent, id="prof-agent-select")
            yield Label(tr.t("routing.providerId"))
            yield Select(prov_opts, value=default_pid, id="prof-provider-select")
            yield Label(tr.t("routing.modelId"))
            yield Select([("(select registered model)", "")], value="", id="prof-model-select")
            yield Input(value=str(p.get("model_id") or ""), placeholder="e.g. deepseek-reasoner", id="prof-model-input")
            yield Static("", id="prof-model-hint", classes="muted hidden")
            yield Label(tr.t("routing.thinkingEffort"))
            yield Select(eff_opts, value=cur_eff, id="prof-effort-select")
            yield Static("", id="prof-agy-lock-hint", classes="muted hidden")
            yield Label(tr.t("routing.allowedAccounts"))
            yield SelectionList[str](id="prof-accounts-select")
            allowed_str = ", ".join(str(x) for x in (p.get("allowed_accounts") or []))
            yield Input(value=allowed_str, placeholder="blank = all provider accounts", id="prof-accounts-input")
            yield Label(tr.t("routing.description"))
            yield Input(value=str(p.get("description") or ""), id="prof-desc-input")
            with Horizontal(classes="row gap-1"):
                yield Button(tr.t("common.cancel"), id="prof-cancel-btn")
                yield Button(tr.t("common.save"), id="prof-save-btn", variant="primary")

    def on_mount(self) -> None:
        self._apply_agent_constraints(reset_accounts=False)

    def _sync_provider_models_and_accounts(self, *, reset_accounts: bool) -> None:
        prov_val = self.query_one("#prof-provider-select", Select).value
        pid = "" if prov_val is Select.BLANK else str(prov_val)
        models = self._models_for_provider(pid)
        msel = self.query_one("#prof-model-select", Select)
        cur_model = self.query_one("#prof-model-input", Input).value.strip()
        mopts = [("(select registered model)", "")] + [(m, m) for m in models]
        with msel.prevent(Select.Changed):
            msel.set_options(mopts)
            msel.value = cur_model if cur_model in models else ""
        self._update_model_hint()

        # Sync SelectionList of provider accounts
        sel_list = self.query_one("#prof-accounts-select", SelectionList)
        compat = [a for a in self._accounts if str(a.get("provider_id") or "") == pid]
        prev_selected = set() if reset_accounts else (set(sel_list.selected) or set(self._initial_allowed))
        sel_list.clear_options()
        if compat:
            sel_list.remove_class("hidden")
            for a in compat:
                aname = str(a.get("name") or "")
                astatus = str(a.get("status") or "")
                sel_list.add_option(Selection(f"{aname} ({astatus})", aname, aname in prev_selected))
            if reset_accounts:
                self.query_one("#prof-accounts-input", Input).value = ""
        else:
            sel_list.add_class("hidden")
        self._initial_allowed.clear()

    def _update_model_hint(self) -> None:
        prov_val = self.query_one("#prof-provider-select", Select).value
        pid = "" if prov_val is Select.BLANK else str(prov_val)
        cur_model = self.query_one("#prof-model-input", Input).value.strip()
        models = self._models_for_provider(pid)
        hint = self.query_one("#prof-model-hint", Static)
        if cur_model and cur_model not in models:
            hint.update(self.tlmc_app.translator.t("routing.profileModelAutoRegister"))
            hint.remove_class("hidden")
        else:
            hint.add_class("hidden")

    def _apply_agent_constraints(self, *, reset_accounts: bool = True) -> None:
        agent_val = self.query_one("#prof-agent-select", Select).value
        agent = "zcode" if agent_val is Select.BLANK else str(agent_val)
        prov_sel = self.query_one("#prof-provider-select", Select)
        locked = self._proprietary_locks().get(agent)
        prov_opts = self._provider_options_for(agent)
        cur_pid = "" if prov_sel.value is Select.BLANK else str(prov_sel.value)
        provider_changed = False
        with prov_sel.prevent(Select.Changed):
            prov_sel.set_options(prov_opts)
            if locked:
                provider_changed = cur_pid != locked
                prov_sel.value = locked
                prov_sel.disabled = True
            else:
                prov_sel.disabled = False
                if any(v == cur_pid for _, v in prov_opts):
                    prov_sel.value = cur_pid
                else:
                    provider_changed = True
                    prov_sel.value = prov_opts[0][1]

        eff_sel = self.query_one("#prof-effort-select", Select)
        opts = self._effort_options(agent)
        cur_eff = "" if eff_sel.value is Select.BLANK else str(eff_sel.value)
        with eff_sel.prevent(Select.Changed):
            eff_sel.set_options(opts)
            eff_sel.value = cur_eff if any(v == cur_eff for _, v in opts) else ""

        model_val = self.query_one("#prof-model-input", Input).value
        agy_hint = self.query_one("#prof-agy-lock-hint", Static)
        if agent == "agy" and agy_model_has_tier_suffix(model_val):
            eff_sel.value = ""
            eff_sel.disabled = True
            agy_hint.update(self.tlmc_app.translator.t("routing.profileAgySuffixLocked"))
            agy_hint.remove_class("hidden")
        else:
            eff_sel.disabled = False
            agy_hint.add_class("hidden")

        self._sync_provider_models_and_accounts(reset_accounts=reset_accounts and provider_changed)

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "prof-agent-select":
            self._apply_agent_constraints(reset_accounts=True)
        elif event.select.id == "prof-provider-select":
            self._sync_provider_models_and_accounts(reset_accounts=True)
        elif event.select.id == "prof-model-select":
            val = "" if event.value is Select.BLANK else str(event.value)
            if val:
                self.query_one("#prof-model-input", Input).value = val

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "prof-model-input":
            self._update_model_hint()
            agent_val = self.query_one("#prof-agent-select", Select).value
            agent = "zcode" if agent_val is Select.BLANK else str(agent_val)
            eff_sel = self.query_one("#prof-effort-select", Select)
            agy_hint = self.query_one("#prof-agy-lock-hint", Static)
            if agent == "agy" and agy_model_has_tier_suffix(event.value):
                eff_sel.value = ""
                eff_sel.disabled = True
                agy_hint.update(self.tlmc_app.translator.t("routing.profileAgySuffixLocked"))
                agy_hint.remove_class("hidden")
            else:
                eff_sel.disabled = False
                agy_hint.add_class("hidden")

    def on_selection_list_selected_changed(self, event: SelectionList.SelectedChanged) -> None:
        if event.selection_list.id == "prof-accounts-select":
            chosen = [str(x) for x in event.selection_list.selected]
            self.query_one("#prof-accounts-input", Input).value = ", ".join(chosen)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "prof-cancel-btn":
            self.dismiss(None)
        elif event.button.id == "prof-save-btn":
            self._submit()

    @work(exclusive=True)
    async def _submit(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        name = self.query_one("#prof-name-input", Input).value.strip()
        agent_val = self.query_one("#prof-agent-select", Select).value
        prov_val = self.query_one("#prof-provider-select", Select).value
        model_id = self.query_one("#prof-model-input", Input).value.strip()
        eff_val = self.query_one("#prof-effort-select", Select).value
        raw_accts = self.query_one("#prof-accounts-input", Input).value.strip()
        desc = self.query_one("#prof-desc-input", Input).value.strip() or None

        if not name or agent_val is Select.BLANK or prov_val is Select.BLANK or not model_id:
            self.app.notify("Name, Coding Agent, Provider, and Model ID are required.", severity="error")
            return

        allowed = [x.strip() for x in raw_accts.split(",") if x.strip()] if raw_accts else []
        thinking_effort = None if eff_val in (Select.BLANK, "") else str(eff_val)

        try:
            if self._is_edit:
                payload: dict[str, Any] = {
                    "coding_agent": str(agent_val),
                    "provider_id": str(prov_val),
                    "model_id": model_id,
                    "thinking_effort": thinking_effort,
                    "description": desc,
                    "allowed_accounts": allowed,
                }
                if name != self._orig_name:
                    payload["new_name"] = name
                await client.api_json("PUT", f"profiles/{quote(self._orig_name, safe='')}", payload)
            else:
                payload = {
                    "name": name,
                    "coding_agent": str(agent_val),
                    "provider_id": str(prov_val),
                    "model_id": model_id,
                    "thinking_effort": thinking_effort,
                    "description": desc,
                    "allowed_accounts": allowed,
                }
                await client.api_json("POST", "profiles", payload)
            self.app.notify(self.tlmc_app.translator.t("toast.saved"))
            if self._on_saved is not None:
                self._on_saved()
            self.dismiss(None)
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
