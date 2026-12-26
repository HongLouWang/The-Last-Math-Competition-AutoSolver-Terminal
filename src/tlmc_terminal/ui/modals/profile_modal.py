"""ProfileEditModal: create or edit a decoupled AgentProfile (CLI + Provider + Model + Effort + Accounts)."""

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
        profile: dict[str, Any] | None = None,
        on_saved: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(id="profile-edit-modal")
        self._providers = list(providers)
        self._profile = profile
        self._on_saved = on_saved
        self._is_edit = profile is not None
        self._orig_name = str(profile.get("name") or "") if profile else ""

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def _effort_options(self, agent: str) -> list[tuple[str, str]]:
        return [("default (none)", "")] + [(e, e) for e in NATIVE_THINKING_EFFORTS.get(agent, ())]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        p = self._profile or {}
        title = tr.t("routing.editProfile") if self._is_edit else tr.t("routing.addProfile")
        agent = str(p.get("coding_agent") or "zcode")
        if agent not in CODING_AGENT_IDS:
            agent = "zcode"
        prov_opts = [
            (f"{pr.get('display_name') or pr.get('id')} ({pr.get('id')})", str(pr.get("id")))
            for pr in self._providers
        ] or [("zai_sub", "zai_sub")]
        default_pid = str(p.get("provider_id") or PROPRIETARY_AGENT_PROVIDERS.get(agent) or prov_opts[0][1])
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
            yield Select([(a, a) for a in CODING_AGENT_IDS], value=agent, id="prof-agent-select")
            yield Label(tr.t("routing.providerId"))
            yield Select(prov_opts, value=default_pid, id="prof-provider-select")
            yield Label(tr.t("routing.modelId"))
            yield Input(value=str(p.get("model_id") or ""), placeholder="e.g. deepseek-reasoner", id="prof-model-input")
            yield Label(tr.t("routing.thinkingEffort"))
            yield Select(eff_opts, value=cur_eff, id="prof-effort-select")
            yield Label(tr.t("routing.allowedAccounts"))
            allowed_str = ", ".join(str(x) for x in (p.get("allowed_accounts") or []))
            yield Input(value=allowed_str, placeholder="blank = all provider accounts", id="prof-accounts-input")
            yield Label(tr.t("routing.description"))
            yield Input(value=str(p.get("description") or ""), id="prof-desc-input")
            with Horizontal(classes="row gap-1"):
                yield Button(tr.t("common.cancel"), id="prof-cancel-btn")
                yield Button(tr.t("common.save"), id="prof-save-btn", variant="primary")

    def on_mount(self) -> None:
        self._apply_agent_constraints()

    def _apply_agent_constraints(self) -> None:
        agent_val = self.query_one("#prof-agent-select", Select).value
        agent = "zcode" if agent_val is Select.BLANK else str(agent_val)
        prov_sel = self.query_one("#prof-provider-select", Select)
        locked = PROPRIETARY_AGENT_PROVIDERS.get(agent)
        if locked:
            prov_sel.value = locked
            prov_sel.disabled = True
        else:
            prov_sel.disabled = False

        eff_sel = self.query_one("#prof-effort-select", Select)
        opts = self._effort_options(agent)
        cur_eff = "" if eff_sel.value is Select.BLANK else str(eff_sel.value)
        eff_sel.set_options(opts)
        eff_sel.value = cur_eff if any(v == cur_eff for _, v in opts) else ""

        model_val = self.query_one("#prof-model-input", Input).value
        if agent == "agy" and agy_model_has_tier_suffix(model_val):
            eff_sel.value = ""
            eff_sel.disabled = True
        else:
            eff_sel.disabled = False

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "prof-agent-select":
            self._apply_agent_constraints()

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "prof-model-input":
            self._apply_agent_constraints()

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
