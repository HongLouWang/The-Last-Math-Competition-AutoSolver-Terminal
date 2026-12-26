"""Embedded Dark Carbon & Light Academic Paper Textual themes and TCSS (PyInstaller-safe)."""

from __future__ import annotations

from textual.theme import Theme

TLMC_DARK_THEME = Theme(
    name="tlmc-dark",
    primary="#0ea5e9",
    secondary="#3f3f46",
    accent="#10b981",
    foreground="#fafafa",
    background="#09090b",
    surface="#121215",
    panel="#0c0c0f",
    success="#34d399",
    warning="#fbbf24",
    error="#f87171",
    dark=True,
)

TLMC_LIGHT_THEME = Theme(
    name="tlmc-light",
    primary="#0284c7",
    secondary="#d4d4d8",
    accent="#059669",
    foreground="#09090b",
    background="#fafafa",
    surface="#ffffff",
    panel="#f4f4f5",
    success="#065f46",
    warning="#92400e",
    error="#991b1b",
    dark=False,
)

APP_TCSS = """
Screen {
    background: $background;
    color: $foreground;
}

.hidden {
    display: none;
}

.card {
    background: $surface;
    border: solid $secondary;
    padding: 1 2;
    margin-bottom: 1;
    height: auto;
}

.card-warn {
    background: $surface;
    border: solid $warning;
    padding: 1 2;
    margin-bottom: 1;
    height: auto;
}

.card-ready {
    background: $surface;
    border: solid $success;
    padding: 1 2;
    margin-bottom: 1;
    height: auto;
}

.card-err {
    background: $surface;
    border: solid $error;
    padding: 1 2;
    margin-bottom: 1;
    height: auto;
}

.section-title {
    text-style: bold;
    color: $foreground;
    margin-bottom: 1;
}

.muted {
    color: $text-muted;
}

.row {
    height: auto;
    align-vertical: middle;
}

.row > Static {
    width: auto;
}

.row > Input,
.row > Select {
    width: 1fr;
}

.row > Button {
    min-width: 8;
    width: auto;
}

.gap-1 > * {
    margin-right: 1;
}

.pill-btn {
    min-width: 8;
    height: 3;
    margin-right: 1;
}

.active-pill {
    background: $primary;
    color: $background;
    text-style: bold;
}

.dirty-field {
    border-left: thick $warning;
    padding-left: 1;
}

/* AuthGateScreen */
#auth-topbar {
    dock: top;
    height: 3;
    align-horizontal: right;
    padding: 0 2;
}

#auth-center {
    width: 100%;
    height: 1fr;
    align: center middle;
}

#auth-card {
    width: 68;
    max-width: 94%;
    height: auto;
    background: $surface;
    border: round $secondary;
    padding: 1 2;
}

#auth-title {
    text-style: bold;
    color: $foreground;
}

#auth-error-banner {
    color: $error;
    border: solid $error;
    padding: 0 1;
    margin: 1 0;
    height: auto;
}

#auth-footer {
    border-top: solid $secondary;
    padding-top: 1;
    margin-top: 1;
    height: auto;
}

/* AppShellScreen */
#shell-body {
    height: 1fr;
    width: 100%;
}

#primary-sidebar {
    width: 26;
    height: 100%;
    background: $panel;
    border-right: solid $secondary;
    padding: 1 1;
}

#primary-sidebar.rail-collapsed {
    width: 9;
    padding: 1 0;
}

#primary-sidebar.hidden-sidebar {
    display: none;
}

.nav-group-title {
    color: $text-muted;
    text-style: bold;
    margin-top: 1;
    padding: 0 1;
}

.nav-btn {
    width: 100%;
    height: 3;
    content-align: left middle;
    margin-bottom: 0;
}

.nav-btn-active {
    background: $primary 25%;
    color: $foreground;
    text-style: bold;
}

#sidebar-footer {
    dock: bottom;
    height: auto;
    border-top: solid $secondary;
    padding-top: 1;
}

#main-column {
    width: 1fr;
    height: 100%;
}

#telemetry-bar {
    height: 3;
    background: $surface;
    border-bottom: solid $secondary;
    padding: 0 1;
    align-vertical: middle;
}

#telemetry-bar Button {
    min-width: 6;
    width: auto;
    padding: 0 1;
    height: 3;
}

#telemetry-bar Static {
    width: auto;
    padding: 0 1;
}

#telemetry-breadcrumb {
    width: 1fr;
    min-width: 12;
    text-style: bold;
    content-align: left middle;
}

#degraded-banner {
    height: auto;
    background: $warning 20%;
    color: $warning;
    border-bottom: solid $warning;
    padding: 0 2;
    align-vertical: middle;
}

#workspace-host {
    width: 1fr;
    height: 1fr;
    padding: 1 2;
    overflow-y: auto;
}

#workspace-host > * {
    height: auto;
}

#routing-tabs, #routing-tabs ContentSwitcher, #routing-tabs TabPane {
    height: auto;
}

#routing-view DataTable {
    height: auto;
    max-height: 16;
}

/* Modals & Right-Docked Drawers */
ConfirmModal, TlsTrustModal, ProviderCreateEditModal, ModelPricingModal, AccountFormModal, ProfileEditModal, RoleRouteEditModal, GitHubAccountModal, PinTaskModal, StringListModal, HelpSheetModal, RoutingExportModal, RoutingImportModal, TextDetailModal {
    align: center middle;
    background: $background 70%;
}

#routing-export-preview, #routing-import-textarea {
    height: 12;
    margin-bottom: 1;
}

#prof-accounts-select {
    height: 7;
    margin-bottom: 1;
}

#pause-status-banner {
    height: auto;
    padding: 0 2;
    align-vertical: middle;
}

#pause-status-banner.pause-stop-banner {
    background: $error 22%;
    color: $error;
    border-bottom: solid $error;
}

#pause-status-banner.pause-drain-banner {
    background: $warning 20%;
    color: $warning;
    border-bottom: solid $warning;
}

.modal-card {
    width: 72;
    max-width: 92%;
    max-height: 88%;
    background: $surface;
    border: round $primary;
    padding: 1 2;
    overflow-y: auto;
}

PrDetailDrawer, AccountDetailDrawer, AgentRunTraceDrawer {
    align: right top;
    background: $background 65%;
}

.drawer-card {
    width: 78;
    max-width: 94%;
    height: 100%;
    background: $surface;
    border-left: thick $primary;
    padding: 1 2;
    overflow-y: auto;
}

/* Split Layouts */
.split-65-35 {
    layout: horizontal;
    height: auto;
}

.split-left-65 {
    width: 65%;
    padding-right: 1;
    height: auto;
}

.split-right-35 {
    width: 35%;
    padding-left: 1;
    height: auto;
}

.split-stacked {
    layout: vertical;
    height: auto;
}

.split-stacked > .split-left-65,
.split-stacked > .split-right-35 {
    width: 100%;
    padding: 0;
}

.kpi-grid {
    layout: horizontal;
    height: auto;
    margin-bottom: 1;
}

.kpi-card {
    width: 1fr;
    height: auto;
    background: $surface;
    border: solid $secondary;
    padding: 1 1;
    margin-right: 1;
}

.kpi-value {
    text-style: bold;
    color: $foreground;
}

#unsaved-changes-bar {
    dock: bottom;
    height: 3;
    background: $warning 20%;
    border-top: solid $warning;
    padding: 0 2;
    align-vertical: middle;
}
"""
