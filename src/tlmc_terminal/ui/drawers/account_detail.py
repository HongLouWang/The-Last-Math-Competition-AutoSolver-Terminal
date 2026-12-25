"""AccountDetailDrawer: account ops, 409 pinned_tasks force-remove, Braille QuotaSnapshotsChart, recent events."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Static

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.ui.modals.account_limits import AccountLimitsModal
from tlmc_terminal.ui.modals.confirm import ConfirmModal, ConfirmResult
from tlmc_terminal.utils.unicode_charts import render_braille_timeseries

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp


class AccountDetailDrawer(ModalScreen[None]):
    """Right-docked Account inspector with Enable/Disable/Refresh/Limits/2-stage Remove and Braille chart."""

    BINDINGS = [("escape", "dismiss", "Close")]

    def __init__(self, account_name: str, *, on_mutated: Callable[[], None] | None = None) -> None:
        super().__init__(id="account-detail-drawer")
        self._account_name = account_name
        self._on_mutated = on_mutated
        self._data: dict[str, Any] | None = None

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        with Vertical(classes="drawer-card"):
            with Horizontal(classes="row gap-1"):
                yield Static(f"Account: {self._account_name}", id="acct-drawer-title", classes="section-title")
                yield Button("Close", id="acct-drawer-close")
            yield Vertical(id="acct-drawer-body")

    def on_mount(self) -> None:
        self._load_account()

    @work(exclusive=True)
    async def _load_account(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        body = self.query_one("#acct-drawer-body", Vertical)
        await body.remove_children()
        try:
            data = await client.api_json("GET", f"accounts/{quote(self._account_name, safe='')}")
        except ApiError as exc:
            await body.mount(Static(f"Error: {exc.detail or exc.code}", classes="card-err"))
            return
        self._data = data
        acct = data.get("account") or {}
        tr = self.tlmc_app.translator

        # Action toolbar
        actions: list[Button] = []
        if acct.get("status") != "active":
            actions.append(Button(tr.t("accounts.enable"), id="acct-enable-btn", variant="primary"))
        if acct.get("status") != "disabled":
            actions.append(Button(tr.t("accounts.disable"), id="acct-disable-btn"))
        actions.append(Button(tr.t("accounts.forceRefresh"), id="acct-refresh-btn"))
        actions.append(Button(tr.t("accounts.editLimits"), id="acct-limits-btn"))
        actions.append(Button(tr.t("accounts.remove"), id="acct-remove-btn", variant="error"))
        await body.mount(Horizontal(*actions, classes="row gap-1"))

        # Summary metadata
        compat_clis = ", ".join(acct.get("compatible_agents") or []) or "-"
        meta = acct.get("metadata") if isinstance(acct.get("metadata"), dict) else {}
        summary = (
            f"Status: {tr.format_status(str(acct.get('status', '')), show_raw_in_zh=True)}  |  Provider: {acct.get('provider', '-')}\n"
            f"Compatible CLIs: {compat_clis}\n"
            f"Subject: {acct.get('subject') or '-'}  |  Roles: {', '.join(acct.get('roles') or []) or '-'}\n"
            f"Priority: {acct.get('priority', 0)}  |  Leases: {acct.get('active_leases', 0)} / {acct.get('max_concurrent', 0)}  |  Pinned Tasks: {data.get('pinned_tasks', 0)}\n"
            f"Rate Limits: {acct.get('consecutive_rate_limits', 0)}  |  Cooldown: {acct.get('cooldown_until') or '-'}\n"
            f"Token Expiry: {acct.get('token_expires_at') or '-'}"
        )
        if meta.get("base_url"):
            summary += f"\nBase URL: {meta['base_url']}"
        if isinstance(meta.get("models"), list) and meta["models"]:
            summary += f"\nModels: {', '.join(str(m) for m in meta['models'])}"
        if acct.get("status_reason"):
            summary += f"\nReason: {acct['status_reason']}"
        await body.mount(Vertical(Static(summary), classes="card"))

        # Braille Quota Snapshots Chart
        snaps = list(data.get("snapshots") or [])
        series: dict[str, list[float]] = {}
        for snap in snaps:
            win = str(snap.get("window") or "default")
            val = snap.get("remaining_fraction")
            if val is not None:
                series.setdefault(win, []).append(float(val))
        chart_text = render_braille_timeseries(series, width=44, height_rows=5)
        await body.mount(
            Vertical(
                Static(tr.t("accounts.snapshotsChart"), classes="section-title"),
                Static(chart_text),
                classes="card",
            )
        )

        # Recent events
        events = list(data.get("recent_events") or [])
        ev_widgets = [Static("Recent Events", classes="section-title")]
        if not events:
            ev_widgets.append(Static(tr.t("common.empty"), classes="muted"))
        for ev in events[:20]:
            ev_widgets.append(Static(f"#{ev.get('id')} {str(ev.get('ts') or '')[:16]} [{ev.get('type')}]"))
        await body.mount(Vertical(*ev_widgets, classes="card"))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        tr = self.tlmc_app.translator
        if bid == "acct-drawer-close":
            self.dismiss(None)
        elif bid == "acct-enable-btn":
            self._simple_post("enable")
        elif bid == "acct-refresh-btn":
            self._simple_post("refresh")
        elif bid == "acct-disable-btn":
            self.app.push_screen(
                ConfirmModal(
                    title=f"Disable account {self._account_name}?",
                    confirm_label=tr.t("accounts.disable"),
                    input_label="Optional reason",
                    input_placeholder="e.g. maintenance",
                ),
                callback=self._on_disable_confirm,
            )
        elif bid == "acct-limits-btn" and self._data and self._data.get("account"):
            self.app.push_screen(
                AccountLimitsModal(
                    self._data["account"],
                    on_saved=self._after_mutation,
                )
            )
        elif bid == "acct-remove-btn":
            self.app.push_screen(
                ConfirmModal(
                    title=f"Remove account {self._account_name}?",
                    description="Removes credentials and account record from pool.",
                    confirm_label=tr.t("accounts.remove"),
                    destructive=True,
                    checkbox_label=tr.t("accounts.purgeSandbox"),
                    checkbox_default=False,
                ),
                callback=lambda res: self._on_remove_confirm(res, force=False),
            )

    def _after_mutation(self) -> None:
        if self._on_mutated is not None:
            self._on_mutated()
        self._load_account()

    @work(exclusive=True)
    async def _simple_post(self, action: str) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            await client.api_json("POST", f"accounts/{quote(self._account_name, safe='')}/{action}", {})
            self.app.notify(self.tlmc_app.translator.t("toast.actionOk"))
            self._after_mutation()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")

    def _on_disable_confirm(self, res: ConfirmResult | None) -> None:
        if res is not None and res.confirmed:
            self._do_disable(res.text)

    @work(exclusive=True)
    async def _do_disable(self, reason: str) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        payload = {"reason": reason} if reason else {}
        try:
            await client.api_json("POST", f"accounts/{quote(self._account_name, safe='')}/disable", payload)
            self.app.notify(self.tlmc_app.translator.t("toast.actionOk"))
            self._after_mutation()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")

    def _on_remove_confirm(self, res: ConfirmResult | None, *, force: bool) -> None:
        if res is not None and res.confirmed:
            self._do_remove(force=force, purge_sandbox=res.checked)

    @work(exclusive=True)
    async def _do_remove(self, *, force: bool, purge_sandbox: bool) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            await client.api_json(
                "DELETE",
                f"accounts/{quote(self._account_name, safe='')}",
                {"force": force, "purge_sandbox": purge_sandbox},
            )
            self.app.notify(self.tlmc_app.translator.t("toast.actionOk"))
            if self._on_mutated is not None:
                self._on_mutated()
            self.dismiss(None)
        except ApiError as exc:
            if not force and exc.status == 409 and exc.code == "pinned_tasks":
                tr = self.tlmc_app.translator
                pinned = (self._data or {}).get("pinned_tasks", 0)
                self.app.call_later(
                    self.app.push_screen,
                    ConfirmModal(
                        title=f"Force Remove {self._account_name}?",
                        description=f"{pinned} task(s) are pinned to this account. Force unbind and remove?",
                        confirm_label=tr.t("accounts.forceRemove"),
                        destructive=True,
                        checkbox_label=tr.t("accounts.purgeSandbox"),
                        checkbox_default=purge_sandbox,
                    ),
                    lambda res: self._on_remove_confirm(res, force=True),
                )
            else:
                self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
