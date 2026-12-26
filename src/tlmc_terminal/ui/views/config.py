"""ConfigView: slimmed static config.json editor, Protected audit guard, Schema, Diff preview, and Revision Diffs."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from rich.text import Text
from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Checkbox, Collapsible, DataTable, Input, Label, Select, Static, Switch

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.ui.modals.string_list import StringListModal
from tlmc_terminal.ui.views.config_fields import DOMAIN_GROUPS, EDITABLE_FIELDS, PROTECTED_FIELDS, FieldDef

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp
    from tlmc_terminal.ui.shell import AppShellScreen


def _get_nested(data: dict[str, Any], path: str) -> Any:
    cur: Any = data
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _dom_id(prefix: str, path: str) -> str:
    return f"{prefix}-{path.replace('.', '__')}"


def _parse_number(raw: str) -> int | float:
    s = raw.strip()
    if "." in s or "e" in s.lower():
        return float(s)
    return int(s)


def _fmt_json_compact(val: Any, max_len: int = 80) -> str:
    txt = json.dumps(val, ensure_ascii=False)
    if len(txt) > max_len:
        if isinstance(val, list):
            return f"[{len(val)}] {txt[: max_len - 8]}…"
        return txt[: max_len - 1] + "…"
    return txt


class ConfigView(Vertical):
    """Slimmed Configuration Center for static config.json fields (AI routing lives in RoutingView)."""

    def __init__(self) -> None:
        super().__init__(id="config-view")
        self._advanced = False
        self._protected_unlocked = False
        self._orig_cfg: dict[str, Any] = {}
        self._draft: dict[str, Any] = {}
        self._protected_draft: dict[str, Any] = {}
        self._invalid_fields: dict[str, str] = {}
        self._schema_data: dict[str, Any] = {}
        self._schema_raw_mode = False
        self._hydrating = False

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    @property
    def shell(self) -> AppShellScreen:
        return self.screen  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        with Horizontal(classes="row gap-1"):
            yield Static(tr.t("config.title"), classes="section-title")
            yield Button(tr.t("config.basicMode"), id="cfg-mode-basic", classes="pill-btn active-pill")
            yield Button(tr.t("config.advancedMode"), id="cfg-mode-advanced", classes="pill-btn")
            yield Button(tr.t("config.saveChanges"), id="cfg-save-editable-btn", variant="primary")
            yield Button(tr.t("config.discard"), id="cfg-discard-btn")
            yield Button(tr.t("telemetry.refresh"), id="cfg-refresh-btn")

        with Horizontal(classes="card row gap-1", id="cfg-routing-banner"):
            yield Static(tr.t("config.routingMovedHint"), classes="muted")
            yield Button(f"{tr.t('config.openRouting')} →", id="cfg-open-routing-btn")

        yield Static("", id="cfg-load-error", classes="card-err hidden", markup=False)

        with Vertical(id="cfg-unsaved-box", classes="card-warn hidden"):
            yield Static("", id="cfg-unsaved-summary", markup=False)
            with Collapsible(title=tr.t("config.previewDiff"), collapsed=True, id="cfg-diff-collapsible"):
                yield Static("", id="cfg-diff-preview-body", markup=False)

        yield Vertical(id="cfg-editable-groups-host")

        with Vertical(classes="card-warn", id="cfg-protected-card"):
            with Horizontal(classes="row gap-1"):
                yield Static(tr.t("config.protectedTitle"), classes="section-title")
                yield Static(f"[{tr.t('config.locked')}]", id="cfg-protected-badge", classes="muted")
                yield Button(tr.t("config.editProtected"), id="cfg-unlock-protected-btn", variant="warning")
            yield Static(tr.t("config.protectedDesc"), classes="muted")
            with Vertical(id="cfg-protected-audit-box", classes="hidden"):
                yield Label(tr.t("config.protectedReason"))
                yield Input(placeholder=tr.t("config.protectedReasonPlaceholder"), id="cfg-protected-reason-input")
                yield Checkbox(tr.t("config.protectedConfirm"), value=False, id="cfg-protected-confirm-checkbox")
                yield Button(tr.t("config.saveProtected"), id="cfg-save-protected-btn", variant="error")
            yield Vertical(id="cfg-protected-fields-host")

        with Collapsible(title=tr.t("config.schemaTitle"), collapsed=True, id="cfg-schema-collapsible"):
            with Horizontal(classes="row gap-1"):
                yield Button(tr.t("common.structured"), id="cfg-schema-mode-structured", classes="pill-btn active-pill")
                yield Button(tr.t("common.rawJson"), id="cfg-schema-mode-raw", classes="pill-btn")
            yield Static("", id="cfg-schema-body", markup=False)

        with Vertical(classes="card"):
            yield Static(tr.t("config.revisionsTitle"), id="cfg-revisions-heading", classes="section-title")
            yield DataTable(id="cfg-revisions-table")
            yield Static(tr.t("config.revisionsEmpty"), id="cfg-revisions-empty", classes="muted hidden")

    def on_mount(self) -> None:
        tr = self.tlmc_app.translator
        self.query_one("#cfg-revisions-table", DataTable).add_columns(
            tr.t("col.id"), tr.t("col.time"), tr.t("col.actor"), tr.t("col.changes")
        )
        self.refresh_data()

    def refresh_data(self) -> None:
        self._load_all()

    @work(exclusive=True)
    async def _load_all(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        err_box = self.query_one("#cfg-load-error", Static)
        try:
            cfg = await client.api_json("GET", "config")
            schema = await client.api_json("GET", "config/schema")
            revs = await client.api_json("GET", "config/revisions")
            err_box.add_class("hidden")
        except ApiError as exc:
            err_box.update(f"{exc.code}: {exc.detail}")
            err_box.remove_class("hidden")
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
            return

        self._orig_cfg = cfg if isinstance(cfg, dict) else {}
        self._draft = {f.path: _get_nested(self._orig_cfg, f.path) for f in EDITABLE_FIELDS}
        self._protected_draft = {f.path: _get_nested(self._orig_cfg, f.path) for f in PROTECTED_FIELDS}
        self._invalid_fields.clear()
        await self._rebuild_forms()

        self._schema_data = schema if isinstance(schema, dict) else {}
        self._render_schema()

        tr = self.tlmc_app.translator
        rtbl = self.query_one("#cfg-revisions-table", DataTable)
        rtbl.clear()
        rev_items = revs.get("items") or [] if isinstance(revs, dict) else (revs if isinstance(revs, list) else [])
        self.query_one("#cfg-revisions-heading", Static).update(
            f"{tr.t('config.revisionsTitle')} ({len(rev_items)})"
        )
        empty_rev = self.query_one("#cfg-revisions-empty", Static)
        if rev_items:
            empty_rev.add_class("hidden")
        else:
            empty_rev.remove_class("hidden")
        for rev in rev_items:
            diff_text = Text()
            diff_map = rev.get("diff") or {}
            for k, pair in diff_map.items():
                old_v, new_v = (pair[0], pair[1]) if isinstance(pair, list) and len(pair) >= 2 else ("?", pair)
                diff_text.append(f"{k}: ", style="bold")
                diff_text.append(_fmt_json_compact(old_v, 48), style="strike #f87171")
                diff_text.append(" → ", style="dim")
                diff_text.append(f"{_fmt_json_compact(new_v, 48)}   ", style="bold #34d399")
            ts_raw = str(rev.get("ts") or "-")
            ts_disp = ts_raw[:19].replace("T", " ") + ("Z" if ts_raw.endswith("Z") else "")
            rtbl.add_row(
                f"#{rev.get('id')}",
                ts_disp,
                str(rev.get("actor") or "-"),
                diff_text,
            )

    def _render_schema(self) -> None:
        tr = self.tlmc_app.translator
        ed_list = list(self._schema_data.get("editable") or [])
        pr_list = list(self._schema_data.get("protected") or [])
        self.query_one("#cfg-schema-collapsible", Collapsible).title = (
            f"{tr.t('config.schemaTitle')} (editable: {len(ed_list)}, protected: {len(pr_list)})"
        )
        body = self.query_one("#cfg-schema-body", Static)
        if self._schema_raw_mode:
            body.update(json.dumps(self._schema_data, indent=2, ensure_ascii=False))
        else:
            editable_pref = ", ".join(ed_list) or "-"
            protected_pref = ", ".join(pr_list) or "-"
            body.update(f"Editable Prefixes:\n  {editable_pref}\n\nProtected Prefixes:\n  {protected_pref}")

    def _field_label(self, f: FieldDef) -> str:
        tr = self.tlmc_app.translator
        if f.label_key:
            resolved = tr.t(f.label_key)
            if resolved != f.label_key:
                return resolved
        return f.label

    def _build_field_row(self, f: FieldDef, val: Any, *, disabled: bool = False) -> Vertical:
        tr = self.tlmc_app.translator
        orig = _get_nested(self._orig_cfg, f.path)
        is_dirty = val != orig
        label = Static(f"{self._field_label(f)} ({f.path})", markup=False)
        if f.field_type == "boolean":
            ctrl: Any = Switch(value=bool(val), id=_dom_id("cfg-switch", f.path), disabled=disabled)
        elif f.field_type in ("enum", "nullable_enum"):
            opts: list[tuple[str, str]] = ([("null (inherit)", "")] if f.nullable else []) + [(o, o) for o in f.options]
            cur = "" if val is None else str(val)
            if not any(v == cur for _, v in opts):
                cur = opts[0][1]
            ctrl = Select(opts, value=cur, id=_dom_id("cfg-select", f.path), disabled=disabled)
        elif f.field_type == "string_list":
            items_list = val if isinstance(val, list) else []
            cnt = len(items_list)
            preview = ", ".join(str(x) for x in items_list[:2])
            if cnt > 2:
                preview += ", …"
            action_lbl = tr.t("config.viewItems") if disabled else tr.t("config.editItems")
            btn_lbl = f"{cnt} item(s) [{action_lbl}]" + (f" · {preview}" if preview else "")
            # Always keep string_list button enabled so locked protected lists can still be inspected read-only
            ctrl = Button(btn_lbl, id=_dom_id("cfg-sl", f.path))
        else:
            ctrl = Input(
                value="" if val is None else str(val),
                placeholder="null" if f.nullable else "",
                id=_dom_id("cfg-input", f.path),
                disabled=disabled,
            )

        row_children: list[Any] = [label, ctrl]
        if is_dirty and not disabled:
            row_children.append(Static(f"was: {_fmt_json_compact(orig, 32)}", classes="muted", markup=False))
            row_children.append(Button(tr.t("config.revertField"), id=_dom_id("cfg-revert", f.path)))
        row = Horizontal(*row_children, classes="row gap-1", id=_dom_id("cfg-row", f.path))
        wrapper_cls = "dirty-field" if is_dirty else ""
        return Vertical(row, classes=wrapper_cls, id=_dom_id("cfg-wrap", f.path))

    async def _rebuild_forms(self) -> None:
        self._hydrating = True
        tr = self.tlmc_app.translator
        try:
            ehost = self.query_one("#cfg-editable-groups-host", Vertical)
            await ehost.remove_children()
            for group in DOMAIN_GROUPS:
                basic_fields = [f for f in group.fields if not f.advanced]
                adv_fields = [f for f in group.fields if f.advanced]
                g_title = tr.t(group.title_key) if group.title_key and tr.t(group.title_key) != group.title_key else group.title
                card_children: list[Any] = [Static(g_title, classes="section-title")]
                for f in basic_fields:
                    card_children.append(self._build_field_row(f, self._draft.get(f.path)))
                if adv_fields:
                    if self._advanced:
                        for f in adv_fields:
                            card_children.append(self._build_field_row(f, self._draft.get(f.path)))
                    else:
                        adv_dirty = sum(
                            1 for f in adv_fields if self._draft.get(f.path) != _get_nested(self._orig_cfg, f.path)
                        )
                        suffix = f" (+{adv_dirty} modified)" if adv_dirty else ""
                        adv_rows = [self._build_field_row(f, self._draft.get(f.path)) for f in adv_fields]
                        card_children.append(
                            Collapsible(
                                *adv_rows,
                                title=f"{tr.t('config.advancedMode')} ({len(adv_fields)}){suffix}",
                                collapsed=True,
                            )
                        )
                await ehost.mount(Vertical(*card_children, classes="card"))

            # Protected fields: when unlocked, ALWAYS show all protected fields so none are invisible in Basic mode
            phost = self.query_one("#cfg-protected-fields-host", Vertical)
            await phost.remove_children()
            p_basic = [f for f in PROTECTED_FIELDS if not f.advanced]
            p_adv = [f for f in PROTECTED_FIELDS if f.advanced]
            p_children: list[Any] = [
                self._build_field_row(f, self._protected_draft.get(f.path), disabled=not self._protected_unlocked)
                for f in p_basic
            ]
            if p_adv:
                if self._advanced or self._protected_unlocked:
                    for f in p_adv:
                        p_children.append(
                            self._build_field_row(
                                f, self._protected_draft.get(f.path), disabled=not self._protected_unlocked
                            )
                        )
                else:
                    p_adv_rows = [
                        self._build_field_row(f, self._protected_draft.get(f.path), disabled=True) for f in p_adv
                    ]
                    p_children.append(
                        Collapsible(
                            *p_adv_rows,
                            title=f"{tr.t('config.advancedMode')} ({len(p_adv)})",
                            collapsed=True,
                        )
                    )
            if p_children:
                await phost.mount(Vertical(*p_children))

            badge = self.query_one("#cfg-protected-badge", Static)
            unlock_btn = self.query_one("#cfg-unlock-protected-btn", Button)
            audit_box = self.query_one("#cfg-protected-audit-box", Vertical)
            if self._protected_unlocked:
                badge.update(f"[{tr.t('config.unlocked')}]")
                unlock_btn.label = tr.t("config.lockProtected")
                audit_box.remove_class("hidden")
            else:
                badge.update(f"[{tr.t('config.locked')}]")
                unlock_btn.label = tr.t("config.editProtected")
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
        return self._compute_patch(EDITABLE_FIELDS, self._draft)

    def _compute_protected_patch(self) -> dict[str, Any]:
        return self._compute_patch(PROTECTED_FIELDS, self._protected_draft)

    def _update_dirty_summary(self) -> None:
        ed_patch = self._compute_editable_patch()
        pr_patch = self._compute_protected_patch()
        combined = {**ed_patch, **pr_patch}
        box = self.query_one("#cfg-unsaved-box", Vertical)
        bar = self.query_one("#cfg-unsaved-summary", Static)
        diff_body = self.query_one("#cfg-diff-preview-body", Static)
        if combined or self._invalid_fields:
            keys = ", ".join(sorted(combined.keys()))
            msg = f"Unsaved changes ({len(combined)}): {keys}" if combined else ""
            if self._invalid_fields:
                inv = ", ".join(f"{k} ({v})" for k, v in self._invalid_fields.items())
                msg = (msg + " | " if msg else "") + f"Invalid: {inv}"
            bar.update(msg)
            lines = [
                f"{k}: {_fmt_json_compact(_get_nested(self._orig_cfg, k), 48)} → {_fmt_json_compact(v, 48)}"
                for k, v in sorted(combined.items())
            ]
            diff_body.update("\n".join(lines) or "-")
            box.remove_class("hidden")
        else:
            box.add_class("hidden")

    def _field_by_path(self, path: str) -> FieldDef | None:
        for f in EDITABLE_FIELDS + PROTECTED_FIELDS:
            if f.path == path:
                return f
        return None

    def _set_draft_value(self, f: FieldDef, val: Any) -> None:
        self._invalid_fields.pop(f.path, None)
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
        if f.field_type in ("number", "nullable_number"):
            if raw.strip() == "":
                if f.nullable:
                    self._set_draft_value(f, None)
                else:
                    self._invalid_fields[f.path] = "required number"
                    self._update_dirty_summary()
                return
            try:
                self._set_draft_value(f, _parse_number(raw))
            except ValueError:
                self._invalid_fields[f.path] = "invalid number"
                self._update_dirty_summary()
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
        if bid == "cfg-refresh-btn":
            self.refresh_data()
        elif bid == "cfg-open-routing-btn":
            self.shell.navigate_primary("routing")
        elif bid == "cfg-mode-basic":
            self._advanced = False
            self.query_one("#cfg-mode-basic", Button).add_class("active-pill")
            self.query_one("#cfg-mode-advanced", Button).remove_class("active-pill")
            self._rebuild_forms_worker()
        elif bid == "cfg-mode-advanced":
            self._advanced = True
            self.query_one("#cfg-mode-advanced", Button).add_class("active-pill")
            self.query_one("#cfg-mode-basic", Button).remove_class("active-pill")
            self._rebuild_forms_worker()
        elif bid == "cfg-discard-btn":
            self._draft = {f.path: _get_nested(self._orig_cfg, f.path) for f in EDITABLE_FIELDS}
            self._invalid_fields = {k: v for k, v in self._invalid_fields.items() if k not in self._draft}
            self._rebuild_forms_worker()
        elif bid == "cfg-save-editable-btn":
            self._save_editable()
        elif bid == "cfg-unlock-protected-btn":
            self._protected_unlocked = not self._protected_unlocked
            if not self._protected_unlocked:
                self._protected_draft = {f.path: _get_nested(self._orig_cfg, f.path) for f in PROTECTED_FIELDS}
                self._invalid_fields = {k: v for k, v in self._invalid_fields.items() if k not in self._protected_draft}
            self._rebuild_forms_worker()
        elif bid == "cfg-save-protected-btn":
            self._save_protected()
        elif bid == "cfg-schema-mode-structured":
            self._schema_raw_mode = False
            self.query_one("#cfg-schema-mode-structured", Button).add_class("active-pill")
            self.query_one("#cfg-schema-mode-raw", Button).remove_class("active-pill")
            self._render_schema()
        elif bid == "cfg-schema-mode-raw":
            self._schema_raw_mode = True
            self.query_one("#cfg-schema-mode-raw", Button).add_class("active-pill")
            self.query_one("#cfg-schema-mode-structured", Button).remove_class("active-pill")
            self._render_schema()
        elif bid.startswith("cfg-revert-"):
            path = bid.removeprefix("cfg-revert-").replace("__", ".")
            f = self._field_by_path(path)
            if f is not None:
                self._set_draft_value(f, _get_nested(self._orig_cfg, path))
                self._rebuild_forms_worker()
        elif bid.startswith("cfg-sl-"):
            path = bid.removeprefix("cfg-sl-").replace("__", ".")
            f = self._field_by_path(path)
            if f is not None:
                cur = self._draft.get(path) if not f.protected else self._protected_draft.get(path)
                is_ro = f.protected and not self._protected_unlocked
                self.app.push_screen(
                    StringListModal(
                        path,
                        list(cur) if isinstance(cur, list) else [],
                        read_only=is_ro,
                        on_apply=None if is_ro else (lambda items, fld=f: self._apply_modal_list(fld, items)),
                    )
                )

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
        ed_invalid = {k: v for k, v in self._invalid_fields.items() if k in self._draft}
        if ed_invalid:
            self.app.notify(f"Fix invalid fields first: {', '.join(ed_invalid.keys())}", severity="error")
            return
        patch = self._compute_editable_patch()
        if not patch:
            self.app.notify("No editable changes to save.")
            return
        try:
            res = await client.api_json("PUT", "config", {"patch": patch})
            rev = res.get("revision") if isinstance(res, dict) else None
            if rev is not None:
                self.app.notify(self.tlmc_app.translator.t("config.savedWithRev", rev=rev))
            else:
                self.app.notify(self.tlmc_app.translator.t("toast.saved"))
            self.refresh_data()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")

    @work(exclusive=True)
    async def _save_protected(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        pr_invalid = {k: v for k, v in self._invalid_fields.items() if k in self._protected_draft}
        if pr_invalid:
            self.app.notify(f"Fix invalid fields first: {', '.join(pr_invalid.keys())}", severity="error")
            return
        patch = self._compute_protected_patch()
        reason = self.query_one("#cfg-protected-reason-input", Input).value.strip()
        confirmed = self.query_one("#cfg-protected-confirm-checkbox", Checkbox).value
        if not patch:
            self.app.notify("No protected changes to save.")
            return
        if not reason or not confirmed:
            self.app.notify("Audit reason and confirmation checkbox are required.", severity="error")
            return
        try:
            res = await client.api_json("PUT", "config", {"patch": patch, "confirm": True, "reason": reason})
            rev = res.get("revision") if isinstance(res, dict) else None
            if rev is not None:
                self.app.notify(self.tlmc_app.translator.t("config.savedWithRev", rev=rev))
            else:
                self.app.notify(self.tlmc_app.translator.t("toast.saved"))
            self._protected_unlocked = False
            self.query_one("#cfg-protected-reason-input", Input).value = ""
            self.query_one("#cfg-protected-confirm-checkbox", Checkbox).value = False
            self.refresh_data()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
