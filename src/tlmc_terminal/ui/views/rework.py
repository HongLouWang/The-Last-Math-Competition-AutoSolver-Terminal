"""ReworkView: rejection KPI strip, Rework policy form (PUT /api/v1/config), and tracked rejections."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Input, Label, Select, Static, Switch

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.ui.drawers.pr_detail import PrDetailDrawer
from tlmc_terminal.ui.widgets.status_badge import status_text

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp


class ReworkView(Vertical):
    """PR Rework policy and rejected-PR triage center."""

    def __init__(self) -> None:
        super().__init__(id="rework-view")

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        yield Static(tr.t("rework.title"), classes="section-title")
        yield Horizontal(id="rework-kpi-strip", classes="kpi-grid")
        with Vertical(classes="card"):
            yield Static(tr.t("rework.policyTitle"), classes="section-title")
            with Horizontal(classes="row gap-1"):
                yield Label("Enabled")
                yield Switch(value=False, id="rework-enabled-switch")
            yield Label("Approval Mode (rework.mode)")
            yield Select([("inherit (null)", ""), ("auto", "auto"), ("manual", "manual")], value="", id="rework-mode-select")
            yield Label("Rejection Detection (rework.detect)")
            yield Select([("closed", "closed"), ("changes_requested", "changes_requested"), ("both", "both")], value="both", id="rework-detect-select")
            yield Label("Resubmit Strategy (rework.resubmit_strategy)")
            yield Select([("new_pr", "new_pr"), ("update_or_new", "update_or_new"), ("reopen", "reopen")], value="new_pr", id="rework-strategy-select")
            with Horizontal(classes="row gap-1"):
                yield Label("Max Submissions")
                yield Input(value="3", id="rework-max-sub-input")
                yield Label("Poll (min)")
                yield Input(value="15", id="rework-poll-min-input")
            yield Button(tr.t("rework.savePolicy"), id="rework-save-btn", variant="primary")

        with Vertical(classes="card"):
            yield Static(tr.t("rework.trackedRejections"), classes="section-title")
            yield DataTable(id="rework-rejections-table", cursor_type="row")

    def on_mount(self) -> None:
        self.query_one("#rework-rejections-table", DataTable).add_columns(
            "Problem", "PR", "Status", "Category", "Summary"
        )
        self.refresh_data()

    def refresh_data(self) -> None:
        self._load_rework()

    @work(exclusive=True)
    async def _load_rework(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            rw = await client.api_json("GET", "rework/settings")
            prs = await client.api_json("GET", "prs?limit=50")
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
            return

        kpi = self.query_one("#rework-kpi-strip", Horizontal)
        await kpi.remove_children()
        for k, v in (rw.get("rejections") or {}).items():
            await kpi.mount(Vertical(Static(str(k), classes="muted"), Static(str(v), classes="kpi-value"), classes="kpi-card"))

        s = rw.get("settings") or {}
        self.query_one("#rework-enabled-switch", Switch).value = bool(s.get("enabled", False))
        self.query_one("#rework-mode-select", Select).value = str(s.get("mode") or "")
        self.query_one("#rework-detect-select", Select).value = str(s.get("detect") or "both")
        self.query_one("#rework-strategy-select", Select).value = str(s.get("resubmit_strategy") or "new_pr")
        self.query_one("#rework-max-sub-input", Input).value = str(s.get("max_submissions_per_problem", 3))
        self.query_one("#rework-poll-min-input", Input).value = str(s.get("poll_minutes", 15))

        tbl = self.query_one("#rework-rejections-table", DataTable)
        tbl.clear()
        tr = self.tlmc_app.translator
        for item in prs.get("items") or []:
            rej = item.get("rejection")
            if not isinstance(rej, dict):
                continue
            sid = int(item["id"])
            pr_lbl = f"PR #{item['pr_number']}" if item.get("pr_number") is not None else f"sub-{sid}"
            tbl.add_row(
                str(item.get("problem_id") or "-"),
                pr_lbl,
                status_text(str(rej.get("status", "")), tr),
                str(rej.get("category") or "-"),
                str(rej.get("summary") or "-")[:60],
                key=str(sid),
            )

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id == "rework-rejections-table":
            self.app.push_screen(PrDetailDrawer(int(event.row_key.value), on_mutated=self.refresh_data))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "rework-save-btn":
            self._save_policy()

    @work(exclusive=True)
    async def _save_policy(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        mode_val = self.query_one("#rework-mode-select", Select).value
        detect_val = self.query_one("#rework-detect-select", Select).value
        strat_val = self.query_one("#rework-strategy-select", Select).value
        try:
            patch = {
                "rework.enabled": self.query_one("#rework-enabled-switch", Switch).value,
                "rework.mode": None if mode_val in (Select.BLANK, "") else str(mode_val),
                "rework.detect": str(detect_val),
                "rework.resubmit_strategy": str(strat_val),
                "rework.max_submissions_per_problem": int(self.query_one("#rework-max-sub-input", Input).value.strip()),
                "rework.poll_minutes": int(self.query_one("#rework-poll-min-input", Input).value.strip()),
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
