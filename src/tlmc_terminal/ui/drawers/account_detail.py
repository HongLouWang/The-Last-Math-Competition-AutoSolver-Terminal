"""AccountDetailDrawer: inference account ops, 409 force-remove, USD budgets, Braille chart, recent events."""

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
from tlmc_terminal.ui.modals.account_modal import AccountFormModal
from tlmc_terminal.ui.modals.confirm import ConfirmModal, ConfirmResult
from tlmc_terminal.utils.formatting import (
    format_compact_tokens,
    format_reset_countdown,
    render_progress_bar,
    to_remaining_fraction,
)
from tlmc_terminal.utils.unicode_charts import render_braille_timeseries

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp


class AccountDetailDrawer(ModalScreen[None]):
    """Right-docked Account inspector with Enable/Disable/Refresh/Edit/2-stage Remove and Braille chart."""

    BINDINGS = [("escape", "dismiss", "Close")]

    def __init__(
        self,
        account_name: str,
        *,
        providers: list[dict[str, Any]] | None = None,
        on_mutated: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(id="account-detail-drawer")
        self._account_name = account_name
        self._providers = list(providers or [])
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
            await body.mount(
                Vertical(
                    Static(f"Error: {exc.detail or exc.code}", markup=False),
                    Button(self.tlmc_app.translator.t("common.retry"), id="acct-drawer-retry-btn"),
                    classes="card-err",
                )
            )
            return
        self._data = data
        acct = data.get("account") or {}
        tr = self.tlmc_app.translator

        provider_id = str(acct.get("provider_id") or acct.get("provider") or "-")
        provider_kind = str(acct.get("provider_kind") or "-")
        auth_method = str(acct.get("auth_method") or "-")
        can_test = provider_kind == "metered_api" or auth_method in ("api_key", "coding_plan_key")

        row1_actions: list[Button] = []
        if acct.get("status") != "active":
            row1_actions.append(Button(tr.t("accounts.enable"), id="acct-enable-btn", variant="primary"))
        if acct.get("status") != "disabled":
            row1_actions.append(Button(tr.t("accounts.disable"), id="acct-disable-btn"))
        row1_actions.append(Button(tr.t("accounts.forceRefresh"), id="acct-refresh-btn"))
        if can_test:
            row1_actions.append(Button(tr.t("routing.testConnection"), id="acct-test-conn-btn"))
        row2_actions: list[Button] = [
            Button(
                tr.t("accounts.reauth"),
                id="acct-reauth-btn",
                variant="primary" if acct.get("status") == "needs_reauth" else "default",
            ),
            Button(tr.t("routing.editAccount"), id="acct-edit-btn"),
            Button(tr.t("accounts.remove"), id="acct-remove-btn", variant="error"),
        ]
        await body.mount(Horizontal(*row1_actions, classes="row gap-1"))
        await body.mount(Horizontal(*row2_actions, classes="row gap-1"))
        await body.mount(Static("", id="acct-drawer-test-banner", classes="card hidden", markup=False))

        compat_clis = ", ".join(acct.get("compatible_agents") or []) or "-"
        d_cost = float(acct.get("day_cost_usd") or 0.0)
        w_cost = float(acct.get("week_cost_usd") or 0.0)
        d_budget = acct.get("daily_budget_usd")
        w_budget = acct.get("weekly_budget_usd")
        d_budget_s = f"${d_budget:g}" if d_budget is not None else "∞"
        w_budget_s = f"${w_budget:g}" if w_budget is not None else "∞"
        d_tok_lim = format_compact_tokens(acct.get("daily_token_limit")) if acct.get("daily_token_limit") else "∞"
        w_tok_lim = format_compact_tokens(acct.get("weekly_token_limit")) if acct.get("weekly_token_limit") else "∞"
        d_req_lim = str(acct.get("daily_request_limit")) if acct.get("daily_request_limit") else "∞"
        summary_lines = [
            f"Status: {tr.format_status(str(acct.get('status', '')), show_raw_in_zh=True)}  |  Provider: {provider_id} ({provider_kind})",
            f"Auth: {auth_method}  |  Region: {acct.get('region') or '-'}  |  Compatible CLIs: {compat_clis}",
            f"Subject: {acct.get('subject') or '-'}",
            f"Priority: {acct.get('priority', 0)}  |  Leases: {acct.get('active_leases', 0)} / {acct.get('max_concurrent', 0)}  |  Pinned Tasks: {data.get('pinned_tasks', 0)}",
        ]
        if provider_kind == "metered_api":
            summary_lines.append(f"USD Spend: ${d_cost:.4f} / {d_budget_s} (day)  ·  ${w_cost:.4f} / {w_budget_s} (week)")
        summary_lines.extend(
            [
                f"Usage: {format_compact_tokens(acct.get('day_tokens'))} / {d_tok_lim} tok/d  ·  {format_compact_tokens(acct.get('week_tokens'))} / {w_tok_lim} tok/w  ·  {acct.get('day_requests', 0)} / {d_req_lim} req/d",
                f"Rate Limits: {acct.get('consecutive_rate_limits', 0)}  |  Cooldown: {acct.get('cooldown_until') or '-'}",
                f"Token Expiry: {acct.get('token_expires_at') or '-'}",
                f"Last Refreshed: {str(acct.get('last_refreshed_at') or '-')[:19].replace('T', ' ')}  |  Last Quota: {str(acct.get('last_quota_at') or '-')[:19].replace('T', ' ')}  |  Last Used: {str(acct.get('last_used_at') or '-')[:19].replace('T', ' ')}",
            ]
        )
        if acct.get("status_reason"):
            summary_lines.append(f"Reason: {acct['status_reason']}")
        meta_dict = acct.get("metadata")
        if isinstance(meta_dict, dict) and meta_dict:
            meta_s = "  ".join(f"{k}={v}" for k, v in meta_dict.items())
            summary_lines.append(f"Metadata: {meta_s}")
        await body.mount(Vertical(Static("\n".join(summary_lines), markup=False), classes="card"))

        # Current Quota Readings card
        readings = list(acct.get("readings") or [])
        if readings:
            r_widgets: list[Static] = [Static(tr.t("accounts.currentWindows"), classes="section-title")]
            for r in readings:
                win = str(r.get("window") or "default")
                frac = to_remaining_fraction(r.get("remaining"))
                pct = int(round(frac * 100))
                cd = format_reset_countdown(r.get("reset_at"))
                cd_s = f"  ({cd})" if cd else ""
                r_widgets.append(
                    Static(f"{win:10s} {render_progress_bar(frac, 12)} {pct:3d}%{cd_s}", markup=False)
                )
            await body.mount(Vertical(*r_widgets, classes="card"))

        snaps = sorted(
            list(data.get("snapshots") or []),
            key=lambda s: (str(s.get("taken_at") or ""), int(s.get("id") or 0)),
        )
        canonical_windows = ("5h", "five_hour", "weekly", "1h_core", "1h_graphql")
        raw_series: dict[str, list[float]] = {}
        for snap in snaps:
            win = str(snap.get("window") or "default")
            val = snap.get("remaining_fraction")
            if val is not None:
                raw_series.setdefault(win, []).append(float(val))
        series: dict[str, list[float]] = {}
        for win in canonical_windows:
            if win in raw_series:
                series[win] = raw_series[win]
        for win, vals in raw_series.items():
            if win not in series:
                series[win] = vals
        chart_text = render_braille_timeseries(series, width=44, height_rows=5)
        range_widgets: list[Static] = [
            Static(tr.t("accounts.snapshotsChart"), classes="section-title"),
            Static(chart_text),
        ]
        if snaps:
            first_ts = str(snaps[0].get("taken_at") or "")[:16].replace("T", " ")
            last_ts = str(snaps[-1].get("taken_at") or "")[:16].replace("T", " ")
            if first_ts or last_ts:
                range_widgets.append(Static(f"{first_ts} → {last_ts}", classes="muted", markup=False))
        await body.mount(Vertical(*range_widgets, classes="card"))

        events = list(data.get("recent_events") or [])
        ev_widgets: list[Any] = [Static("Recent Events", classes="section-title")]
        if not events:
            ev_widgets.append(Static(tr.t("common.empty"), classes="muted"))
        for idx, ev in enumerate(events[:50]):
            payload = ev.get("payload") or {}
            p_str = " ".join(f"{k}={v}" for k, v in payload.items()) if isinstance(payload, dict) else ""
            line = f"#{ev.get('id')} {str(ev.get('ts') or '')[:16]} [{ev.get('type')}]"
            if p_str:
                line += f"  {p_str[:100]}"
            row_items: list[Any] = [Static(line, markup=False)]
            if ev.get("problem_id"):
                pb = Button(str(ev["problem_id"]), id=f"acct-ev-prob-{idx}", classes="pill-btn")
                pb._problem_id = str(ev["problem_id"])  # type: ignore[attr-defined]
                row_items.append(pb)
            if ev.get("task_id"):
                tb = Button(str(ev["task_id"])[:8], id=f"acct-ev-task-{idx}", classes="pill-btn")
                tb._task_id = str(ev["task_id"])  # type: ignore[attr-defined]
                row_items.append(tb)
            ev_widgets.append(Horizontal(*row_items, classes="row gap-1"))
        await body.mount(Vertical(*ev_widgets, classes="card"))

    def refresh_data(self) -> None:
        self._load_account()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        tr = self.tlmc_app.translator
        if bid == "acct-drawer-close":
            self.dismiss(None)
        elif bid == "acct-drawer-retry-btn":
            self._load_account()
        elif bid == "acct-enable-btn":
            self._simple_post("enable")
        elif bid == "acct-refresh-btn":
            self._simple_post("refresh")
        elif bid == "acct-test-conn-btn":
            self._test_connection()
        elif bid == "acct-reauth-btn" and self._data and self._data.get("account"):
            acct = self._data["account"]
            provs = self._providers or [{"id": acct.get("provider_id") or acct.get("provider") or "zai_sub"}]
            self.app.push_screen(
                AccountFormModal(provs, account=acct, mode="reauth", on_saved=self._after_mutation)
            )
        elif bid.startswith("acct-ev-prob-"):
            pid = str(getattr(event.button, "_problem_id", ""))
            if pid:
                self.dismiss(None)
                from tlmc_terminal.ui.shell import AppShellScreen

                if isinstance(self.app.screen, AppShellScreen):
                    self.app.screen.push_view("problem_detail", {"id": pid})
        elif bid.startswith("acct-ev-task-"):
            tid = str(getattr(event.button, "_task_id", ""))
            if tid:
                self.dismiss(None)
                from tlmc_terminal.ui.shell import AppShellScreen

                if isinstance(self.app.screen, AppShellScreen):
                    self.app.screen.push_view("task_detail", {"id": tid})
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
        elif bid == "acct-edit-btn" and self._data and self._data.get("account"):
            acct = self._data["account"]
            provs = self._providers or [{"id": acct.get("provider_id") or acct.get("provider") or "zai_sub"}]
            self.app.push_screen(AccountFormModal(provs, account=acct, on_saved=self._after_mutation))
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
    async def _test_connection(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        banner = self.query_one("#acct-drawer-test-banner", Static)
        banner.update("Testing connection...")
        banner.remove_class("hidden")
        try:
            res = await client.api_json("POST", "accounts/test-connection", {"name": self._account_name})
            ok = bool(res.get("ok"))
            msg = str(res.get("message") or res.get("detail") or res.get("error") or ("OK" if ok else "Failed"))
            banner.update(f"{'✔' if ok else '✖'} {msg}")
        except ApiError as exc:
            banner.update(f"✖ {exc.code}: {exc.detail}")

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
            if not force and exc.status == 409 and exc.code in ("in_use", "pinned_tasks"):
                tr = self.tlmc_app.translator
                pinned = int((self._data or {}).get("pinned_tasks") or 0)
                detail = exc.detail or f"{pinned} pinned task(s) or active profile reference(s)."
                self.app.call_later(
                    self.app.push_screen,
                    ConfirmModal(
                        title=f"Force Remove {self._account_name}?",
                        description=f"{detail} (pinned_tasks={pinned}). Force unbind and remove?",
                        confirm_label=tr.t("accounts.forceRemove"),
                        destructive=True,
                        checkbox_label=tr.t("accounts.purgeSandbox"),
                        checkbox_default=purge_sandbox,
                    ),
                    lambda res: self._on_remove_confirm(res, force=True),
                )
            else:
                self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
