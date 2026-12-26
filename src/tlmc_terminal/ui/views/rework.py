"""ReworkView: rejection KPI strip, Rework policy form with dirty tracking, and paginated tracked rejections."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Input, Label, Select, Static

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.ui.drawers.pr_detail import PrDetailDrawer
from tlmc_terminal.ui.modals.confirm import ConfirmModal, ConfirmResult
from tlmc_terminal.ui.widgets.pager import DataTablePager
from tlmc_terminal.ui.widgets.status_badge import StatusBadge, status_text

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp
    from tlmc_terminal.ui.shell import AppShellScreen


class ReworkView(Vertical):
    """PR Rework policy and rejected-PR triage center."""

    def __init__(self) -> None:
        super().__init__(id="rework-view")
        self._offset = 0
        self._limit = 50
        self._items: list[dict[str, Any]] = []
        self._orig_settings: dict[str, Any] = {}
        self._loaded = False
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
            yield Static(tr.t("rework.title"), classes="section-title")
            yield Button(tr.t("telemetry.refresh"), id="rework-refresh-btn")
        yield Horizontal(id="rework-kpi-strip", classes="kpi-grid")
        with Vertical(classes="card"):
            yield Static(tr.t("rework.policyTitle"), classes="section-title")
            yield Static("", id="rework-dirty-bar", classes="card-warn hidden", markup=False)
            yield Label(tr.t("rework.fieldMode"))
            yield Select(
                [(tr.t("rework.followSubmitMode"), ""), ("auto", "auto"), ("manual", "manual")],
                value="",
                id="rework-mode-select",
            )
            yield Label(tr.t("rework.fieldDetect"))
            yield Select(
                [("closed", "closed"), ("changes_requested", "changes_requested"), ("both", "both")],
                value="closed",
                id="rework-detect-select",
            )
            yield Label(tr.t("rework.fieldStrategy"))
            yield Select(
                [("new_pr", "new_pr"), ("update_or_new", "update_or_new"), ("reopen", "reopen")],
                value="new_pr",
                id="rework-strategy-select",
            )
            with Horizontal(classes="row gap-1"):
                yield Label(tr.t("rework.fieldMaxSub"))
                yield Input(value="", id="rework-max-sub-input")
                yield Label(tr.t("rework.fieldPollMin"))
                yield Input(value="", id="rework-poll-min-input")
            with Horizontal(classes="row gap-1"):
                yield Button(tr.t("rework.savePolicy"), id="rework-save-btn", variant="primary", disabled=True)
                yield Button(tr.t("config.discard"), id="rework-discard-btn", disabled=True)

        with Vertical(classes="card"):
            with Horizontal(classes="row gap-1"):
                yield Static(tr.t("rework.trackedRejections"), id="rework-tracked-heading", classes="section-title")
                yield Button(tr.t("rework.setLimit"), id="rework-row-limit-btn")
                yield Button(tr.t("problemDetail.unlockRework"), id="rework-row-unlock-btn", variant="warning")
                yield Button(tr.t("rework.openProblem"), id="rework-row-problem-btn")
                yield Button(tr.t("common.details"), id="rework-row-details-btn")
            yield DataTable(id="rework-rejections-table", cursor_type="row")
            yield Static(tr.t("rework.trackedEmpty"), id="rework-empty-notice", classes="muted hidden")
            yield DataTablePager(limit=self._limit, id="rework-pager")

    def on_mount(self) -> None:
        tr = self.tlmc_app.translator
        self.query_one("#rework-rejections-table", DataTable).add_columns(
            tr.t("col.problem"), tr.t("col.pr"), tr.t("col.status"), tr.t("col.category"), tr.t("col.summary"),
        )
        self.refresh_data()

    def refresh_data(self) -> None:
        self._load_rework()

    def _selected_item(self) -> dict[str, Any] | None:
        tbl = self.query_one("#rework-rejections-table", DataTable)
        if tbl.row_count == 0 or tbl.cursor_row < 0 or tbl.cursor_row >= len(self._items):
            return None
        return self._items[tbl.cursor_row]

    def _sync_row_buttons(self) -> None:
        item = self._selected_item()
        rej = item.get("rejection") if isinstance(item, dict) else None
        is_exhausted = isinstance(rej, dict) and rej.get("status") == "exhausted"
        self.query_one("#rework-row-limit-btn", Button).disabled = item is None
        self.query_one("#rework-row-unlock-btn", Button).disabled = not is_exhausted
        self.query_one("#rework-row-problem-btn", Button).disabled = item is None or not item.get("problem_id")
        self.query_one("#rework-row-details-btn", Button).disabled = item is None

    def _compute_dirty_diff(self) -> list[str]:
        if not self._loaded:
            return []
        diffs: list[str] = []
        s = self._orig_settings
        cur_mode = self.query_one("#rework-mode-select", Select).value
        mode_v = None if cur_mode in (Select.BLANK, "") else str(cur_mode)
        if mode_v != s.get("mode"):
            diffs.append(f"rework.mode: {s.get('mode')} → {mode_v}")
        det_v = str(self.query_one("#rework-detect-select", Select).value)
        if det_v != str(s.get("detect") or "closed"):
            diffs.append(f"rework.detect: {s.get('detect')} → {det_v}")
        strat_v = str(self.query_one("#rework-strategy-select", Select).value)
        if strat_v != str(s.get("resubmit_strategy") or "new_pr"):
            diffs.append(f"rework.resubmit_strategy: {s.get('resubmit_strategy')} → {strat_v}")
        raw_max = self.query_one("#rework-max-sub-input", Input).value.strip()
        if raw_max != str(s.get("max_submissions_per_problem", "")):
            diffs.append(f"rework.max_submissions_per_problem: {s.get('max_submissions_per_problem')} → {raw_max}")
        raw_poll = self.query_one("#rework-poll-min-input", Input).value.strip()
        if raw_poll != str(s.get("poll_minutes", "")):
            diffs.append(f"rework.poll_minutes: {s.get('poll_minutes')} → {raw_poll}")
        return diffs

    def _sync_dirty_bar(self) -> None:
        diffs = self._compute_dirty_diff()
        bar = self.query_one("#rework-dirty-bar", Static)
        self.query_one("#rework-discard-btn", Button).disabled = not bool(diffs)
        if diffs:
            bar.update("Unsaved policy changes: " + "  |  ".join(diffs))
            bar.remove_class("hidden")
        else:
            bar.add_class("hidden")

    @work(exclusive=True)
    async def _load_rework(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            rw = await client.api_json("GET", "rework/settings")
            prs = await client.api_json(
                "GET", f"prs?has_rejection=true&limit={self._limit}&offset={self._offset}"
            )
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
            return

        tr = self.tlmc_app.translator
        kpi = self.query_one("#rework-kpi-strip", Horizontal)
        await kpi.remove_children()
        rejs = rw.get("rejections") or {}
        if not rejs:
            await kpi.mount(Static(tr.t("rework.trackedEmpty"), classes="muted"))
        else:
            for k, v in rejs.items():
                await kpi.mount(
                    Vertical(
                        StatusBadge(str(k), translator=tr),
                        Static(str(v), classes="kpi-value"),
                        classes="kpi-card",
                    )
                )

        s = dict(rw.get("settings") or {})
        self._orig_settings = s
        self._loaded = True
        self._hydrating = True
        try:
            self.query_one("#rework-mode-select", Select).value = str(s.get("mode") or "")
            self.query_one("#rework-detect-select", Select).value = str(s.get("detect") or "closed")
            self.query_one("#rework-strategy-select", Select).value = str(s.get("resubmit_strategy") or "new_pr")
            self.query_one("#rework-max-sub-input", Input).value = str(s.get("max_submissions_per_problem", 10))
            self.query_one("#rework-poll-min-input", Input).value = str(s.get("poll_minutes", 10))
            self.query_one("#rework-save-btn", Button).disabled = False
        finally:
            self._hydrating = False
        self._sync_dirty_bar()

        tbl = self.query_one("#rework-rejections-table", DataTable)
        tbl.clear()
        self._items = []
        for item in prs.get("items") or []:
            rej = item.get("rejection")
            if not isinstance(rej, dict):
                continue
            self._items.append(item)
            sid = int(item["id"])
            pr_lbl = f"PR #{item['pr_number']}" if item.get("pr_number") is not None else f"sub-{sid}"
            summary = str(rej.get("summary") or "-")
            if len(summary) > 80:
                summary = summary[:79] + "…"
            tbl.add_row(
                str(item.get("problem_id") or "-"),
                pr_lbl,
                status_text(str(rej.get("status", "")), tr),
                str(rej.get("category") or "-"),
                summary,
                key=str(sid),
            )
        total = int(prs.get("total", len(self._items)))
        self.query_one("#rework-tracked-heading", Static).update(f"{tr.t('rework.trackedRejections')} ({total})")
        empty_notice = self.query_one("#rework-empty-notice", Static)
        if self._items:
            empty_notice.add_class("hidden")
        else:
            empty_notice.remove_class("hidden")
        self.query_one("#rework-pager", DataTablePager).update_state(
            offset=self._offset, limit=self._limit, total=total
        )
        self._sync_row_buttons()

    def on_select_changed(self, event: Select.Changed) -> None:
        if not self._hydrating:
            self._sync_dirty_bar()

    def on_input_changed(self, event: Input.Changed) -> None:
        if not self._hydrating:
            self._sync_dirty_bar()

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.data_table.id == "rework-rejections-table":
            self._sync_row_buttons()

    def on_data_table_pager_page_changed(self, event: DataTablePager.PageChanged) -> None:
        self._offset = event.offset
        self.refresh_data()

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id == "rework-rejections-table":
            self.app.push_screen(PrDetailDrawer(int(event.row_key.value), on_mutated=self.refresh_data))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        tr = self.tlmc_app.translator
        if bid == "rework-refresh-btn":
            self.refresh_data()
        elif bid == "rework-save-btn":
            self._save_policy()
        elif bid == "rework-discard-btn":
            self._hydrating = True
            try:
                s = self._orig_settings
                self.query_one("#rework-mode-select", Select).value = str(s.get("mode") or "")
                self.query_one("#rework-detect-select", Select).value = str(s.get("detect") or "closed")
                self.query_one("#rework-strategy-select", Select).value = str(s.get("resubmit_strategy") or "new_pr")
                self.query_one("#rework-max-sub-input", Input).value = str(s.get("max_submissions_per_problem", 10))
                self.query_one("#rework-poll-min-input", Input).value = str(s.get("poll_minutes", 10))
            finally:
                self._hydrating = False
            self._sync_dirty_bar()
        elif bid == "rework-row-details-btn":
            item = self._selected_item()
            if item is not None:
                self.app.push_screen(PrDetailDrawer(int(item["id"]), on_mutated=self.refresh_data))
        elif bid == "rework-row-problem-btn":
            item = self._selected_item()
            if item and item.get("problem_id"):
                self.shell.push_view("problem_detail", {"id": str(item["problem_id"])})
        elif bid == "rework-row-limit-btn":
            item = self._selected_item()
            if item and item.get("problem_id"):
                pid = str(item["problem_id"])
                self.app.push_screen(
                    ConfirmModal(
                        title=f"{tr.t('rework.setLimit')}: {pid}",
                        description=tr.t("rework.setLimitDesc"),
                        confirm_label=tr.t("common.save"),
                        input_label=tr.t("rework.fieldMaxSub"),
                        input_placeholder=">= 1 (blank = reset default)",
                    ),
                    callback=lambda res, p=pid: self._on_set_limit_confirm(p, res),
                )
        elif bid == "rework-row-unlock-btn":
            item = self._selected_item()
            if item and item.get("problem_id"):
                pid = str(item["problem_id"])
                self.app.push_screen(
                    ConfirmModal(
                        title=tr.t("problemDetail.unlockConfirmTitle", id=pid),
                        description=tr.t("problemDetail.unlockConfirmDesc"),
                        confirm_label=tr.t("problemDetail.unlockRework"),
                        input_label="New limit (optional)",
                        input_placeholder="Leave blank for +1",
                    ),
                    callback=lambda res, p=pid: self._on_unlock_confirm(p, res),
                )

    def _on_set_limit_confirm(self, problem_id: str, res: ConfirmResult | None) -> None:
        if res is not None and res.confirmed:
            self._do_set_limit(problem_id, res.text)

    @work(exclusive=True)
    async def _do_set_limit(self, problem_id: str, raw_val: str) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        s = raw_val.strip()
        if s == "":
            val: int | None = None
        else:
            try:
                val = int(s)
                if val < 1:
                    raise ValueError("must be >= 1")
            except ValueError as exc:
                self.app.notify(f"Invalid limit: {exc}", severity="error")
                return
        try:
            await client.api_json("PUT", f"problems/{problem_id}/rework/limit", {"max_submissions": val})
            self.app.notify(self.tlmc_app.translator.t("toast.saved"))
            self.refresh_data()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")

    def _on_unlock_confirm(self, problem_id: str, res: ConfirmResult | None) -> None:
        if res is not None and res.confirmed:
            self._do_unlock(problem_id, res.text)

    @work(exclusive=True)
    async def _do_unlock(self, problem_id: str, raw_limit: str) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        payload: dict[str, Any] = {}
        if raw_limit.strip():
            try:
                lim = int(raw_limit.strip())
                if lim < 1:
                    raise ValueError("must be >= 1")
                payload["limit"] = lim
            except ValueError as exc:
                self.app.notify(f"Invalid limit: {exc}", severity="error")
                return
        try:
            await client.api_json("POST", f"problems/{problem_id}/rework/unlock", payload)
            self.app.notify(self.tlmc_app.translator.t("toast.actionOk"))
            self.refresh_data()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")

    @work(exclusive=True)
    async def _save_policy(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        mode_val = self.query_one("#rework-mode-select", Select).value
        detect_val = self.query_one("#rework-detect-select", Select).value
        strat_val = self.query_one("#rework-strategy-select", Select).value
        try:
            max_sub = int(self.query_one("#rework-max-sub-input", Input).value.strip())
            poll_min = int(self.query_one("#rework-poll-min-input", Input).value.strip())
            if max_sub < 1 or poll_min < 1:
                raise ValueError("values must be >= 1")
            patch = {
                "rework.mode": None if mode_val in (Select.BLANK, "") else str(mode_val),
                "rework.detect": str(detect_val),
                "rework.resubmit_strategy": str(strat_val),
                "rework.max_submissions_per_problem": max_sub,
                "rework.poll_minutes": poll_min,
            }
        except ValueError as exc:
            self.app.notify(f"Invalid integer: {exc}", severity="error")
            return
        try:
            await client.api_json("PUT", "config", {"patch": patch})
            self.app.notify(self.tlmc_app.translator.t("toast.saved"))
            self.refresh_data()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
