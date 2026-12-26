"""AppShellScreen: Global Telemetry Bar, Collapsible Sidebar, View History Stack, and Command Palette."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from textual import events, work
from textual.app import ComposeResult
from textual.command import Hit, Hits, Provider
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import Screen
from textual.widget import Widget
from textual.widgets import Button, Footer, Static

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.types import PauseLevel
from tlmc_terminal.ui.modals.confirm import ConfirmModal, ConfirmResult
from tlmc_terminal.ui.modals.help_sheet import HelpSheetModal

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp


@dataclass
class NavEntry:
    route: str
    params: dict[str, Any] = field(default_factory=dict)


PRIMARY_ROUTES: tuple[tuple[str, str, str, str], ...] = (
    ("1", "overview", "nav.overview", "monitor"),
    ("2", "problems", "nav.problems", "monitor"),
    ("3", "tasks", "nav.tasks", "monitor"),
    ("4", "prs", "nav.prs", "monitor"),
    ("5", "context", "nav.context", "monitor"),
    ("6", "activity", "nav.activity", "monitor"),
    ("7", "routing", "nav.routing", "control"),
    ("g", "github", "nav.github", "control"),
    ("8", "rework", "nav.rework", "control"),
    ("9", "system", "nav.system", "control"),
    ("0", "config", "nav.config", "control"),
)


class _PlaceholderView(Vertical):
    """Fallback placeholder before a specific view module is wired in."""

    def __init__(self, route: str) -> None:
        super().__init__(classes="card")
        self._route = route

    def compose(self) -> ComposeResult:
        yield Static(f"View: {self._route}", classes="section-title")


class TlmcCommandProvider(Provider):
    """Ctrl+P Command Palette provider for instant view navigation and operator actions."""

    async def search(self, query: str) -> Hits:
        matcher = self.matcher(query)
        app: TlmcTerminalApp = self.app  # type: ignore[assignment]
        tr = app.translator

        commands: list[tuple[str, str, Callable[[], Any]]] = []
        if isinstance(app.screen, AppShellScreen):
            shell = app.screen
            for key, route, label_key, _ in PRIMARY_ROUTES:
                title = f"[{key}] {tr.t(label_key)}"
                commands.append((title, f"Navigate to {route}", lambda r=route: shell.navigate_primary(r)))
            commands.append(("Refresh all views", "Trigger immediate telemetry & view refresh", shell.action_refresh))
            commands.append(("Toggle Sidebar", "Expand or collapse left navigation sidebar", shell.action_toggle_sidebar))
            commands.append(("Pause: none", "Resume scheduling & workers", lambda: shell.request_pause("none")))
            commands.append(("Pause: drain", "Finish active tasks without claiming new ones", lambda: shell.request_pause("drain")))
            commands.append(("Pause: stop", "Halt scheduling immediately (guarded)", lambda: shell.request_pause("stop")))
            commands.append(("Log out", "Revoke current session and return to AuthGate", shell.action_logout))
        commands.append(("Toggle Language (EN / 中文)", "Switch interface language", app.toggle_locale_and_refresh))
        commands.append(("Cycle Theme (Dark / Light / System)", "Switch color palette", app.cycle_theme))

        for title, help_text, callback in commands:
            score = matcher.match(title)
            if score > 0:
                yield Hit(score, matcher.highlight(title), callback, help=help_text)


def _format_age(ts: float | None) -> str:
    if ts is None:
        return "—"
    sec = max(0, int(time.time() - ts))
    if sec < 60:
        return f"{sec}s"
    if sec < 3600:
        return f"{sec // 60}m"
    return f"{sec // 3600}h"


class AppShellScreen(Screen[None]):
    """Authenticated mission-control shell with persistent telemetry bar, sidebar, and view stack."""

    COMMANDS = {TlmcCommandProvider}

    BINDINGS = [
        ("1", "nav('overview')", "Overview"),
        ("2", "nav('problems')", "Problems"),
        ("3", "nav('tasks')", "Tasks"),
        ("4", "nav('prs')", "PRs"),
        ("5", "nav('context')", "Context"),
        ("6", "nav('activity')", "Activity"),
        ("7", "nav('routing')", "AI & Routing"),
        ("g", "nav('github')", "GitHub"),
        ("8", "nav('rework')", "Rework"),
        ("9", "nav('system')", "System"),
        ("0", "nav('config')", "Config"),
        ("[", "toggle_sidebar", "Sidebar"),
        ("ctrl+b", "toggle_sidebar", "Sidebar"),
        ("r", "refresh", "Refresh"),
        ("f5", "refresh", "Refresh"),
        ("escape", "go_back", "Back"),
        ("?", "show_help", "Help"),
    ]

    def __init__(self) -> None:
        super().__init__(id="app-shell-screen")
        self._history: list[NavEntry] = [NavEntry("overview")]
        self._manual_collapsed: bool | None = None
        self._unsub_telemetry: Callable[[], None] | None = None
        self._current_view: Widget | None = None

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    @property
    def current_entry(self) -> NavEntry:
        return self._history[-1]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        with Horizontal(id="shell-body"):
            with Vertical(id="primary-sidebar"):
                yield Static("Σ TLMC", id="sidebar-brand", classes="section-title")
                yield Static(tr.t("nav.groupMonitor"), classes="nav-group-title")
                for key, route, label_key, group in PRIMARY_ROUTES:
                    if group == "monitor":
                        yield Button(f"{key} {tr.t(label_key)}", id=f"nav-btn-{route}", classes="nav-btn")
                yield Static(tr.t("nav.groupControl"), classes="nav-group-title")
                for key, route, label_key, group in PRIMARY_ROUTES:
                    if group == "control":
                        yield Button(f"{key} {tr.t(label_key)}", id=f"nav-btn-{route}", classes="nav-btn")
                with Vertical(id="sidebar-footer"):
                    with Horizontal(classes="row gap-1"):
                        yield Button("EN/中", id="shell-lang-btn")
                        yield Button(tr.t(f"theme.{self.tlmc_app.settings.theme}"), id="shell-theme-btn")
                    yield Button(tr.t("nav.logout"), id="shell-logout-btn", variant="default", classes="nav-btn")
            with Vertical(id="main-column"):
                with Horizontal(id="telemetry-bar", classes="gap-1"):
                    yield Static(tr.t("nav.overview"), id="telemetry-breadcrumb")
                    yield Static("", id="telemetry-server-chip", classes="muted")
                    yield Static("", id="telemetry-dryrun-pill")
                    yield Button("none", id="pause-btn-none")
                    yield Button("drain", id="pause-btn-drain")
                    yield Button("stop", id="pause-btn-stop")
                    yield Static("● ...", id="telemetry-health-pill")
                    yield Static("", id="telemetry-age-label", classes="muted")
                    yield Button(tr.t("telemetry.autoPollOn"), id="telemetry-autopoll-btn")
                    yield Button(tr.t("telemetry.refresh"), id="telemetry-refresh-btn")
                with Horizontal(id="degraded-banner", classes="hidden gap-1"):
                    yield Static("", id="degraded-banner-text")
                    yield Button(tr.t("common.retry"), id="degraded-retry-btn", variant="warning")
                yield VerticalScroll(id="workspace-host")
        yield Footer()

    def on_mount(self) -> None:
        self._manual_collapsed = self.tlmc_app.settings.sidebar_collapsed
        self._apply_responsive_layout(self.size.width)
        store = self.tlmc_app.telemetry
        if store is not None:
            self._unsub_telemetry = store.subscribe(self._sync_telemetry_bar)
        self.set_interval(10.0, self._poll_status_tick)
        self.set_interval(30.0, self._poll_health_tick)
        self.set_interval(1.0, self._tick_age_label)
        self._sync_telemetry_bar()
        self._mount_current_view()
        self._kick_initial_telemetry()

    def on_unmount(self) -> None:
        if self._unsub_telemetry is not None:
            self._unsub_telemetry()
            self._unsub_telemetry = None

    @work(exclusive=False)
    async def _kick_initial_telemetry(self) -> None:
        if self.tlmc_app.telemetry is not None:
            await self.tlmc_app.telemetry.refresh_all()

    @work(exclusive=False)
    async def _poll_status_tick(self) -> None:
        store = self.tlmc_app.telemetry
        if store is not None and store.auto_poll:
            await store.status_ctrl.reload()

    @work(exclusive=False)
    async def _poll_health_tick(self) -> None:
        store = self.tlmc_app.telemetry
        if store is not None and store.auto_poll:
            await store.health_ctrl.reload()

    def _tick_age_label(self) -> None:
        store = self.tlmc_app.telemetry
        if store is None or not self.is_mounted:
            return
        tr = self.tlmc_app.translator
        self.query_one("#telemetry-age-label", Static).update(
            tr.t("telemetry.updatedAgo", ago=_format_age(store.last_updated_at))
        )

    def on_resize(self, event: events.Resize) -> None:
        self._apply_responsive_layout(event.size.width)

    def _apply_responsive_layout(self, width: int) -> None:
        if not self.is_mounted:
            return
        sidebar = self.query_one("#primary-sidebar", Vertical)
        if width < 90:
            sidebar.add_class("hidden-sidebar")
            sidebar.remove_class("rail-collapsed")
        elif width < 120 or self._manual_collapsed:
            sidebar.remove_class("hidden-sidebar")
            sidebar.add_class("rail-collapsed")
        else:
            sidebar.remove_class("hidden-sidebar")
            sidebar.remove_class("rail-collapsed")

        for split in self.query(".split-65-35"):
            if width < 120:
                split.add_class("split-stacked")
            else:
                split.remove_class("split-stacked")

    def _sync_telemetry_bar(self) -> None:
        if not self.is_mounted:
            return
        tr = self.tlmc_app.translator
        store = self.tlmc_app.telemetry
        prof = self.tlmc_app.active_profile
        server_lbl = prof.label if prof else ""
        if not self.tlmc_app.credential_store.is_persistent:
            server_lbl = f"{server_lbl} [MEM]"
        self.query_one("#telemetry-server-chip", Static).update(server_lbl)

        if store is None:
            return
        st = store.status.data
        dry_pill = self.query_one("#telemetry-dryrun-pill", Static)
        if st is not None:
            if st.get("dry_run", True):
                dry_pill.update(f"[bold #fbbf24]{tr.t('telemetry.dryRun')}[/]")
            else:
                dry_pill.update(f"[bold #34d399]{tr.t('telemetry.liveSubmit')}[/]")
            eff = st.get("effective_pause", "none")
            for lvl in ("none", "drain", "stop"):
                btn = self.query_one(f"#pause-btn-{lvl}", Button)
                if eff == lvl:
                    btn.add_class("active-pill")
                else:
                    btn.remove_class("active-pill")
            ready_cnt = int((st.get("tasks") or {}).get("READY_TO_SUBMIT", 0))
            tasks_btn = self.query_one("#nav-btn-tasks", Button)
            base_lbl = f"3 {tr.t('nav.tasks')}"
            tasks_btn.label = f"{base_lbl} [{ready_cnt}]" if ready_cnt > 0 else base_lbl

        hl = store.health.data
        h_pill = self.query_one("#telemetry-health-pill", Static)
        if hl is not None:
            pg_ok = (hl.get("postgres") or {}).get("ok", True)
            rd_ok = (hl.get("redis") or {}).get("ok", True)
            ok = hl.get("status") == "ok" and pg_ok and rd_ok
            if ok:
                h_pill.update(f"[bold #34d399]● {tr.t('telemetry.healthOk')}[/]")
            else:
                h_pill.update(f"[bold #f87171]● {tr.t('telemetry.healthDegraded')}[/]")

        self.query_one("#telemetry-autopoll-btn", Button).label = (
            tr.t("telemetry.autoPollOn") if store.auto_poll else tr.t("telemetry.autoPollOff")
        )
        self._tick_age_label()

        banner = self.query_one("#degraded-banner", Horizontal)
        if store.is_degraded:
            err = store.status.error if store.status.is_stale_error else store.health.error
            detail = f"{err.status} {err.detail or err.code}".strip() if err else "unreachable"
            self.query_one("#degraded-banner-text", Static).update(
                tr.t("telemetry.degradedBanner", detail=detail, ago=_format_age(store.last_updated_at))
            )
            banner.remove_class("hidden")
        else:
            banner.add_class("hidden")

    def _build_view(self, entry: NavEntry) -> Widget:
        route = entry.route
        params = entry.params
        if route == "overview":
            from tlmc_terminal.ui.views.overview import OverviewView

            return OverviewView()
        if route == "problems":
            from tlmc_terminal.ui.views.problems import ProblemsView

            return ProblemsView(initial_state=params)
        if route == "problem_detail":
            from tlmc_terminal.ui.views.problem_detail import ProblemDetailView

            return ProblemDetailView(problem_id=str(params["id"]))
        if route == "tasks":
            from tlmc_terminal.ui.views.tasks import TasksView

            return TasksView(initial_state=params)
        if route == "task_detail":
            from tlmc_terminal.ui.views.task_detail import TaskDetailView

            return TaskDetailView(
                task_id=str(params["id"]),
                initial_tab=str(params.get("tab", "pipeline")),
                initial_round=params.get("round"),
                initial_run_id=params.get("run_id"),
                highlight_step_idx=params.get("step_idx"),
            )
        if route == "prs":
            from tlmc_terminal.ui.views.prs import PullRequestsView

            return PullRequestsView(initial_state=params)
        if route == "context":
            from tlmc_terminal.ui.views.context import ContextView

            return ContextView(initial_state=params)
        if route == "activity":
            from tlmc_terminal.ui.views.activity import ActivityView

            return ActivityView(initial_state=params)
        if route in ("routing", "accounts"):
            from tlmc_terminal.ui.views.routing import RoutingView

            init_params = dict(params)
            if route == "accounts" and "tab" not in init_params:
                init_params["tab"] = "accounts"
            return RoutingView(initial_state=init_params)
        if route == "github":
            from tlmc_terminal.ui.views.github import GitHubView

            return GitHubView()
        if route == "rework":
            from tlmc_terminal.ui.views.rework import ReworkView

            return ReworkView()
        if route == "system":
            from tlmc_terminal.ui.views.system import SystemView

            return SystemView()
        if route == "config":
            from tlmc_terminal.ui.views.config import ConfigView

            return ConfigView()
        return _PlaceholderView(route)

    def _mount_current_view(self) -> None:
        entry = self.current_entry
        tr = self.tlmc_app.translator
        crumb = entry.route
        if entry.route == "problem_detail":
            crumb = f"{tr.t('nav.problems')} / {entry.params.get('id', '')}"
        elif entry.route == "task_detail":
            crumb = f"{tr.t('nav.tasks')} / {str(entry.params.get('id', ''))[:8]}"
        else:
            for _, r, label_key, _ in PRIMARY_ROUTES:
                if r == entry.route:
                    crumb = tr.t(label_key)
                    break
        self.query_one("#telemetry-breadcrumb", Static).update(crumb)

        active_primary = entry.route
        if active_primary == "problem_detail":
            active_primary = "problems"
        elif active_primary == "task_detail":
            active_primary = "tasks"
        elif active_primary == "accounts":
            active_primary = "routing"
        for _, r, _, _ in PRIMARY_ROUTES:
            btn = self.query_one(f"#nav-btn-{r}", Button)
            if r == active_primary:
                btn.add_class("nav-btn-active")
            else:
                btn.remove_class("nav-btn-active")

        self._swap_workspace_view(entry)

    @work(exclusive=True, group="workspace_swap")
    async def _swap_workspace_view(self, entry: NavEntry) -> None:
        if not self.is_mounted:
            return
        host = self.query_one("#workspace-host", VerticalScroll)
        await host.remove_children()
        try:
            view = self._build_view(entry)
        except ImportError:
            view = _PlaceholderView(entry.route)
        self._current_view = view
        await host.mount(view)

    def _snapshot_current_view_state(self) -> None:
        if self._current_view is not None and hasattr(self._current_view, "export_state"):
            try:
                self._history[-1].params = self._current_view.export_state()  # type: ignore[attr-defined]
            except Exception:
                pass

    def navigate_primary(self, route: str, params: dict[str, Any] | None = None) -> None:
        self._snapshot_current_view_state()
        self._history = [NavEntry(route, dict(params or {}))]
        self._mount_current_view()

    def push_view(self, route: str, params: dict[str, Any] | None = None) -> None:
        self._snapshot_current_view_state()
        self._history.append(NavEntry(route, dict(params or {})))
        self._mount_current_view()

    def action_go_back(self) -> None:
        if len(self._history) > 1:
            self._history.pop()
            self._mount_current_view()

    def action_nav(self, route: str) -> None:
        self.navigate_primary(route)

    def action_toggle_sidebar(self) -> None:
        self._manual_collapsed = not bool(self._manual_collapsed)
        self.tlmc_app.settings.sidebar_collapsed = self._manual_collapsed
        self.tlmc_app.config_store.save_settings(self.tlmc_app.settings)
        self._apply_responsive_layout(self.size.width)

    def action_show_help(self) -> None:
        self.app.push_screen(HelpSheetModal())

    def action_refresh(self) -> None:
        self._kick_initial_telemetry()
        if self._current_view is not None and hasattr(self._current_view, "refresh_data"):
            self._current_view.refresh_data()  # type: ignore[attr-defined]

    def action_logout(self) -> None:
        self._do_logout()

    @work(exclusive=True)
    async def _do_logout(self) -> None:
        await self.tlmc_app.logout_and_return_to_gate()

    def request_pause(self, level: PauseLevel) -> None:
        if level == "stop":
            tr = self.tlmc_app.translator
            self.app.push_screen(
                ConfirmModal(
                    title=tr.t("telemetry.stopConfirmTitle"),
                    description=tr.t("telemetry.stopConfirmDesc"),
                    confirm_label="STOP",
                    destructive=True,
                ),
                callback=self._on_stop_confirmed,
            )
        else:
            self._apply_pause(level)

    def _on_stop_confirmed(self, result: ConfirmResult | None) -> None:
        if result is not None and result.confirmed:
            self._apply_pause("stop")

    @work(exclusive=True)
    async def _apply_pause(self, level: PauseLevel) -> None:
        store = self.tlmc_app.telemetry
        if store is None:
            return
        try:
            await store.set_pause(level)
            self.app.notify(f"Pause set to {level}.")
        except ApiError as exc:
            self.app.notify(f"Failed to set pause: {exc.detail or exc.code}", severity="error")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid.startswith("nav-btn-"):
            self.navigate_primary(bid.removeprefix("nav-btn-"))
        elif bid == "pause-btn-none":
            self.request_pause("none")
        elif bid == "pause-btn-drain":
            self.request_pause("drain")
        elif bid == "pause-btn-stop":
            self.request_pause("stop")
        elif bid in ("telemetry-refresh-btn", "degraded-retry-btn"):
            self.action_refresh()
        elif bid == "telemetry-autopoll-btn":
            store = self.tlmc_app.telemetry
            if store is not None:
                store.auto_poll = not store.auto_poll
                self.tlmc_app.settings.auto_poll = store.auto_poll
                self.tlmc_app.config_store.save_settings(self.tlmc_app.settings)
                self._sync_telemetry_bar()
        elif bid == "shell-lang-btn":
            self.tlmc_app.toggle_locale_and_refresh()
        elif bid == "shell-theme-btn":
            self.tlmc_app.cycle_theme()
            event.button.label = self.tlmc_app.translator.t(f"theme.{self.tlmc_app.settings.theme}")
        elif bid == "shell-logout-btn":
            self.action_logout()
