"""RoutingView: 4-tab AI & Routing mission control (Providers & Models, Accounts, Profiles, Role Routing)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any
from urllib.parse import quote, urlencode

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Select, Static, TabbedContent, TabPane

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.types import format_rate_cell
from tlmc_terminal.ui.drawers.account_detail import AccountDetailDrawer
from tlmc_terminal.ui.modals.account_modal import AccountFormModal
from tlmc_terminal.ui.modals.confirm import ConfirmModal, ConfirmResult
from tlmc_terminal.ui.modals.profile_modal import ProfileEditModal
from tlmc_terminal.ui.modals.provider_modal import ModelPricingModal, ProviderCreateEditModal
from tlmc_terminal.ui.modals.role_route_modal import RoleRouteEditModal
from tlmc_terminal.ui.modals.routing_topology_modal import RoutingExportModal, RoutingImportModal
from tlmc_terminal.ui.widgets.status_badge import status_text
from tlmc_terminal.utils.formatting import (
    format_compact_tokens,
    format_reset_countdown,
    render_progress_bar,
    safe_dom_id,
    to_remaining_fraction,
)

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp

_TAB_MAP = {
    "providers": "tab-providers",
    "accounts": "tab-accounts",
    "profiles": "tab-profiles",
    "roles": "tab-roles",
}

_ACCOUNT_STATUSES = [
    ("Status: All", ""),
    ("active", "active"),
    ("cooldown", "cooldown"),
    ("exhausted", "exhausted"),
    ("disabled", "disabled"),
    ("needs_reauth", "needs_reauth"),
]


class RoutingView(Vertical):
    """Unified 4-tab AI & Routing workspace replacing the legacy AccountsView."""

    def __init__(self, *, initial_state: dict[str, Any] | None = None) -> None:
        super().__init__(id="routing-view")
        st = initial_state or {}
        raw_tab = str(st.get("tab") or "providers")
        self._active_tab = _TAB_MAP.get(raw_tab, raw_tab if raw_tab.startswith("tab-") else "tab-providers")
        self._acct_provider_filter = str(st.get("provider_id") or "")
        self._acct_status_filter = str(st.get("status") or "")

        self._capabilities: dict[str, Any] = {}
        self._providers: list[dict[str, Any]] = []
        self._selected_provider_id: str | None = None
        self._accounts: list[dict[str, Any]] = []
        self._profiles: list[dict[str, Any]] = []
        self._roles: list[dict[str, Any]] = []
        self._review_independence: str = "distinct_provider"

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def export_state(self) -> dict[str, Any]:
        return {
            "tab": self._active_tab,
            "provider_id": self._acct_provider_filter,
            "status": self._acct_status_filter,
        }

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        with Horizontal(classes="row gap-1"):
            yield Static(tr.t("routing.title"), classes="section-title")
            yield Button(tr.t("routing.importTopology"), id="routing-import-btn")
            yield Button(tr.t("routing.exportTopology"), id="routing-export-btn")
            yield Button(tr.t("telemetry.refresh"), id="routing-refresh-btn")
        yield Static(tr.t("routing.subtitle"), classes="muted")

        with TabbedContent(initial=self._active_tab, id="routing-tabs"):
            # Tab 1: Providers & Models
            with TabPane(tr.t("routing.tabProviders"), id="tab-providers"):
                with Horizontal(classes="row gap-1"):
                    yield Button(tr.t("routing.addProvider"), id="btn-add-provider", variant="primary")
                    yield Button(tr.t("routing.editProvider"), id="btn-edit-provider")
                    yield Button(tr.t("routing.deleteProvider"), id="btn-delete-provider", variant="error")
                    yield Button(tr.t("routing.discoverModels"), id="btn-discover-models")
                yield DataTable(id="providers-table", cursor_type="row")
                yield Static("Models & 6-Rate Pricing", id="provider-models-heading", classes="section-title")
                with Horizontal(classes="row gap-1"):
                    yield Button(tr.t("routing.addModel"), id="btn-add-model", variant="primary")
                    yield Button(tr.t("routing.editModel"), id="btn-edit-model")
                    yield Button(tr.t("routing.deleteModel"), id="btn-delete-model", variant="error")
                yield DataTable(id="provider-models-table", cursor_type="row")

            # Tab 2: Accounts
            with TabPane(tr.t("routing.tabAccounts"), id="tab-accounts"):
                with Horizontal(classes="row gap-1"):
                    yield Select([("Provider: All", "")], value="", id="acct-filter-provider")
                    yield Select(_ACCOUNT_STATUSES, value=self._acct_status_filter, id="acct-filter-status")
                with Horizontal(classes="row gap-1"):
                    yield Button(tr.t("routing.addAccount"), id="btn-add-account", variant="primary")
                    yield Button(tr.t("routing.editAccount"), id="btn-edit-account")
                    yield Button(tr.t("routing.importAmbient"), id="btn-import-ambient")
                    yield Button(tr.t("routing.refreshAll"), id="btn-refresh-all")
                yield DataTable(id="accounts-table", cursor_type="row")
                yield Horizontal(id="accounts-quick-actions", classes="row gap-1")

            # Tab 3: Profiles
            with TabPane(tr.t("routing.tabProfiles"), id="tab-profiles"):
                with Horizontal(classes="row gap-1"):
                    yield Button(tr.t("routing.addProfile"), id="btn-add-profile", variant="primary")
                    yield Button(tr.t("routing.editProfile"), id="btn-edit-profile")
                    yield Button(tr.t("routing.deleteProfile"), id="btn-delete-profile", variant="error")
                yield DataTable(id="profiles-table", cursor_type="row")

            # Tab 4: Role Routing
            with TabPane(tr.t("routing.tabRoles"), id="tab-roles"):
                with Horizontal(classes="row gap-1"):
                    yield Button(tr.t("routing.editRole"), id="btn-edit-role", variant="primary")
                    yield Static(tr.t("routing.reviewIndependence"), classes="muted")
                    yield Select(
                        [
                            ("distinct_provider", "distinct_provider"),
                            ("distinct_model", "distinct_model"),
                            ("none", "none"),
                        ],
                        value=self._review_independence,
                        id="routing-review-indep-select",
                    )
                yield DataTable(id="roles-table", cursor_type="row")

    def on_mount(self) -> None:
        tr = self.tlmc_app.translator
        self.query_one("#providers-table", DataTable).add_columns(
            tr.t("col.id"), tr.t("col.displayName"), tr.t("col.kind"), tr.t("col.protocol"),
            tr.t("col.baseUrl"), tr.t("col.models"), tr.t("col.accounts"), tr.t("col.profiles"), tr.t("col.enabled"),
        )
        self.query_one("#provider-models-table", DataTable).add_columns(
            tr.t("col.modelId"), tr.t("col.display"), tr.t("col.input"), tr.t("col.output"),
            tr.t("col.cacheHit"), tr.t("col.cacheMiss"), tr.t("col.write30m"), tr.t("col.write12h"), tr.t("col.source"),
        )
        self.query_one("#accounts-table", DataTable).add_columns(
            tr.t("col.name"), tr.t("col.provider"), tr.t("col.auth"), tr.t("col.clis"),
            tr.t("col.status"), tr.t("col.priority"), tr.t("col.leases"), tr.t("col.billingUsage"), tr.t("col.windows"),
        )
        self.query_one("#profiles-table", DataTable).add_columns(
            tr.t("col.name"), tr.t("col.cli"), tr.t("col.provider"), tr.t("col.model"),
            tr.t("col.effort"), tr.t("col.allowedAccounts"), tr.t("col.roles"), tr.t("col.description"),
        )
        self.query_one("#roles-table", DataTable).add_columns(
            tr.t("col.role"), tr.t("col.enabled"), tr.t("col.follow"), tr.t("col.effectiveSteps"),
            tr.t("col.policy"), tr.t("col.floors"), tr.t("col.timeout"), tr.t("col.slots"),
        )
        self.refresh_data()

    def refresh_data(self) -> None:
        self._load_all()

    @work(exclusive=True)
    async def _load_all(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            self._capabilities = await client.api_json("GET", "routing/capabilities")
        except ApiError:
            self._capabilities = {}

        try:
            prov_resp = await client.api_json("GET", "providers")
            self._providers = list(prov_resp.get("items") or []) if isinstance(prov_resp, dict) else []
        except ApiError as exc:
            self.app.notify(f"Providers: {exc.code}: {exc.detail}", severity="error")
            self._providers = []

        qs: dict[str, str] = {}
        if self._acct_provider_filter:
            qs["provider_id"] = self._acct_provider_filter
        if self._acct_status_filter:
            qs["status"] = self._acct_status_filter
        acct_path = f"accounts?{urlencode(qs)}" if qs else "accounts"
        try:
            acct_resp = await client.api_json("GET", acct_path)
            self._accounts = list(acct_resp.get("accounts") or []) if isinstance(acct_resp, dict) else []
        except ApiError as exc:
            self.app.notify(f"Accounts: {exc.code}: {exc.detail}", severity="error")
            self._accounts = []

        try:
            prof_resp = await client.api_json("GET", "profiles")
            self._profiles = list(prof_resp.get("items") or []) if isinstance(prof_resp, dict) else []
        except ApiError as exc:
            self.app.notify(f"Profiles: {exc.code}: {exc.detail}", severity="error")
            self._profiles = []

        try:
            roles_resp = await client.api_json("GET", "roles")
            self._roles = list(roles_resp.get("items") or []) if isinstance(roles_resp, dict) else []
        except ApiError as exc:
            self.app.notify(f"Roles: {exc.code}: {exc.detail}", severity="error")
            self._roles = []

        try:
            cfg = await client.api_json("GET", "config")
            rev_cfg = cfg.get("review") if isinstance(cfg, dict) else None
            if isinstance(rev_cfg, dict) and rev_cfg.get("independence"):
                self._review_independence = str(rev_cfg["independence"])
                isel = self.query_one("#routing-review-indep-select", Select)
                with isel.prevent(Select.Changed):
                    isel.value = self._review_independence
        except ApiError:
            pass

        self._render_providers()
        await self._render_accounts()
        self._render_profiles()
        self._render_roles()
        self._sync_tab_badges()

    def _sync_tab_badges(self) -> None:
        tr = self.tlmc_app.translator
        tabs = self.query_one("#routing-tabs", TabbedContent)
        labels = {
            "tab-providers": f"{tr.t('routing.tabProviders')} ({len(self._providers)})",
            "tab-accounts": f"{tr.t('routing.tabAccounts')} ({len(self._accounts)})",
            "tab-profiles": f"{tr.t('routing.tabProfiles')} ({len(self._profiles)})",
            "tab-roles": f"{tr.t('routing.tabRoles')} ({len(self._roles)})",
        }
        for pane_id, text in labels.items():
            try:
                tabs.get_tab(pane_id).label = text
            except Exception:
                pass

    def _render_providers(self) -> None:
        tbl = self.query_one("#providers-table", DataTable)
        with tbl.prevent(DataTable.RowHighlighted):
            tbl.clear()
            selected_row = 0
            for idx, p in enumerate(self._providers):
                pid = str(p.get("id", ""))
                if pid == self._selected_provider_id:
                    selected_row = idx
                kind_lbl = "builtin" if p.get("is_builtin") else str(p.get("kind") or "-")
                tbl.add_row(
                    pid,
                    str(p.get("display_name") or pid),
                    kind_lbl,
                    str(p.get("protocol") or "-"),
                    str(p.get("base_url") or "-"),
                    str(len(p.get("models") or [])),
                    str(p.get("accounts_count", 0)),
                    str(p.get("profiles_count", 0)),
                    "yes" if p.get("enabled", True) else "no",
                    key=pid,
                )
            if self._providers:
                if not self._selected_provider_id or not any(p.get("id") == self._selected_provider_id for p in self._providers):
                    self._selected_provider_id = str(self._providers[0].get("id"))
                    selected_row = 0
                tbl.move_cursor(row=selected_row)
            else:
                self._selected_provider_id = None
        self._render_selected_provider_models()

        # Sync provider filter options in Accounts tab
        psel = self.query_one("#acct-filter-provider", Select)
        opts = [("Provider: All", "")] + [
            (f"{p.get('display_name') or p.get('id')} ({p.get('id')})", str(p.get("id"))) for p in self._providers
        ]
        with psel.prevent(Select.Changed):
            psel.set_options(opts)
            if any(v == self._acct_provider_filter for _, v in opts):
                psel.value = self._acct_provider_filter

    def _current_provider(self) -> dict[str, Any] | None:
        if not self._selected_provider_id:
            return None
        return next((p for p in self._providers if str(p.get("id")) == self._selected_provider_id), None)

    def _render_selected_provider_models(self) -> None:
        prov = self._current_provider()
        heading = self.query_one("#provider-models-heading", Static)
        mtbl = self.query_one("#provider-models-table", DataTable)
        mtbl.clear()
        is_builtin = bool(prov.get("is_builtin")) if prov else False
        is_sub = (str(prov.get("kind") or "") == "subscription") if prov else False
        self.query_one("#btn-edit-provider", Button).disabled = prov is None or is_builtin
        self.query_one("#btn-delete-provider", Button).disabled = prov is None or is_builtin
        self.query_one("#btn-discover-models", Button).disabled = prov is None or is_sub
        if prov is None:
            heading.update("Models & 6-Rate Pricing")
            return
        heading.update(f"Models & 6-Rate Pricing — {prov.get('display_name') or prov.get('id')} ({prov.get('id')})")
        for m in prov.get("models") or []:
            mid = str(m.get("model_id", ""))
            disp = str(m.get("display_name") or "-")
            mtbl.add_row(
                mid,
                disp,
                "-" if is_sub else format_rate_cell(m.get("input_per_1m_usd")),
                "-" if is_sub else format_rate_cell(m.get("output_per_1m_usd")),
                "-" if is_sub else format_rate_cell(m.get("cache_hit_per_1m_usd")),
                "-" if is_sub else format_rate_cell(m.get("cache_miss_per_1m_usd")),
                "-" if is_sub else format_rate_cell(m.get("cache_write_30m_per_1m_usd")),
                "-" if is_sub else format_rate_cell(m.get("cache_write_12h_per_1m_usd")),
                str(m.get("source") or "manual"),
                key=mid,
            )

    def _selected_model(self) -> dict[str, Any] | None:
        prov = self._current_provider()
        if prov is None:
            return None
        mtbl = self.query_one("#provider-models-table", DataTable)
        models = list(prov.get("models") or [])
        if mtbl.row_count == 0 or mtbl.cursor_row < 0 or mtbl.cursor_row >= len(models):
            return None
        return models[mtbl.cursor_row]

    async def _render_accounts(self) -> None:
        tbl = self.query_one("#accounts-table", DataTable)
        tbl.clear()
        actions = self.query_one("#accounts-quick-actions", Horizontal)
        await actions.remove_children()
        tr = self.tlmc_app.translator
        for idx, acct in enumerate(self._accounts):
            name = str(acct.get("name", ""))
            pid = str(acct.get("provider_id") or acct.get("provider") or "-")
            is_metered = str(acct.get("provider_kind") or "") == "metered_api"
            clis = ", ".join(acct.get("compatible_agents") or []) or "-"
            if is_metered:
                d_cost = float(acct.get("day_cost_usd") or 0.0)
                w_cost = float(acct.get("week_cost_usd") or 0.0)
                d_lim = acct.get("daily_budget_usd")
                w_lim = acct.get("weekly_budget_usd")
                billing_txt = (
                    f"${d_cost:.4f}/{'$' + f'{d_lim:g}' if d_lim is not None else '∞'} · "
                    f"${w_cost:.4f}/{'$' + f'{w_lim:g}' if w_lim is not None else '∞'}"
                )
            else:
                dtok = format_compact_tokens(acct.get("day_tokens"))
                dlim = format_compact_tokens(acct.get("daily_token_limit")) if acct.get("daily_token_limit") else "∞"
                wtok = format_compact_tokens(acct.get("week_tokens"))
                wlim = format_compact_tokens(acct.get("weekly_token_limit")) if acct.get("weekly_token_limit") else "∞"
                billing_txt = f"{dtok}/{dlim} d · {wtok}/{wlim} w"
            readings = acct.get("readings") or []
            win_parts: list[str] = []
            for r in readings:
                if r.get("remaining") is not None:
                    frac = to_remaining_fraction(r.get("remaining"))
                    cd = format_reset_countdown(r.get("reset_at"))
                    cd_s = f" ({cd})" if cd else ""
                    win_parts.append(f"{r.get('window')}:{render_progress_bar(frac, 5)} {int(round(frac * 100))}%{cd_s}")
            win_txt = ", ".join(win_parts) or ("metered" if is_metered else "-")
            tbl.add_row(
                name,
                pid,
                str(acct.get("auth_method") or "-"),
                clis,
                status_text(str(acct.get("status", "")), tr, show_raw_in_zh=True),
                str(acct.get("priority", 0)),
                f"{acct.get('active_leases', 0)}/{acct.get('max_concurrent', 0)}",
                billing_txt,
                win_txt,
                key=name,
            )
            if idx < 12:
                btn = Button(
                    f"{name} {tr.t('common.details')}",
                    id=safe_dom_id("acct-details-", name),
                    classes="pill-btn",
                )
                btn._account_name = name  # type: ignore[attr-defined]
                await actions.mount(btn)

    def _selected_account(self) -> dict[str, Any] | None:
        tbl = self.query_one("#accounts-table", DataTable)
        if tbl.row_count == 0 or tbl.cursor_row < 0 or tbl.cursor_row >= len(self._accounts):
            return None
        return self._accounts[tbl.cursor_row]

    def _render_profiles(self) -> None:
        tbl = self.query_one("#profiles-table", DataTable)
        tbl.clear()
        for prof in self._profiles:
            pname = str(prof.get("name", ""))
            allowed = ", ".join(prof.get("allowed_accounts") or []) or "all"
            roles = ", ".join(prof.get("referenced_by_roles") or []) or "-"
            tbl.add_row(
                pname,
                str(prof.get("coding_agent") or "-"),
                str(prof.get("provider_id") or "-"),
                str(prof.get("model_id") or "-"),
                str(prof.get("thinking_effort") or "default"),
                allowed,
                roles,
                str(prof.get("description") or "-"),
                key=pname,
            )
        self._sync_profile_delete_guard()

    def _sync_profile_delete_guard(self) -> None:
        prof = self._selected_profile()
        in_use = bool(prof and (prof.get("referenced_by_roles") or []))
        self.query_one("#btn-delete-profile", Button).disabled = prof is None or in_use

    def _selected_profile(self) -> dict[str, Any] | None:
        tbl = self.query_one("#profiles-table", DataTable)
        if tbl.row_count == 0 or tbl.cursor_row < 0 or tbl.cursor_row >= len(self._profiles):
            return None
        return self._profiles[tbl.cursor_row]

    def _render_roles(self) -> None:
        tbl = self.query_one("#roles-table", DataTable)
        tbl.clear()
        for r in self._roles:
            rname = str(r.get("role", ""))
            eff = " → ".join(r.get("effective_steps") or r.get("steps") or []) or "-"
            floors = f"{r.get('weekly_min', 0):.2f} / {r.get('five_hour_min', 0):.2f}"
            tbl.add_row(
                rname,
                "yes" if r.get("enabled", True) else "no",
                str(r.get("follow_role") or "-"),
                eff,
                str(r.get("selection_policy") or "-"),
                floors,
                f"{r.get('timeout_hours', 0):g}h",
                str(r.get("available_slots", 0)),
                key=rname,
            )

    def _selected_role(self) -> dict[str, Any] | None:
        tbl = self.query_one("#roles-table", DataTable)
        if tbl.row_count == 0 or tbl.cursor_row < 0 or tbl.cursor_row >= len(self._roles):
            return None
        return self._roles[tbl.cursor_row]

    def on_tabbed_content_tab_activated(self, event: TabbedContent.TabActivated) -> None:
        if event.pane and event.pane.id:
            self._active_tab = event.pane.id
            self.refresh(layout=True)
            if self.parent is not None and hasattr(self.parent, "scroll_home"):
                self.parent.scroll_home(animate=False)

    def on_select_changed(self, event: Select.Changed) -> None:
        sid = event.select.id
        val = "" if event.value is Select.BLANK else str(event.value)
        if sid == "acct-filter-provider":
            if val != self._acct_provider_filter:
                self._acct_provider_filter = val
                self.refresh_data()
        elif sid == "acct-filter-status":
            if val != self._acct_status_filter:
                self._acct_status_filter = val
                self.refresh_data()
        elif sid == "routing-review-indep-select" and val and val != self._review_independence:
            self._save_review_independence(val)

    @work(exclusive=True)
    async def _save_review_independence(self, val: str) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            await client.api_json("PUT", "config", {"patch": {"review.independence": val}})
            self._review_independence = val
            self.app.notify(self.tlmc_app.translator.t("toast.saved"))
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.data_table.id == "providers-table" and event.row_key is not None:
            pid = str(event.row_key.value)
            if pid != self._selected_provider_id:
                self._selected_provider_id = pid
                self._render_selected_provider_models()
        elif event.data_table.id == "profiles-table":
            self._sync_profile_delete_guard()

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        tid = event.data_table.id
        if tid == "providers-table":
            self._selected_provider_id = str(event.row_key.value)
            self._render_selected_provider_models()
        elif tid == "provider-models-table":
            prov = self._current_provider()
            model = self._selected_model()
            if prov and model:
                self.app.push_screen(
                    ModelPricingModal(
                        str(prov["id"]),
                        provider_kind=str(prov.get("kind") or "metered_api"),
                        model=model,
                        on_saved=self.refresh_data,
                    )
                )
        elif tid == "accounts-table":
            self.app.push_screen(
                AccountDetailDrawer(
                    str(event.row_key.value),
                    providers=self._providers,
                    on_mutated=self.refresh_data,
                )
            )
        elif tid == "profiles-table":
            prof = self._selected_profile()
            if prof:
                self.app.push_screen(
                    ProfileEditModal(
                        self._providers,
                        accounts=self._accounts,
                        capabilities=self._capabilities,
                        profile=prof,
                        on_saved=self.refresh_data,
                    )
                )
        elif tid == "roles-table":
            role = self._selected_role()
            if role:
                self.app.push_screen(
                    RoleRouteEditModal(
                        role,
                        self._profiles,
                        review_independence=self._review_independence,
                        on_saved=self.refresh_data,
                    )
                )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "routing-export-btn":
            self._export_topology()
        elif bid == "routing-import-btn":
            self.app.push_screen(RoutingImportModal(on_imported=self.refresh_data))
        elif bid == "routing-refresh-btn":
            self.refresh_data()
        elif bid == "btn-add-provider":
            presets = list(self._capabilities.get("metered_presets") or [])
            self.app.push_screen(ProviderCreateEditModal(presets=presets, on_saved=self.refresh_data))
        elif bid == "btn-edit-provider":
            prov = self._current_provider()
            if prov is None:
                self.app.notify("Select a provider first.", severity="warning")
                return
            self.app.push_screen(ProviderCreateEditModal(provider=prov, on_saved=self.refresh_data))
        elif bid == "btn-delete-provider":
            prov = self._current_provider()
            if prov is None:
                return
            pid = str(prov["id"])
            self.app.push_screen(
                ConfirmModal(
                    title=f"Delete provider {pid}?",
                    description="Built-in providers or providers referenced by accounts/profiles cannot be deleted.",
                    confirm_label="Delete",
                    destructive=True,
                ),
                callback=lambda res, p=pid: self._on_delete_provider_confirm(res, p),
            )
        elif bid == "btn-discover-models":
            prov = self._current_provider()
            if prov is not None:
                self._discover_models(str(prov["id"]))
        elif bid == "btn-add-model":
            prov = self._current_provider()
            if prov is None:
                self.app.notify("Select a provider first.", severity="warning")
                return
            self.app.push_screen(
                ModelPricingModal(
                    str(prov["id"]),
                    provider_kind=str(prov.get("kind") or "metered_api"),
                    on_saved=self.refresh_data,
                )
            )
        elif bid == "btn-edit-model":
            prov = self._current_provider()
            model = self._selected_model()
            if prov is None or model is None:
                self.app.notify("Select a model first.", severity="warning")
                return
            self.app.push_screen(
                ModelPricingModal(
                    str(prov["id"]),
                    provider_kind=str(prov.get("kind") or "metered_api"),
                    model=model,
                    on_saved=self.refresh_data,
                )
            )
        elif bid == "btn-delete-model":
            prov = self._current_provider()
            model = self._selected_model()
            if prov is None or model is None:
                return
            pid, mid = str(prov["id"]), str(model["model_id"])
            self.app.push_screen(
                ConfirmModal(
                    title=f"Delete model {mid}?",
                    description=f"Remove {mid} from provider {pid}.",
                    confirm_label="Delete",
                    destructive=True,
                ),
                callback=lambda res, p=pid, m=mid: self._on_delete_model_confirm(res, p, m),
            )
        elif bid == "btn-add-account":
            self.app.push_screen(AccountFormModal(self._providers, on_saved=self.refresh_data))
        elif bid == "btn-edit-account":
            acct = self._selected_account()
            if acct is None:
                self.app.notify("Select an account first.", severity="warning")
                return
            self.app.push_screen(AccountFormModal(self._providers, account=acct, on_saved=self.refresh_data))
        elif bid == "btn-import-ambient":
            tr = self.tlmc_app.translator
            self.app.push_screen(
                ConfirmModal(
                    title=tr.t("routing.importAmbientConfirmTitle"),
                    description=tr.t("routing.importAmbientConfirmDesc"),
                    confirm_label=tr.t("routing.importAmbient"),
                ),
                callback=self._on_import_ambient_confirm,
            )
        elif bid == "btn-refresh-all":
            self._refresh_all_accounts()
        elif bid.startswith("acct-details-"):
            name = str(getattr(event.button, "_account_name", "") or bid.removeprefix("acct-details-"))
            self.app.push_screen(AccountDetailDrawer(name, providers=self._providers, on_mutated=self.refresh_data))
        elif bid == "btn-add-profile":
            self.app.push_screen(
                ProfileEditModal(
                    self._providers,
                    accounts=self._accounts,
                    capabilities=self._capabilities,
                    on_saved=self.refresh_data,
                )
            )
        elif bid == "btn-edit-profile":
            prof = self._selected_profile()
            if prof is None:
                self.app.notify("Select a profile first.", severity="warning")
                return
            self.app.push_screen(
                ProfileEditModal(
                    self._providers,
                    accounts=self._accounts,
                    capabilities=self._capabilities,
                    profile=prof,
                    on_saved=self.refresh_data,
                )
            )
        elif bid == "btn-delete-profile":
            prof = self._selected_profile()
            if prof is None:
                return
            pname = str(prof["name"])
            self.app.push_screen(
                ConfirmModal(
                    title=f"Delete profile {pname}?",
                    description="Profiles referenced by active role routes cannot be deleted.",
                    confirm_label="Delete",
                    destructive=True,
                ),
                callback=lambda res, n=pname: self._on_delete_profile_confirm(res, n),
            )
        elif bid == "btn-edit-role":
            role = self._selected_role()
            if role is None:
                self.app.notify("Select a role first.", severity="warning")
                return
            self.app.push_screen(
                RoleRouteEditModal(
                    role,
                    self._profiles,
                    review_independence=self._review_independence,
                    on_saved=self.refresh_data,
                )
            )

    @work(exclusive=True)
    async def _export_topology(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            resp = await client.api_json("POST", "routing/export", {})
            text = json.dumps(resp.get("bundle", resp), indent=2, ensure_ascii=False)
            self.tlmc_app.copy_text(text)
            self.app.push_screen(RoutingExportModal(text))
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")

    def _on_import_ambient_confirm(self, res: ConfirmResult | None) -> None:
        if res is not None and res.confirmed:
            self._import_ambient()

    def _on_delete_provider_confirm(self, res: ConfirmResult | None, provider_id: str) -> None:
        if res is not None and res.confirmed:
            self._delete_provider(provider_id)

    @work(exclusive=True)
    async def _delete_provider(self, provider_id: str) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            await client.api_json("DELETE", f"providers/{quote(provider_id, safe='')}")
            self.app.notify(self.tlmc_app.translator.t("toast.actionOk"))
            self.refresh_data()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")

    @work(exclusive=True)
    async def _discover_models(self, provider_id: str) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            res = await client.api_json("POST", f"providers/{quote(provider_id, safe='')}/discover-models", {"save": True})
            total = len(res.get("discovered") or [])
            added = int(res.get("added_count", 0))
            self.app.notify(f"Discovered {total} model(s) for {provider_id} (+{added} added).")
            self.refresh_data()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")

    def _on_delete_model_confirm(self, res: ConfirmResult | None, provider_id: str, model_id: str) -> None:
        if res is not None and res.confirmed:
            self._delete_model(provider_id, model_id)

    @work(exclusive=True)
    async def _delete_model(self, provider_id: str, model_id: str) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            await client.api_json(
                "DELETE",
                f"providers/{quote(provider_id, safe='')}/models?{urlencode({'model_id': model_id})}",
            )
            self.app.notify(self.tlmc_app.translator.t("toast.actionOk"))
            self.refresh_data()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")

    @work(exclusive=True)
    async def _import_ambient(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            res = await client.api_json("POST", "accounts/import-ambient", {"overwrite": True})
            cnt = int(res.get("count", 0))
            gh_cnt = int(res.get("github_count", 0))
            self.app.notify(f"Imported {cnt} inference account(s) and {gh_cnt} GitHub account(s).")
            self.refresh_data()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")

    @work(exclusive=True)
    async def _refresh_all_accounts(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            res = await client.api_json("POST", "accounts/refresh-all", {})
            cnt = int(res.get("refreshed_count", 0))
            errs = len(res.get("errors") or [])
            self.app.notify(f"Refreshed {cnt} account(s) ({errs} error(s)).")
            self.refresh_data()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")

    def _on_delete_profile_confirm(self, res: ConfirmResult | None, name: str) -> None:
        if res is not None and res.confirmed:
            self._delete_profile(name)

    @work(exclusive=True)
    async def _delete_profile(self, name: str) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            await client.api_json("DELETE", f"profiles/{quote(name, safe='')}")
            self.app.notify(self.tlmc_app.translator.t("toast.actionOk"))
            self.refresh_data()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
