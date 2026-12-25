"""ConfigView: Basic/Advanced 60+ field grouped editor, Protected audit guard, Schema, and Revision Diffs."""

from __future__ import annotations

import copy
import json
from typing import TYPE_CHECKING, Any

from rich.text import Text
from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Checkbox, Collapsible, DataTable, Input, Label, Select, Static, Switch

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.ui.modals.agent_profiles import AgentProfilesModal
from tlmc_terminal.ui.modals.fallback_chain import FallbackChainModal
from tlmc_terminal.ui.modals.string_list import StringListModal
from tlmc_terminal.ui.views.config_fields import DOMAIN_GROUPS, EDITABLE_FIELDS, PROTECTED_FIELDS, FieldDef

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp


def _get_nested(data: dict[str, Any], path: str) -> Any:
    cur: Any = data
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _dom_id(prefix: str, path: str) -> str:
    return f"{prefix}-{path.replace('.', '__')}"


def _parse_number(raw: str, original: Any) -> int | float:
    s = raw.strip()
    if isinstance(original, int) and not isinstance(original, bool):
        return int(s)
    if "." in s:
        return float(s)
    return int(s)


class ConfigView(Vertical):
    """Complete Configuration Center with Basic/Advanced mode, minimal patch diffing, and Protected guard."""

    def __init__(self) -> None:
        super().__init__(id="config-view")
        self._advanced = False
        self._protected_unlocked = False
        self._orig_cfg: dict[str, Any] = {}
        self._draft: dict[str, Any] = {}
        self._agent_profiles_draft: dict[str, dict[str, Any]] = {}
        self._protected_draft: dict[str, Any] = {}
        self._hydrating = False

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        with Horizontal(classes="row gap-1"):
            yield Static(tr.t("config.title"), classes="section-title")
            yield Button(tr.t("config.basicMode"), id="cfg-mode-basic", classes="pill-btn active-pill")
            yield Button(tr.t("config.advancedMode"), id="cfg-mode-advanced", classes="pill-btn")
            yield Button(tr.t("config.editAgentProfiles"), id="cfg-edit-profiles-btn")
            yield Button(tr.t("config.saveChanges"), id="cfg-save-editable-btn", variant="primary")
            yield Button(tr.t("config.discard"), id="cfg-discard-btn")

        yield Static("", id="cfg-unsaved-summary", classes="card-warn hidden")
        yield Vertical(id="cfg-editable-groups-host")

        with Vertical(classes="card-warn", id="cfg-protected-card"):
            with Horizontal(classes="row gap-1"):
                yield Static(tr.t("config.protectedTitle"), classes="section-title")
                yield Button(tr.t("config.editProtected"), id="cfg-unlock-protected-btn", variant="warning")
            yield Vertical(id="cfg-protected-fields-host")
            with Vertical(id="cfg-protected-audit-box", classes="hidden"):
                yield Label(tr.t("config.protectedReason"))
                yield Input(placeholder="Explain why this protected setting is changing", id="cfg-protected-reason-input")
                yield Checkbox(tr.t("config.protectedConfirm"), value=False, id="cfg-protected-confirm-checkbox")
                yield Button(tr.t("config.saveProtected"), id="cfg-save-protected-btn", variant="error")

        with Collapsible(title=tr.t("config.schemaTitle"), collapsed=True):
            yield Static("", id="cfg-schema-body")

        with Vertical(classes="card"):
            yield Static(tr.t("config.revisionsTitle"), classes="section-title")
            yield DataTable(id="cfg-revisions-table")

    def on_mount(self) -> None:
        self.query_one("#cfg-revisions-table", DataTable).add_columns("ID", "Time", "Actor", "Changes")
        self.refresh_data()

    def refresh_data(self) -> None:
        self._load_all()

    @work(exclusive=True)
    async def _load_all(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            cfg = await client.api_json("GET", "config")
            schema = await client.api_json("GET", "config/schema")
            revs = await client.api_json("GET", "config/revisions")
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
            return

        self._orig_cfg = cfg if isinstance(cfg, dict) else {}
        self._draft = {f.path: _get_nested(self._orig_cfg, f.path) for f in EDITABLE_FIELDS}
        orig_profiles = self._orig_cfg.get("agent_profiles")
        self._agent_profiles_draft = copy.deepcopy(orig_profiles) if isinstance(orig_profiles, dict) else {}
        self._protected_draft = {f.path: _get_nested(self._orig_cfg, f.path) for f in PROTECTED_FIELDS}
        await self._rebuild_forms()

        editable_pref = ", ".join(schema.get("editable") or []) if isinstance(schema, dict) else "-"
        protected_pref = ", ".join(schema.get("protected") or []) if isinstance(schema, dict) else "-"
        self.query_one("#cfg-schema-body", Static).update(
            f"Editable Prefixes:\n  {editable_pref}\n\nProtected Prefixes:\n  {protected_pref}"
        )

        rtbl = self.query_one("#cfg-revisions-table", DataTable)
        rtbl.clear()
        rev_items = revs.get("items") or [] if isinstance(revs, dict) else (revs if isinstance(revs, list) else [])
        for rev in rev_items:
            diff_text = Text()
            diff_map = rev.get("diff") or {}
            for k, pair in diff_map.items():
                old_v, new_v = (pair[0], pair[1]) if isinstance(pair, list) and len(pair) >= 2 else ("?", pair)
                diff_text.append(f"{k}: ", style="bold")
                diff_text.append(f"{old_v}", style="strike #f87171")
                diff_text.append(" → ", style="dim")
                diff_text.append(f"{new_v}   ", style="bold #34d399")
            rtbl.add_row(
                f"#{rev.get('id')}",
                str(rev.get("ts") or "-")[:19].replace("T", " "),
                str(rev.get("actor") or "-"),
                diff_text,
            )

    def _build_field_row(self, f: FieldDef, val: Any, *, disabled: bool = False) -> Horizontal:
        label = Static(f"{f.label} ({f.path})")
        if f.field_type == "boolean":
            ctrl = Switch(value=bool(val), id=_dom_id("cfg-switch", f.path), disabled=disabled)
        elif f.field_type in ("enum", "nullable_enum"):
            opts: list[tuple[str, str]] = ([("null (inherit)", "")] if f.nullable else []) + [(o, o) for o in f.options]
            cur = "" if val is None else str(val)
            ctrl = Select(opts, value=cur, id=_dom_id("cfg-select", f.path), disabled=disabled)
        elif f.field_type == "fallbacks":
            cnt = len(val) if isinstance(val, list) else 0
            ctrl = Button(f"{cnt} fallback(s) [Edit...]", id=_dom_id("cfg-fb", f.path), disabled=disabled)
        elif f.field_type == "string_list":
            cnt = len(val) if isinstance(val, list) else 0
            ctrl = Button(f"{cnt} item(s) [Edit...]", id=_dom_id("cfg-sl", f.path), disabled=disabled)
        else:
            ctrl = Input(
                value="" if val is None else str(val),
                placeholder="null" if f.nullable else "",
                id=_dom_id("cfg-input", f.path),
                disabled=disabled,
            )
        return Horizontal(label, ctrl, classes="row gap-1", id=_dom_id("cfg-row", f.path))

    async def _rebuild_forms(self) -> None:
        self._hydrating = True
        try:
            ehost = self.query_one("#cfg-editable-groups-host", Vertical)
            await ehost.remove_children()
            for group in DOMAIN_GROUPS:
                fields = [f for f in group.fields if self._advanced or not f.advanced]
                if not fields:
                    continue
                rows = [Static(group.title, classes="section-title")]
                for f in fields:
                    rows.append(self._build_field_row(f, self._draft.get(f.path)))
                await ehost.mount(Vertical(*rows, classes="card"))

            phost = self.query_one("#cfg-protected-fields-host", Vertical)
            await phost.remove_children()
            pfields = [f for f in PROTECTED_FIELDS if self._advanced or not f.advanced]
            prows = [
                self._build_field_row(f, self._protected_draft.get(f.path), disabled=not self._protected_unlocked)
                for f in pfields
            ]
            if prows:
                await phost.mount(Vertical(*prows))

            audit_box = self.query_one("#cfg-protected-audit-box", Vertical)
            if self._protected_unlocked:
                audit_box.remove_class("hidden")
            else:
                audit_box.add_class("hidden")
            self._update_dirty_summary()
        finally:
            self._hydrating = False

    def _compute_patch(self, fields: tuple[FieldDef, ...], draft: dict[str, Any]) -> dict[str, Any]:
        patch: dict[str, Any] = {}
        for f in fields:
            orig = _get_nested(self._orig_cfg, f.path)
            cur = draft.get(f.path)
            if cur != orig:
                patch[f.path] = cur
        return patch

    def _compute_editable_patch(self) -> dict[str, Any]:
        patch = self._compute_patch(EDITABLE_FIELDS, self._draft)
        orig_profiles = self._orig_cfg.get("agent_profiles")
        orig_map = orig_profiles if isinstance(orig_profiles, dict) else {}
        if self._agent_profiles_draft != orig_map:
            patch["agent_profiles"] = copy.deepcopy(self._agent_profiles_draft)
        return patch

    def _update_dirty_summary(self) -> None:
        patch = self._compute_editable_patch()
        bar = self.query_one("#cfg-unsaved-summary", Static)
        if patch:
            keys = ", ".join(sorted(patch.keys()))
            bar.update(f"Unsaved editable changes ({len(patch)}): {keys}")
            bar.remove_class("hidden")
        else:
            bar.add_class("hidden")

    def _field_by_path(self, path: str) -> FieldDef | None:
        for f in EDITABLE_FIELDS + PROTECTED_FIELDS:
            if f.path == path:
                return f
        return None

    def _set_draft_value(self, f: FieldDef, val: Any) -> None:
        if f.protected:
            self._protected_draft[f.path] = val
        else:
            self._draft[f.path] = val
        self._update_dirty_summary()

    def on_input_changed(self, event: Input.Changed) -> None:
        if self._hydrating:
            return
        iid = event.input.id or ""
        if not iid.startswith("cfg-input-"):
            return
        path = iid.removeprefix("cfg-input-").replace("__", ".")
        f = self._field_by_path(path)
        if f is None:
            return
        raw = event.value
        orig = _get_nested(self._orig_cfg, path)
        if f.field_type in ("number", "nullable_number"):
            if raw.strip() == "":
                if f.nullable:
                    self._set_draft_value(f, None)
                return
            try:
                self._set_draft_value(f, _parse_number(raw, orig))
            except ValueError:
                return
        else:
            self._set_draft_value(f, None if (f.nullable and raw.strip() == "") else raw)

    def on_switch_changed(self, event: Switch.Changed) -> None:
        if self._hydrating:
            return
        sid = event.switch.id or ""
        if not sid.startswith("cfg-switch-"):
            return
        path = sid.removeprefix("cfg-switch-").replace("__", ".")
        f = self._field_by_path(path)
        if f is not None:
            self._set_draft_value(f, bool(event.value))

    def on_select_changed(self, event: Select.Changed) -> None:
        if self._hydrating:
            return
        sid = event.select.id or ""
        if not sid.startswith("cfg-select-"):
            return
        path = sid.removeprefix("cfg-select-").replace("__", ".")
        f = self._field_by_path(path)
        if f is not None:
            val = None if event.value in (Select.BLANK, "") and f.nullable else str(event.value)
            self._set_draft_value(f, val)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "cfg-mode-basic":
            self._advanced = False
            self.query_one("#cfg-mode-basic", Button).add_class("active-pill")
            self.query_one("#cfg-mode-advanced", Button).remove_class("active-pill")
            self._rebuild_forms_worker()
        elif bid == "cfg-mode-advanced":
            self._advanced = True
            self.query_one("#cfg-mode-advanced", Button).add_class("active-pill")
            self.query_one("#cfg-mode-basic", Button).remove_class("active-pill")
            self._rebuild_forms_worker()
        elif bid == "cfg-edit-profiles-btn":
            self.app.push_screen(
                AgentProfilesModal(
                    self._agent_profiles_draft,
                    on_apply=self._apply_agent_profiles,
                )
            )
        elif bid == "cfg-discard-btn":
            self._draft = {f.path: _get_nested(self._orig_cfg, f.path) for f in EDITABLE_FIELDS}
            orig_profiles = self._orig_cfg.get("agent_profiles")
            self._agent_profiles_draft = copy.deepcopy(orig_profiles) if isinstance(orig_profiles, dict) else {}
            self._rebuild_forms_worker()
        elif bid == "cfg-save-editable-btn":
            self._save_editable()
        elif bid == "cfg-unlock-protected-btn":
            self._protected_unlocked = not self._protected_unlocked
            self._rebuild_forms_worker()
        elif bid == "cfg-save-protected-btn":
            self._save_protected()
        elif bid.startswith("cfg-fb-"):
            path = bid.removeprefix("cfg-fb-").replace("__", ".")
            f = self._field_by_path(path)
            if f is not None:
                cur = self._draft.get(path) if not f.protected else self._protected_draft.get(path)
                self.app.push_screen(
                    FallbackChainModal(
                        path,
                        list(cur) if isinstance(cur, list) else [],
                        on_apply=lambda items, fld=f: self._apply_modal_list(fld, items),
                    )
                )
        elif bid.startswith("cfg-sl-"):
            path = bid.removeprefix("cfg-sl-").replace("__", ".")
            f = self._field_by_path(path)
            if f is not None:
                cur = self._draft.get(path) if not f.protected else self._protected_draft.get(path)
                self.app.push_screen(
                    StringListModal(
                        path,
                        list(cur) if isinstance(cur, list) else [],
                        on_apply=lambda items, fld=f: self._apply_modal_list(fld, items),
                    )
                )

    def _apply_agent_profiles(self, profiles: dict[str, dict[str, Any]]) -> None:
        self._agent_profiles_draft = copy.deepcopy(profiles)
        self._update_dirty_summary()

    def _apply_modal_list(self, f: FieldDef, items: list[Any]) -> None:
        self._set_draft_value(f, items)
        self._rebuild_forms_worker()

    @work(exclusive=True, group="cfg_rebuild")
    async def _rebuild_forms_worker(self) -> None:
        await self._rebuild_forms()

    @work(exclusive=True)
    async def _save_editable(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        patch = self._compute_editable_patch()
        if not patch:
            self.app.notify("No editable changes to save.")
            return
        try:
            await client.api_json("PUT", "config", {"patch": patch})
            self.app.notify(self.tlmc_app.translator.t("toast.saved"))
            self.refresh_data()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")

    @work(exclusive=True)
    async def _save_protected(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        patch = self._compute_patch(PROTECTED_FIELDS, self._protected_draft)
        reason = self.query_one("#cfg-protected-reason-input", Input).value.strip()
        confirmed = self.query_one("#cfg-protected-confirm-checkbox", Checkbox).value
        if not patch:
            self.app.notify("No protected changes to save.")
            return
        if not reason or not confirmed:
            self.app.notify("Audit reason and confirmation checkbox are required.", severity="error")
            return
        try:
            await client.api_json("PUT", "config", {"patch": patch, "confirm": True, "reason": reason})
            self.app.notify(self.tlmc_app.translator.t("toast.saved"))
            self._protected_unlocked = False
            self.query_one("#cfg-protected-reason-input", Input).value = ""
            self.query_one("#cfg-protected-confirm-checkbox", Checkbox).value = False
            self.refresh_data()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
