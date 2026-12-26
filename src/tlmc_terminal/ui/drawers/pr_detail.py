"""Shared right-docked 4-section PrDetailDrawer (GET /api/v1/prs/:id)."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from rich.markdown import Markdown
from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Static

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.ui.modals.confirm import ConfirmModal, ConfirmResult
from tlmc_terminal.ui.widgets.status_badge import status_text
from tlmc_terminal.utils.formatting import format_utc_timestamp
from tlmc_terminal.utils.github_links import build_github_proof_links
from tlmc_terminal.utils.math_markdown import transcribe_latex_math_in_markdown

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp


class PrDetailDrawer(ModalScreen[None]):
    """Cross-page 4-section Pull Request inspector drawer."""

    BINDINGS = [("escape", "close_drawer", "Close")]

    def __init__(
        self,
        submission_id: int,
        *,
        on_mutated: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(id="pr-detail-drawer")
        self._submission_id = submission_id
        self._on_mutated = on_mutated
        self._data: dict[str, Any] | None = None
        self._cfg: dict[str, Any] = {}

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        with Vertical(classes="drawer-card"):
            with Horizontal(classes="row gap-1"):
                yield Static(tr.t("prSheet.title"), id="pr-drawer-title", classes="section-title")
                yield Button(tr.t("common.close"), id="pr-drawer-close", variant="default")
            yield Vertical(id="pr-drawer-body")

    def on_mount(self) -> None:
        self._load_detail(self._submission_id)

    def action_close_drawer(self) -> None:
        self.dismiss(None)

    def refresh_data(self) -> None:
        self._load_detail(self._submission_id)

    @work(exclusive=True)
    async def _load_detail(self, submission_id: int) -> None:
        self._submission_id = submission_id
        client = self.tlmc_app.api_client
        if client is None:
            return
        body = self.query_one("#pr-drawer-body", Vertical)
        await body.remove_children()
        await body.mount(Static(self.tlmc_app.translator.t("common.loading"), classes="muted"))
        try:
            data = await client.api_json("GET", f"prs/{submission_id}")
            try:
                cfg = await client.api_json("GET", "config")
                if isinstance(cfg, dict):
                    self._cfg = cfg
            except ApiError:
                pass
            self._data = data
            await self._render_detail(data)
        except ApiError as exc:
            await body.remove_children()
            await body.mount(Static(f"Error: {exc.detail or exc.code}", classes="card-err"))

    async def _render_detail(self, data: dict[str, Any]) -> None:
        tr = self.tlmc_app.translator
        body = self.query_one("#pr-drawer-body", Vertical)
        await body.remove_children()

        pr_num = data.get("pr_number")
        title_str = f"PR #{pr_num}" if pr_num is not None else f"Submission #{data.get('id')}"
        self.query_one("#pr-drawer-title", Static).update(
            f"{title_str} · Attempt #{data.get('attempt_no', 1)}"
        )

        # Section 1: Header & Git Metadata
        nav_btns: list[Button] = []
        if data.get("problem_id"):
            nav_btns.append(Button(f"Problem {data['problem_id']} →", id="pr-open-problem-btn"))
        if data.get("task_id"):
            nav_btns.append(Button(f"Task {str(data['task_id'])[:8]} →", id="pr-open-task-btn"))

        action_btns: list[Button] = []
        if data.get("pr_url"):
            action_btns.append(Button("Open PR ↗", id="pr-open-github-btn", variant="primary"))
        if data.get("branch"):
            action_btns.append(Button("Copy Branch", id="pr-copy-branch-btn"))
        if data.get("commit_sha"):
            action_btns.append(Button("Copy SHA", id="pr-copy-sha-btn"))
        if data.get("submission_dir"):
            action_btns.append(Button("Copy Dir", id="pr-copy-dir-btn"))

        meta_children: list[Any] = [
            Static(status_text(str(data.get("pr_state", "")), tr, show_raw_in_zh=True)),
            Static(
                f"Problem: {data.get('problem_id') or '-'}   Task: {str(data.get('task_id') or '-')[:8]}\n"
                f"Created: {format_utc_timestamp(data.get('created_at'))}\n"
                f"Branch:  {data.get('branch') or '-'}\n"
                f"Commit:  {data.get('commit_sha') or '-'}\n"
                f"Dir:     {data.get('submission_dir') or '-'}",
                markup=False,
            ),
        ]
        if nav_btns:
            meta_children.append(Horizontal(*nav_btns, classes="row gap-1"))
        if action_btns:
            meta_children.append(Horizontal(*action_btns, classes="row gap-1"))

        proof = build_github_proof_links(
            fork_repo=self._cfg.get("fork_repo") if isinstance(self._cfg.get("fork_repo"), str) else None,
            upstream_repo=self._cfg.get("upstream_repo") if isinstance(self._cfg.get("upstream_repo"), str) else None,
            pr_url=data.get("pr_url"),
            branch=data.get("branch"),
            commit_sha=data.get("commit_sha"),
            submission_dir=data.get("submission_dir"),
            problem_id=data.get("problem_id"),
        )
        if proof is not None:
            proof_btns: list[Button] = [
                Button("Main.lean ↗", id="pr-link-lean"),
                Button("report.tex ↗", id="pr-link-tex"),
                Button("report.pdf ↗", id="pr-link-pdf"),
            ]
            if proof.commit_url:
                proof_btns.append(Button("Commit ↗", id="pr-link-commit"))
            meta_children.append(Horizontal(*proof_btns, classes="row gap-1"))
        await body.mount(Vertical(*meta_children, classes="card"))

        # Section 2: AI Rejection Diagnosis
        rej = data.get("rejection")
        if isinstance(rej, dict):
            rej_children: list[Any] = [
                Static(tr.t("prSheet.rejectionTitle"), classes="section-title"),
                Horizontal(
                    Static(status_text(str(rej.get("status", "")), tr, show_raw_in_zh=True)),
                    Static(f"Kind: {rej.get('kind', '-')} | Category: {rej.get('category') or '-'}", markup=False),
                    classes="row gap-1",
                ),
            ]
            if rej.get("summary"):
                rej_children.append(Static(str(rej["summary"]), markup=False))
            for item in rej.get("action_items") or []:
                rej_children.append(Static(f"  • {item}", classes="muted", markup=False))
            if rej.get("status") == "exhausted" and data.get("problem_id"):
                rej_children.append(
                    Button(tr.t("problemDetail.unlockRework"), id="pr-unlock-rework-btn", variant="primary")
                )
            await body.mount(Vertical(*rej_children, classes="card-warn"))

        # Section 3: Same-Problem Attempt History (sorted ascending by attempt_no)
        history = sorted(list(data.get("history") or []), key=lambda h: int(h.get("attempt_no") or 0))
        h_children: list[Any] = [Static(f"{tr.t('prSheet.historyTitle')} ({len(history)})", classes="section-title")]
        if not history:
            h_children.append(Static(tr.t("common.empty"), classes="muted"))
        for h in history:
            hid = h.get("id")
            hpr = f"PR #{h['pr_number']}" if h.get("pr_number") is not None else f"sub-{hid}"
            active_mark = " (current)" if hid == data.get("id") else ""
            hts = str(h.get("created_at") or "")[:16].replace("T", " ")
            h_children.append(
                Button(
                    f"#{h.get('attempt_no', '?')} {hpr} [{h.get('pr_state', '')}] {hts}{active_mark}",
                    id=f"pr-history-{hid}",
                    variant="primary" if hid == data.get("id") else "default",
                )
            )
        await body.mount(Vertical(*h_children, classes="card"))

        # Section 4: GitHub Reviews & Comments
        comments = data.get("pr_comments") or []
        c_children: list[Any] = [Static(f"{tr.t('prSheet.commentsTitle')} ({len(comments)})", classes="section-title")]
        if not comments:
            c_children.append(Static(tr.t("common.empty"), classes="muted"))
        for c in comments:
            c_state = str(c.get("state") or c.get("type") or "COMMENT")
            c_children.append(
                Horizontal(
                    Static(f"@{c.get('author') or 'unknown'}", markup=False),
                    Static(status_text(c_state, tr)),
                    Static(format_utc_timestamp(c.get("created_at")), classes="muted", markup=False),
                    classes="row gap-1",
                )
            )
            c_children.append(Static(Markdown(transcribe_latex_math_in_markdown(str(c.get("body") or "")))))
        await body.mount(Vertical(*c_children, classes="card"))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "pr-drawer-close":
            self.dismiss(None)
            return
        if self._data is None:
            return
        if bid == "pr-open-problem-btn" and self._data.get("problem_id"):
            pid = str(self._data["problem_id"])
            self.dismiss(None)
            from tlmc_terminal.ui.shell import AppShellScreen

            if isinstance(self.app.screen, AppShellScreen):
                self.app.screen.push_view("problem_detail", {"id": pid})
        elif bid == "pr-open-task-btn" and self._data.get("task_id"):
            tid = str(self._data["task_id"])
            self.dismiss(None)
            from tlmc_terminal.ui.shell import AppShellScreen

            if isinstance(self.app.screen, AppShellScreen):
                self.app.screen.push_view("task_detail", {"id": tid})
        elif bid == "pr-open-github-btn" and self._data.get("pr_url"):
            self.tlmc_app.open_url(str(self._data["pr_url"]))
        elif bid == "pr-copy-branch-btn" and self._data.get("branch"):
            self.tlmc_app.copy_text(str(self._data["branch"]))
        elif bid == "pr-copy-sha-btn" and self._data.get("commit_sha"):
            self.tlmc_app.copy_text(str(self._data["commit_sha"]))
        elif bid == "pr-copy-dir-btn" and self._data.get("submission_dir"):
            self.tlmc_app.copy_text(str(self._data["submission_dir"]))
        elif bid in ("pr-link-lean", "pr-link-tex", "pr-link-pdf", "pr-link-commit"):
            proof = build_github_proof_links(
                fork_repo=self._cfg.get("fork_repo") if isinstance(self._cfg.get("fork_repo"), str) else None,
                upstream_repo=self._cfg.get("upstream_repo") if isinstance(self._cfg.get("upstream_repo"), str) else None,
                pr_url=self._data.get("pr_url"),
                branch=self._data.get("branch"),
                commit_sha=self._data.get("commit_sha"),
                submission_dir=self._data.get("submission_dir"),
                problem_id=self._data.get("problem_id"),
            )
            if proof is not None:
                url = (
                    proof.main_lean_url
                    if bid == "pr-link-lean"
                    else proof.report_tex_url
                    if bid == "pr-link-tex"
                    else proof.report_pdf_url
                    if bid == "pr-link-pdf"
                    else proof.commit_url
                )
                if url:
                    self.tlmc_app.open_url(url)
        elif bid.startswith("pr-history-"):
            target_id = int(bid.removeprefix("pr-history-"))
            if target_id != self._submission_id:
                self._load_detail(target_id)
        elif bid == "pr-unlock-rework-btn" and self._data.get("problem_id"):
            pid = str(self._data["problem_id"])
            tr = self.tlmc_app.translator
            self.app.push_screen(
                ConfirmModal(
                    title=tr.t("problemDetail.unlockConfirmTitle", id=pid),
                    description=tr.t("problemDetail.unlockConfirmDesc"),
                    confirm_label=tr.t("problemDetail.unlockRework"),
                    input_label="New limit (optional)",
                    input_placeholder="Leave blank for +1",
                ),
                callback=lambda res: self._on_unlock_confirm(pid, res),
            )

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
            except ValueError:
                self.app.notify("Invalid integer limit (>= 1).", severity="error")
                return
        try:
            await client.api_json("POST", f"problems/{problem_id}/rework/unlock", payload)
            self.app.notify(self.tlmc_app.translator.t("toast.actionOk"))
            if self._on_mutated is not None:
                self._on_mutated()
            self._load_detail(self._submission_id)
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
