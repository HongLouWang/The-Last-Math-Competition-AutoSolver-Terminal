"""GitHubAccountModal: create, edit, and test GitHub PAT & fork accounts."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Label, Static, Switch

from tlmc_terminal.api.client import ApiError

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp


class GitHubAccountModal(ModalScreen[None]):
    """Modal for POST /api/v1/github-accounts, PUT /api/v1/github-accounts/:name, and POST /api/v1/github-accounts/test."""

    BINDINGS = [("escape", "dismiss", "Cancel")]

    def __init__(
        self,
        *,
        account: dict[str, Any] | None = None,
        on_saved: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(id="github-account-modal")
        self._account = account
        self._on_saved = on_saved
        self._is_edit = account is not None

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        a = self._account or {}
        title = (
            f"{tr.t('github.editAccount')}: {a.get('name') or ''}"
            if self._is_edit
            else tr.t("github.addAccount")
        )
        with Vertical(classes="modal-card"):
            yield Static(title, classes="section-title")
            yield Label(tr.t("github.accountName"))
            yield Input(
                value=str(a.get("name") or ""),
                placeholder="e.g. gh-submit-1",
                id="gh-name-input",
                disabled=self._is_edit,
            )
            yield Label(tr.t("github.githubId"))
            yield Input(value=str(a.get("github_id") or ""), placeholder="e.g. alice", id="gh-id-input")
            yield Label(tr.t("github.forkRepo"))
            yield Input(
                value=str(a.get("fork_repo") or ""),
                placeholder="e.g. alice/The-Last-Math-Competition",
                id="gh-fork-input",
            )
            yield Label(tr.t("github.pat"))
            yield Input(
                value="",
                password=True,
                placeholder="Leave blank to keep existing" if self._is_edit else "ghp_... or github_pat_...",
                id="gh-token-input",
            )
            with Horizontal(classes="row gap-1"):
                yield Label(tr.t("github.canSync"))
                yield Switch(value=bool(a.get("can_sync", True)), id="gh-can-sync-switch")
                yield Label(tr.t("github.canSubmit"))
                yield Switch(value=bool(a.get("can_submit", False)), id="gh-can-submit-switch")
            with Horizontal(classes="row gap-1"):
                yield Label(tr.t("routing.priority"))
                yield Input(value=str(a.get("priority", 100)), id="gh-priority-input")
                yield Label(tr.t("routing.maxConcurrent"))
                yield Input(value=str(a.get("max_concurrent", 8)), id="gh-max-concurrent-input")
                yield Label(tr.t("github.minRemainingRatio"))
                yield Input(value=str(a.get("min_remaining_ratio", 0.05)), id="gh-min-ratio-input")
            yield Static("", id="gh-modal-error", classes="card-err hidden", markup=False)
            yield Static("", id="gh-modal-test-status", classes="muted", markup=False)
            with Horizontal(classes="row gap-1"):
                yield Button(tr.t("common.cancel"), id="gh-cancel-btn")
                yield Button(tr.t("github.testPat"), id="gh-modal-test-btn", disabled=not self._is_edit)
                yield Button(tr.t("common.save"), id="gh-save-btn", variant="primary")

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "gh-token-input" and not self._is_edit:
            self.query_one("#gh-modal-test-btn", Button).disabled = not bool(event.value.strip())

    def _set_error(self, msg: str) -> None:
        err = self.query_one("#gh-modal-error", Static)
        if msg:
            err.update(msg)
            err.remove_class("hidden")
        else:
            err.update("")
            err.add_class("hidden")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "gh-cancel-btn":
            self.dismiss(None)
        elif bid == "gh-modal-test-btn":
            self._test_pat()
        elif bid == "gh-save-btn":
            self._submit()

    @work(exclusive=True)
    async def _test_pat(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        token = self.query_one("#gh-token-input", Input).value.strip()
        github_id = self.query_one("#gh-id-input", Input).value.strip() or None
        fork_repo = self.query_one("#gh-fork-input", Input).value.strip() or None
        payload: dict[str, Any] = {}
        if self._is_edit and self._account is not None:
            payload["name"] = str(self._account["name"])
        if token:
            payload["token"] = token
        if github_id:
            payload["github_id"] = github_id
        if fork_repo:
            payload["fork_repo"] = fork_repo

        st = self.query_one("#gh-modal-test-status", Static)
        st.update("Testing PAT...")
        try:
            res = await client.api_json("POST", "github-accounts/test", payload)
            ok = bool(res.get("ok"))
            rem = res.get("rate_limit_remaining")
            lim = res.get("rate_limit_limit")
            rate_info = f" ({rem}/{lim})" if rem is not None and lim is not None else ""
            warnings: list[str] = []
            if res.get("github_id_matches") is False:
                login = res.get("login") or "unknown"
                warnings.append(f"login mismatch (@{login})")
            if res.get("fork_accessible") is False:
                warnings.append("fork repo not accessible")
            detail = str(res.get("message") or res.get("detail") or res.get("error") or ("OK" if ok else "Failed"))
            if warnings:
                warn_txt = "; ".join(warnings)
                st.update(f"⚠ {detail}{rate_info} — {warn_txt}")
            else:
                st.update(f"{'✔' if ok else '✖'} {detail}{rate_info}")
        except ApiError as exc:
            st.update(f"✖ {exc.code}: {exc.detail}")

    @work(exclusive=True)
    async def _submit(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        tr = self.tlmc_app.translator
        name = self.query_one("#gh-name-input", Input).value.strip()
        github_id = self.query_one("#gh-id-input", Input).value.strip()
        fork_repo = self.query_one("#gh-fork-input", Input).value.strip() or None
        token = self.query_one("#gh-token-input", Input).value.strip()
        can_sync = self.query_one("#gh-can-sync-switch", Switch).value
        can_submit = self.query_one("#gh-can-submit-switch", Switch).value

        if not name or not github_id:
            self._set_error("Account Name and GitHub ID are required.")
            self.app.notify("Account Name and GitHub ID are required.", severity="error")
            return
        if can_submit and not fork_repo:
            self._set_error(tr.t("github.forkRequiredErr"))
            self.app.notify(tr.t("github.forkRequiredErr"), severity="error")
            return
        try:
            priority = int(self.query_one("#gh-priority-input", Input).value.strip() or "100")
            max_concurrent = int(self.query_one("#gh-max-concurrent-input", Input).value.strip() or "8")
            min_remaining_ratio = float(self.query_one("#gh-min-ratio-input", Input).value.strip() or "0.05")
            if priority < 0 or max_concurrent < 1 or not (0.0 <= min_remaining_ratio <= 1.0):
                raise ValueError("priority >= 0, max_concurrent >= 1, 0 <= min_remaining_ratio <= 1")
        except ValueError as exc:
            self._set_error(f"Invalid numeric field: {exc}")
            self.app.notify(f"Invalid numeric field: {exc}", severity="error")
            return
        self._set_error("")

        try:
            if self._is_edit:
                payload: dict[str, Any] = {
                    "github_id": github_id,
                    "fork_repo": fork_repo,
                    "can_sync": can_sync,
                    "can_submit": can_submit,
                    "priority": priority,
                    "max_concurrent": max_concurrent,
                    "min_remaining_ratio": min_remaining_ratio,
                }
                if token:
                    payload["token"] = token
                await client.api_json("PUT", f"github-accounts/{quote(name, safe='')}", payload)
            else:
                if not token:
                    self.app.notify("Personal Access Token (PAT) is required.", severity="error")
                    return
                payload = {
                    "name": name,
                    "github_id": github_id,
                    "fork_repo": fork_repo,
                    "token": token,
                    "can_sync": can_sync,
                    "can_submit": can_submit,
                    "priority": priority,
                    "max_concurrent": max_concurrent,
                    "min_remaining_ratio": min_remaining_ratio,
                    "overwrite": False,
                }
                await client.api_json("POST", "github-accounts", payload)
            self.app.notify(tr.t("toast.saved"))
            if self._on_saved is not None:
                self._on_saved()
            self.dismiss(None)
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
