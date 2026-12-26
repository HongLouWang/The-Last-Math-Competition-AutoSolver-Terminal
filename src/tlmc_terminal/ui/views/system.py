"""SystemView: Daemons grid, Redis watermarks, paginated Sync Runs, and Active Auth Sessions revocation."""

from __future__ import annotations

from typing import TYPE_CHECKING

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Static

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.ui.modals.confirm import ConfirmModal, ConfirmResult
from tlmc_terminal.ui.modals.text_detail import TextDetailModal
from tlmc_terminal.ui.widgets.pager import DataTablePager
from tlmc_terminal.utils.formatting import format_utc_timestamp

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp


def _bar(used: int, total: int, width: int = 16) -> str:
    pct = 0.0 if total <= 0 else max(0.0, min(1.0, used / total))
    filled = int(round(pct * width))
    return f"{'█' * filled}{'░' * (width - filled)} {used}/{total}"


class SystemView(Vertical):
    """Daemons health, Redis watermarks, sync runs, and auth session revocation."""

    def __init__(self) -> None:
        super().__init__(id="system-view")
        self._sync_offset = 0
        self._sync_limit = 20
        self._sync_items: list[dict] = []
        self._session_busy = False

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        yield Static(tr.t("system.title"), classes="section-title")
        yield Static("Supervisor unavailable — showing Redis heartbeat data only.", id="sys-supervisor-warn", classes="card-warn hidden")
        with Vertical(classes="card"):
            yield Static(tr.t("system.daemonsTitle"), classes="section-title")
            yield DataTable(id="sys-daemons-table")
        with Vertical(classes="card"):
            yield Static(tr.t("system.redisTitle"), classes="section-title")
            yield Static("", id="sys-redis-watermarks")
        with Vertical(classes="card"):
            yield Static(tr.t("system.syncRunsTitle"), classes="section-title")
            yield DataTable(id="sys-sync-table", cursor_type="row")
            yield DataTablePager(limit=self._sync_limit, id="sys-sync-pager")
        with Vertical(classes="card"):
            with Horizontal(classes="row gap-1"):
                yield Static(tr.t("system.sessionsTitle"), classes="section-title")
                yield Button(tr.t("system.revokeOthers"), id="revoke-other-sessions-btn", variant="error")
            yield DataTable(id="sys-sessions-table", cursor_type="row")
            yield Horizontal(id="sys-session-actions", classes="row gap-1")

    def on_mount(self) -> None:
        tr = self.tlmc_app.translator
        self.query_one("#sys-daemons-table", DataTable).add_columns(
            tr.t("col.daemon"), tr.t("col.alive"), tr.t("col.pid"), tr.t("col.age"),
            tr.t("col.heartbeat"), tr.t("col.lock"), tr.t("col.supervisor"),
        )
        self.query_one("#sys-sync-table", DataTable).add_columns(
            tr.t("col.id"), tr.t("col.started"), tr.t("col.sha"), tr.t("col.new"),
            tr.t("col.solved"), tr.t("col.changed"), tr.t("col.extPrs"), tr.t("col.error"),
        )
        self.query_one("#sys-sessions-table", DataTable).add_columns(
            tr.t("col.id"), tr.t("col.ip"), tr.t("col.created"), tr.t("col.lastSeen"),
            tr.t("col.expires"), tr.t("col.status"),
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
            health = await client.api_json("GET", "system/health")
            self._render_health(health)
        except ApiError as exc:
            self.app.notify(f"System health: {exc.code}: {exc.detail}", severity="error")

        try:
            sync = await client.api_json("GET", f"sync-runs?limit={self._sync_limit}&offset={self._sync_offset}")
            self._render_sync_runs(sync)
        except ApiError as exc:
            self.app.notify(f"Sync runs: {exc.code}: {exc.detail}", severity="error")

        try:
            sessions = await client.fetch_sessions()
            await self._render_sessions(sessions)
        except ApiError as exc:
            self.app.notify(f"Auth sessions: {exc.code}: {exc.detail}", severity="error")

    def _render_health(self, health: dict) -> None:
        warn = self.query_one("#sys-supervisor-warn", Static)
        if health.get("supervisor_available", True):
            warn.add_class("hidden")
        else:
            warn.remove_class("hidden")

        dtbl = self.query_one("#sys-daemons-table", DataTable)
        dtbl.clear()
        for d in health.get("daemons") or []:
            dtbl.add_row(
                str(d.get("name", "")),
                "[bold #34d399]ALIVE[/]" if d.get("alive") else "[bold #f87171]STALE[/]",
                str(d.get("pid") or "-"),
                f"{d['age_seconds']}s" if d.get("age_seconds") is not None else "-",
                format_utc_timestamp(d.get("heartbeat_ts")),
                "-" if d.get("lock_held") is None else ("yes" if d["lock_held"] else "no"),
                str(d.get("supervisor_state") or "-"),
            )

        r = health.get("redis") or {}
        wm = (
            f"Pause: {r.get('pause', '-')}   |   Archive Queue: {r.get('archive_queue_len', 0)}\n"
            f"Lake Slots:  {_bar(int(r.get('lake_slots_used', 0)), int(r.get('lake_slots_total', 0)))}\n"
            f"PR Rate/hr:  {_bar(int(r.get('pr_rate_last_hour', 0)), int(r.get('pr_rate_limit', 0)))}\n"
            f"Concurrency: {_bar(int(r.get('effective_concurrency', 0)), int(r.get('max_parallel', 0)))}"
        )
        self.query_one("#sys-redis-watermarks", Static).update(wm)

    def _render_sync_runs(self, sync: dict) -> None:
        stbl = self.query_one("#sys-sync-table", DataTable)
        stbl.clear()
        self._sync_items = list(sync.get("items") or [])
        for item in self._sync_items:
            sha = str(item.get("upstream_sha") or "-")
            stbl.add_row(
                f"#{item.get('id')}",
                str(item.get("started_at") or "-")[:19].replace("T", " "),
                sha[:10],
                str(item.get("new_problems", 0)),
                str(item.get("newly_solved", 0)),
                str(item.get("statement_changed", 0)),
                str(item.get("foreign_pr_problems", 0)),
                str(item.get("error") or "-")[:40],
                key=str(item.get("id")),
            )
        self.query_one("#sys-sync-pager", DataTablePager).update_state(
            offset=self._sync_offset, limit=self._sync_limit, total=int(sync.get("total", 0))
        )

    async def _render_sessions(self, sessions: dict) -> None:
        sestbl = self.query_one("#sys-sessions-table", DataTable)
        sestbl.clear()
        act_row = self.query_one("#sys-session-actions", Horizontal)
        await act_row.remove_children()
        tr = self.tlmc_app.translator
        has_other_active = False
        for s in sessions.get("items") or []:
            sid = int(s["id"])
            flags = []
            if s.get("is_current"):
                flags.append("current")
            flags.append("revoked" if s.get("revoked") else "active")
            sestbl.add_row(
                f"#{sid}",
                str(s.get("ip") or "-"),
                str(s.get("created_at") or "-")[:19].replace("T", " "),
                str(s.get("last_seen_at") or "-")[:19].replace("T", " "),
                str(s.get("expires_at") or "-")[:19].replace("T", " "),
                " · ".join(flags),
                key=str(sid),
            )
            if not s.get("is_current") and not s.get("revoked"):
                has_other_active = True
                await act_row.mount(Button(f"{tr.t('system.revoke')} #{sid}", id=f"sys-revoke-{sid}", variant="error"))
        self.query_one("#revoke-other-sessions-btn", Button).disabled = (not has_other_active) or self._session_busy

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id == "sys-sync-table":
            sid = str(event.row_key.value)
            item = next((i for i in self._sync_items if str(i.get("id")) == sid), None)
            if item is not None:
                body = (
                    f"Sync Run #{sid}\n"
                    f"Started: {item.get('started_at') or '-'}\n"
                    f"Full Upstream SHA: {item.get('upstream_sha') or '-'}\n"
                    f"Error:\n{item.get('error') or 'None'}"
                )
                self.app.push_screen(TextDetailModal(f"Sync Run #{sid}", body))

    def on_data_table_pager_page_changed(self, event: DataTablePager.PageChanged) -> None:
        self._sync_offset = event.offset
        self.refresh_data()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "revoke-other-sessions-btn":
            self.app.push_screen(
                ConfirmModal(
                    title="Revoke All Other Sessions?",
                    description="All other web and terminal sessions will be signed out immediately.",
                    confirm_label="Revoke All Others",
                    destructive=True,
                ),
                callback=self._on_revoke_others_confirm,
            )
        elif bid.startswith("sys-revoke-"):
            sid = int(bid.removeprefix("sys-revoke-"))
            self.app.push_screen(
                ConfirmModal(
                    title=f"Revoke Session #{sid}?",
                    description="This session token will be invalidated immediately.",
                    confirm_label="Revoke",
                    destructive=True,
                ),
                callback=lambda res: self._on_revoke_single_confirm(sid, res),
            )

    def _on_revoke_others_confirm(self, res: ConfirmResult | None) -> None:
        if res is not None and res.confirmed:
            self._do_revoke_others()

    @work(exclusive=True)
    async def _do_revoke_others(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            res = await client.revoke_other_sessions()
            self.app.notify(f"Revoked {res.get('revoked_count', 0)} other session(s).")
            self.refresh_data()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")

    def _on_revoke_single_confirm(self, sid: int, res: ConfirmResult | None) -> None:
        if res is not None and res.confirmed:
            self._do_revoke_single(sid)

    @work(exclusive=True)
    async def _do_revoke_single(self, sid: int) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            await client.revoke_session(sid)
            self.app.notify(f"Revoked session #{sid}.")
            self.refresh_data()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
