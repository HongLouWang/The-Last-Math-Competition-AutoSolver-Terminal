"""OverviewView: 4-tier command center (KPIs, Funnel, Active Tasks, Quota Pool, Recent Activity)."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from rich.text import Text
from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Static

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.ui.widgets.status_badge import status_text
from tlmc_terminal.utils.formatting import (
    format_compact_tokens,
    format_reset_countdown,
    render_progress_bar,
    to_remaining_fraction,
)
from tlmc_terminal.utils.unicode_charts import render_funnel_segments

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp
    from tlmc_terminal.ui.shell import AppShellScreen


def _sort_running_tasks(running: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def _rank(item: dict[str, Any]) -> tuple[int, str]:
        state = str(item.get("state", ""))
        if state == "READY_TO_SUBMIT":
            return (0, str(item.get("id", "")))
        if not item.get("alive", True) or item.get("pause_reason"):
            return (1, str(item.get("id", "")))
        return (2, str(item.get("id", "")))

    return sorted(running, key=_rank)


class OverviewView(Vertical):
    """Four-tier Overview command center consuming status, quota (30s), and recent events."""

    def __init__(self) -> None:
        super().__init__(id="overview-view")
        self._unsub: Callable[[], None] | None = None
        self._quota: dict[str, Any] | None = None
        self._recent_events: list[dict[str, Any]] = []

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    @property
    def shell(self) -> AppShellScreen:
        return self.screen  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        with Horizontal(classes="kpi-grid"):
            with Vertical(classes="kpi-card"):
                yield Static(tr.t("overview.kpiSynced"), classes="muted")
                yield Static("—", id="kpi-synced-val", classes="kpi-value")
            with Vertical(classes="kpi-card"):
                yield Static(tr.t("overview.kpiActiveTasks"), classes="muted")
                yield Static("—", id="kpi-active-val", classes="kpi-value")
            with Vertical(classes="kpi-card", id="kpi-ready-card"):
                yield Static(tr.t("overview.kpiReadyApprove"), classes="muted")
                yield Static("—", id="kpi-ready-val", classes="kpi-value")
            with Vertical(classes="kpi-card"):
                yield Static(tr.t("overview.kpiMergedSubmitted"), classes="muted")
                yield Static("— / —", id="kpi-merged-val", classes="kpi-value")

        with Vertical(classes="card"):
            yield Static(tr.t("overview.funnelTitle"), classes="section-title")
            yield Static("", id="overview-funnel-bar")
            yield Horizontal(id="overview-funnel-legend", classes="row gap-1")

        with Vertical(classes="card"):
            yield Static(tr.t("overview.activeTasksTitle"), classes="section-title")
            yield DataTable(id="overview-active-tasks-table", cursor_type="row")

        with Vertical(classes="card"):
            yield Static(tr.t("overview.quotaTitle"), classes="section-title")
            yield Vertical(id="overview-quota-body")

        with Vertical(classes="card"):
            with Horizontal(classes="row gap-1"):
                yield Static(tr.t("overview.recentActivityTitle"), classes="section-title")
                yield Button(tr.t("overview.viewAllActivity"), id="overview-all-activity-btn")
            yield Vertical(id="overview-recent-events-body")

    def on_mount(self) -> None:
        tr = self.tlmc_app.translator
        tbl = self.query_one("#overview-active-tasks-table", DataTable)
        tbl.add_columns(
            tr.t("col.task"), tr.t("col.problem"), tr.t("col.state"),
            tr.t("col.round"), tr.t("col.alive"), tr.t("col.pauseReason"),
        )
        store = self.tlmc_app.telemetry
        if store is not None:
            self._unsub = store.subscribe(self._render_status)
        self.call_after_refresh(self._render_status)
        self.refresh_data()
        self.set_interval(30.0, self._poll_quota_tick)
        self.set_interval(15.0, self._poll_events_tick)

    def on_unmount(self) -> None:
        if self._unsub is not None:
            self._unsub()
            self._unsub = None

    def refresh_data(self) -> None:
        self._fetch_quota_and_events()

    @work(exclusive=False)
    async def _poll_quota_tick(self) -> None:
        store = self.tlmc_app.telemetry
        if store is not None and store.auto_poll:
            await self._fetch_quota_only()

    @work(exclusive=False)
    async def _poll_events_tick(self) -> None:
        store = self.tlmc_app.telemetry
        if store is not None and store.auto_poll:
            await self._fetch_events_only()

    async def _fetch_quota_only(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            self._quota = await client.api_json("GET", "quota")
            self._render_quota()
        except ApiError:
            pass

    async def _fetch_events_only(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            ev_resp = await client.api_json("GET", "events?after_id=0&limit=50")
            raw_items = list(ev_resp.get("items") or []) if isinstance(ev_resp, dict) else []
            raw_items.sort(key=lambda e: int(e.get("id", 0)), reverse=True)
            self._recent_events = raw_items[:8]
            await self._render_recent_events()
        except ApiError:
            pass

    @work(exclusive=True)
    async def _fetch_quota_and_events(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            self._quota = await client.api_json("GET", "quota")
            self._render_quota()
        except ApiError as exc:
            qbody = self.query_one("#overview-quota-body", Vertical)
            await qbody.remove_children()
            await qbody.mount(Static(f"Quota error: {exc.detail or exc.code}", classes="muted", markup=False))
        await self._fetch_events_only()

    def _render_status(self) -> None:
        if not self.is_mounted:
            return
        store = self.tlmc_app.telemetry
        if store is None or store.status.data is None:
            return
        data = store.status.data
        problems = data.get("problems") or {}
        tasks = data.get("tasks") or {}
        running = data.get("running") or []

        total_synced = sum(int(v) for v in problems.values())
        ready_cnt = int(tasks.get("READY_TO_SUBMIT", 0))
        merged_cnt = int(problems.get("merged", 0))
        submitted_cnt = int(problems.get("submitted", 0))

        self.query_one("#kpi-synced-val", Static).update(f"{total_synced:,}")
        self.query_one("#kpi-active-val", Static).update(str(len(running)))
        self.query_one("#kpi-ready-val", Static).update(str(ready_cnt))
        self.query_one("#kpi-merged-val", Static).update(f"{merged_cnt} / {submitted_cnt}")

        ready_card = self.query_one("#kpi-ready-card", Vertical)
        if ready_cnt > 0:
            ready_card.add_class("card-ready")
        else:
            ready_card.remove_class("card-ready")

        # Lifecycle funnel
        segs = render_funnel_segments(problems, width=72)
        bar = Text()
        for _, _, cells, color in segs:
            bar.append("█" * cells, style=color)
        self.query_one("#overview-funnel-bar", Static).update(
            bar if segs else self.tlmc_app.translator.t("overview.funnelEmpty")
        )
        self._update_funnel_legend(segs, total_synced)

        # Priority-sorted active tasks table
        tbl = self.query_one("#overview-active-tasks-table", DataTable)
        prev_cursor = tbl.cursor_row
        tbl.clear()
        tr = self.tlmc_app.translator
        for item in _sort_running_tasks(running):
            tid = str(item.get("id", ""))
            alive = "● yes" if item.get("alive") else "○ no"
            tbl.add_row(
                tid[:8],
                str(item.get("problem_id", "")),
                status_text(str(item.get("state", "")), tr),
                f"#{item.get('round', 0)}",
                alive,
                str(item.get("pause_reason") or "-"),
                key=tid,
            )
        if tbl.row_count > 0:
            tbl.move_cursor(row=min(prev_cursor, tbl.row_count - 1))

    @work(exclusive=True, group="funnel_legend")
    async def _update_funnel_legend(self, segs: list[tuple[str, int, int, str]], total: int = 0) -> None:
        if not self.is_mounted:
            return
        tr = self.tlmc_app.translator
        legend = self.query_one("#overview-funnel-legend", Horizontal)
        await legend.remove_children()
        for status_name, cnt, _, _ in segs:
            pct = int(round((cnt / total) * 100)) if total > 0 else 0
            lbl = f"{tr.format_status(status_name)}: {cnt} ({pct}%)"
            await legend.mount(Button(lbl, id=f"funnel-seg-{status_name}", classes="pill-btn"))

    @work(exclusive=True, group="quota_render")
    async def _render_quota(self) -> None:
        if not self.is_mounted or self._quota is None:
            return
        body = self.query_one("#overview-quota-body", Vertical)
        await body.remove_children()
        tr = self.tlmc_app.translator
        mode = self._quota.get("mode", "single_account")
        if mode == "managed":
            slots = self._quota.get("slots") or {}
            slot_str = "  ".join(f"{k}: {v}" for k, v in slots.items())
            await body.mount(Static(f"Healthy Slots → {slot_str or '-'}", markup=False))
            accounts = self._quota.get("accounts") or []
            if not accounts:
                await body.mount(Static("No managed accounts configured.", classes="muted"))
                return
            tbl = DataTable(id="overview-quota-accounts-table", cursor_type="row")
            tbl.add_columns(
                tr.t("col.account"), tr.t("col.provider"), tr.t("col.auth"), tr.t("col.status"),
                tr.t("col.leases"), tr.t("col.billingUsage"), tr.t("col.windows"),
            )
            for acct in accounts:
                is_metered = str(acct.get("provider_kind") or "") == "metered_api"
                readings = acct.get("readings") or []
                win_parts: list[str] = []
                for r in readings:
                    if r.get("remaining") is not None:
                        frac = to_remaining_fraction(r.get("remaining"))
                        cd = format_reset_countdown(r.get("reset_at"))
                        cd_s = f" ({cd})" if cd else ""
                        win_parts.append(
                            f"{r.get('window')}:{render_progress_bar(frac, 5)} {int(round(frac * 100))}%{cd_s}"
                        )
                win_txt = ", ".join(win_parts) or ("metered" if is_metered else "-")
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
                tbl.add_row(
                    str(acct.get("name", "")),
                    str(acct.get("provider_id") or acct.get("provider") or ""),
                    str(acct.get("auth_method") or "-"),
                    status_text(str(acct.get("status", "")), tr),
                    f"{acct.get('active_leases', 0)}/{acct.get('max_concurrent', 0)}",
                    billing_txt,
                    win_txt,
                    key=str(acct.get("name", "")),
                )
            await body.mount(tbl)
        else:
            roles = self._quota.get("roles") or {}
            if not roles:
                await body.mount(Static("Single-account quota data unavailable.", classes="muted"))
                return
            for role_name, info in roles.items():
                ok_tag = "[bold #34d399]OK[/]" if info.get("ok") else "[bold #f87171]LOW[/]"
                readings = info.get("readings") or []
                bars = []
                for r in readings:
                    rem = max(0.0, min(1.0, float(r.get("remaining", 0.0))))
                    filled = int(round(rem * 16))
                    bars.append(f"{r.get('window')}: {'█' * filled}{'░' * (16 - filled)} {int(round(rem * 100))}%")
                line = f"{role_name} ({info.get('provider', '-')}) {ok_tag}  " + " | ".join(bars)
                if info.get("reason") or info.get("error"):
                    line += f"  ({info.get('reason') or info.get('error')})"
                await body.mount(Static(line))

    async def _render_recent_events(self) -> None:
        if not self.is_mounted:
            return
        body = self.query_one("#overview-recent-events-body", Vertical)
        await body.remove_children()
        if not self._recent_events:
            await body.mount(Static(self.tlmc_app.translator.t("common.empty"), classes="muted"))
            return
        for ev in self._recent_events[:8]:
            ts = str(ev.get("ts") or "")[:19].replace("T", " ")
            await body.mount(
                Static(
                    f"#{ev.get('id')}  {ts}  [{ev.get('type')}]  prob={ev.get('problem_id') or '-'}  task={str(ev.get('task_id') or '-')[:8]}",
                    markup=False,
                )
            )

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        tid_or_name = str(event.row_key.value)
        if event.data_table.id == "overview-active-tasks-table":
            self.shell.push_view("task_detail", {"id": tid_or_name})
        elif event.data_table.id == "overview-quota-accounts-table":
            from tlmc_terminal.ui.drawers.account_detail import AccountDetailDrawer

            self.app.push_screen(AccountDetailDrawer(tid_or_name, on_mutated=self.refresh_data))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid.startswith("funnel-seg-"):
            status_name = bid.removeprefix("funnel-seg-")
            self.shell.navigate_primary("problems", {"local_status": status_name})
        elif bid == "overview-all-activity-btn":
            self.shell.navigate_primary("activity")
