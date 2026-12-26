"""GitHubView: dedicated GitHub PAT & fork pool management screen ([g])."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Static

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.ui.modals.confirm import ConfirmModal, ConfirmResult
from tlmc_terminal.ui.modals.github_modal import GitHubAccountModal
from tlmc_terminal.ui.widgets.status_badge import status_text
from tlmc_terminal.utils.formatting import format_reset_countdown

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp
    from tlmc_terminal.ui.shell import AppShellScreen


class GitHubView(Vertical):
    """GitHub PAT pool view showing upstream_repo and CRUD + PAT test actions."""

    def __init__(self) -> None:
        super().__init__(id="github-view")
        self._upstream_repo: str = ""
        self._items: list[dict[str, Any]] = []

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    @property
    def shell(self) -> AppShellScreen:
        return self.screen  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        with Horizontal(classes="row gap-1"):
            yield Static(tr.t("github.title"), classes="section-title")
            yield Button(tr.t("telemetry.refresh"), id="gh-refresh-btn")
        yield Static(tr.t("github.subtitle"), classes="muted")
        with Horizontal(classes="card row gap-1"):
            yield Static("", id="github-upstream-banner")
            yield Button(tr.t("github.editUpstreamInConfig"), id="gh-open-config-btn")
        with Horizontal(classes="row gap-1"):
            yield Button(tr.t("github.addAccount"), id="gh-add-btn", variant="primary")
            yield Button(tr.t("github.editAccount"), id="gh-edit-btn")
            yield Button(tr.t("github.testPat"), id="gh-test-btn")
            yield Button(tr.t("github.enable"), id="gh-enable-btn")
            yield Button(tr.t("github.disable"), id="gh-disable-btn")
            yield Button(tr.t("github.remove"), id="gh-remove-btn", variant="error")
        yield DataTable(id="github-accounts-table", cursor_type="row")
        yield Static(tr.t("github.empty"), id="github-empty-notice", classes="muted hidden")

    def on_mount(self) -> None:
        tr = self.tlmc_app.translator
        self.query_one("#github-accounts-table", DataTable).add_columns(
            tr.t("col.name"), tr.t("col.githubId"), tr.t("col.forkRepo"), tr.t("col.sync"),
            tr.t("col.submit"), tr.t("col.rateLimit"), tr.t("col.status"),
        )
        self.refresh_data()

    def refresh_data(self) -> None:
        self._load_github_accounts()

    @work(exclusive=True)
    async def _load_github_accounts(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            resp = await client.api_json("GET", "github-accounts")
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
            return
        tr = self.tlmc_app.translator
        self._upstream_repo = str(resp.get("upstream_repo") or "-") if isinstance(resp, dict) else "-"
        self._items = list(resp.get("items") or []) if isinstance(resp, dict) else []
        self.query_one("#github-upstream-banner", Static).update(
            f"{tr.t('github.upstreamRepo')}: [bold]{self._upstream_repo}[/]"
        )
        tbl = self.query_one("#github-accounts-table", DataTable)
        tbl.clear()
        for item in self._items:
            name = str(item.get("name", ""))
            rem = item.get("rate_limit_remaining")
            lim = item.get("rate_limit_limit")
            cd = format_reset_countdown(item.get("rate_limit_reset_at"))
            if rem is not None and lim is not None:
                rate_str = f"{rem}/{lim}" + (f" ({cd})" if cd else "")
            else:
                rate_str = "-"
            tbl.add_row(
                name,
                str(item.get("github_id") or "-"),
                str(item.get("fork_repo") or "-"),
                "yes" if item.get("can_sync") else "no",
                "yes" if item.get("can_submit") else "no",
                rate_str,
                status_text(str(item.get("status", "")), tr, show_raw_in_zh=True),
                key=name,
            )
        empty_notice = self.query_one("#github-empty-notice", Static)
        if self._items:
            empty_notice.add_class("hidden")
        else:
            empty_notice.remove_class("hidden")
        self._sync_action_buttons()

    def _sync_action_buttons(self) -> None:
        item = self._selected_item()
        st = str(item.get("status") or "") if item else ""
        self.query_one("#gh-enable-btn", Button).disabled = item is None or st == "active"
        self.query_one("#gh-disable-btn", Button).disabled = item is None or st == "disabled"

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.data_table.id == "github-accounts-table":
            self._sync_action_buttons()

    def _selected_item(self) -> dict[str, Any] | None:
        tbl = self.query_one("#github-accounts-table", DataTable)
        if tbl.row_count == 0 or tbl.cursor_row < 0 or tbl.cursor_row >= len(self._items):
            return None
        return self._items[tbl.cursor_row]

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.data_table.id == "github-accounts-table":
            item = self._selected_item()
            if item is not None:
                self.app.push_screen(GitHubAccountModal(account=item, on_saved=self.refresh_data))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "gh-refresh-btn":
            self.refresh_data()
            return
        if bid == "gh-open-config-btn":
            self.shell.navigate_primary("config")
            return
        if bid == "gh-add-btn":
            self.app.push_screen(GitHubAccountModal(on_saved=self.refresh_data))
            return
        item = self._selected_item()
        if item is None:
            self.app.notify("Select a GitHub account first.", severity="warning")
            return
        name = str(item["name"])
        if bid == "gh-edit-btn":
            self.app.push_screen(GitHubAccountModal(account=item, on_saved=self.refresh_data))
        elif bid == "gh-test-btn":
            self._test_pat(name)
        elif bid == "gh-enable-btn":
            self._post_action(name, "enable")
        elif bid == "gh-disable-btn":
            self._post_action(name, "disable")
        elif bid == "gh-remove-btn":
            self.app.push_screen(
                ConfirmModal(
                    title=f"Remove GitHub account {name}?",
                    description="Removes this PAT from the GitHub credential pool.",
                    confirm_label=self.tlmc_app.translator.t("github.remove"),
                    destructive=True,
                ),
                callback=lambda res, n=name: self._on_remove_confirm(res, n),
            )

    @work(exclusive=True)
    async def _test_pat(self, name: str) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            res = await client.api_json("POST", "github-accounts/test", {"name": name})
            ok = bool(res.get("ok"))
            rem = res.get("rate_limit_remaining")
            lim = res.get("rate_limit_limit")
            rate_str = f" ({rem}/{lim})" if rem is not None and lim is not None else ""
            msg = str(res.get("message") or res.get("detail") or res.get("error") or "")
            warnings: list[str] = []
            if res.get("github_id_matches") is False:
                warnings.append(f"login mismatch (@{res.get('login') or 'unknown'})")
            if res.get("fork_accessible") is False:
                warnings.append("fork repo not accessible")
            if ok and not warnings:
                self.app.notify(f"PAT {name}: {msg or 'OK'}{rate_str}")
            elif ok and warnings:
                self.app.notify(
                    f"PAT {name} warning: {'; '.join(warnings)}{rate_str}",
                    severity="warning",
                )
            else:
                self.app.notify(f"PAT {name} failed: {msg or 'invalid'}", severity="error")
            self.refresh_data()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")

    @work(exclusive=True)
    async def _post_action(self, name: str, action: str) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            await client.api_json("POST", f"github-accounts/{quote(name, safe='')}/{action}", {})
            self.app.notify(self.tlmc_app.translator.t("toast.actionOk"))
            self.refresh_data()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")

    def _on_remove_confirm(self, res: ConfirmResult | None, name: str) -> None:
        if res is not None and res.confirmed:
            self._remove_account(name)

    @work(exclusive=True)
    async def _remove_account(self, name: str) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            await client.api_json("DELETE", f"github-accounts/{quote(name, safe='')}", {"force": False})
            self.app.notify(self.tlmc_app.translator.t("toast.actionOk"))
            self.refresh_data()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
