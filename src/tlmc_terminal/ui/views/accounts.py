"""AccountsView: provider/role/status filtering, single-account notice, and AccountDetailDrawer."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Select, Static

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.types import ACCOUNT_PROVIDER_IDS
from tlmc_terminal.ui.drawers.account_detail import AccountDetailDrawer
from tlmc_terminal.ui.widgets.status_badge import status_text

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp

_PROVIDERS = [("Provider: All", "")] + [(p, p) for p in ACCOUNT_PROVIDER_IDS]
_ROLES = [("Role: All", ""), ("triage", "triage"), ("prover", "prover"), ("reviewer", "reviewer"), ("sync", "sync"), ("submit", "submit")]
_STATUSES = [
    ("Status: All", ""),
    ("active", "active"),
    ("cooldown", "cooldown"),
    ("exhausted", "exhausted"),
    ("disabled", "disabled"),
    ("needs_reauth", "needs_reauth"),
]


class AccountsView(Vertical):
    """Managed multi-account pool view."""

    def __init__(self, *, initial_state: dict[str, Any] | None = None) -> None:
        super().__init__(id="accounts-view")
        st = initial_state or {}
        self._provider = str(st.get("provider") or "")
        self._role = str(st.get("role") or "")
        self._status = str(st.get("status") or "")

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def export_state(self) -> dict[str, Any]:
        return {"provider": self._provider, "role": self._role, "status": self._status}

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        yield Static(tr.t("accounts.title"), classes="section-title")
        with Horizontal(classes="row gap-1"):
            yield Select(_PROVIDERS, value=self._provider, id="acct-filter-provider")
            yield Select(_ROLES, value=self._role, id="acct-filter-role")
            yield Select(_STATUSES, value=self._status, id="acct-filter-status")
            yield Button(tr.t("common.resetFilters"), id="acct-reset-filters")
        yield Static("", id="accounts-single-notice", classes="card hidden")
        yield DataTable(id="accounts-table", cursor_type="row")
        yield Horizontal(id="accounts-quick-actions", classes="row gap-1")

    def on_mount(self) -> None:
        self.query_one("#accounts-table", DataTable).add_columns(
            "Name", "Provider", "Compatible CLIs", "Subject", "Roles", "Status", "Priority", "Leases", "Token Expiry", "Cooldown"
        )
        self.refresh_data()

    def refresh_data(self) -> None:
        self._load_accounts()

    @work(exclusive=True)
    async def _load_accounts(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        qs: dict[str, str] = {}
        if self._provider:
            qs["provider"] = self._provider
        if self._role:
            qs["role"] = self._role
        if self._status:
            qs["status"] = self._status
        path = f"accounts?{urlencode(qs)}" if qs else "accounts"
        try:
            resp = await client.api_json("GET", path)
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
            return

        notice = self.query_one("#accounts-single-notice", Static)
        tbl = self.query_one("#accounts-table", DataTable)
        actions = self.query_one("#accounts-quick-actions", Horizontal)
        await actions.remove_children()
        tr = self.tlmc_app.translator

        if resp.get("mode") == "single_account":
            notice.update(tr.t("accounts.singleMode"))
            notice.remove_class("hidden")
            tbl.clear()
            return
        notice.add_class("hidden")
        tbl.clear()
        for acct in resp.get("accounts") or []:
            name = str(acct.get("name", ""))
            compat = ",".join(acct.get("compatible_agents") or []) or "-"
            tbl.add_row(
                name,
                str(acct.get("provider", "-")),
                compat,
                str(acct.get("subject") or "-"),
                ",".join(acct.get("roles") or []),
                status_text(str(acct.get("status", "")), tr),
                str(acct.get("priority", 0)),
                f"{acct.get('active_leases', 0)}/{acct.get('max_concurrent', 0)}",
                str(acct.get("token_expires_at") or "-")[:16].replace("T", " "),
                str(acct.get("cooldown_until") or "-")[:16].replace("T", " "),
                key=name,
            )
            await actions.mount(Button(f"{name} {tr.t('common.details')}", id=f"acct-details-{name}", classes="pill-btn"))

    def on_select_changed(self, event: Select.Changed) -> None:
        sid = event.select.id
        val = "" if event.value is Select.BLANK else str(event.value)
        if sid == "acct-filter-provider":
            self._provider = val
        elif sid == "acct-filter-role":
            self._role = val
        elif sid == "acct-filter-status":
            self._status = val
        else:
            return
        self.refresh_data()

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id == "accounts-table":
            self.app.push_screen(AccountDetailDrawer(str(event.row_key.value), on_mutated=self.refresh_data))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "acct-reset-filters":
            self._provider = self._role = self._status = ""
            self.query_one("#acct-filter-provider", Select).value = ""
            self.query_one("#acct-filter-role", Select).value = ""
            self.query_one("#acct-filter-status", Select).value = ""
            self.refresh_data()
        elif bid.startswith("acct-details-"):
            name = bid.removeprefix("acct-details-")
            self.app.push_screen(AccountDetailDrawer(name, on_mutated=self.refresh_data))
