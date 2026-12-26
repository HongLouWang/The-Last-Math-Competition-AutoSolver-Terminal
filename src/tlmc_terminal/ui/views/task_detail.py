"""TaskDetailView: 4-tab Pipeline, Artifacts (incl. PDF export/open), Trace, Events, Approve, Resume, Rebind."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Collapsible, Input, Select, Static

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.config.paths import get_downloads_dir
from tlmc_terminal.ui.drawers.agent_trace import AgentTracePane
from tlmc_terminal.ui.drawers.pr_detail import PrDetailDrawer
from tlmc_terminal.ui.modals.confirm import ConfirmModal, ConfirmResult
from tlmc_terminal.ui.modals.pin_task import PinTaskModal
from tlmc_terminal.ui.widgets.code_viewer import CodeViewer
from tlmc_terminal.ui.widgets.markdown_math import MarkdownMathView
from tlmc_terminal.utils.formatting import format_byte_size, format_duration
from tlmc_terminal.utils.github_links import build_github_proof_links

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp
    from tlmc_terminal.ui.shell import AppShellScreen

_CANONICAL_CHECKS = ("forbidden_tokens", "lake_build", "axioms", "latex", "layout", "scripts")
_SEVERITY_ORDER = {"blocker": 0, "major": 1, "minor": 2}


class TaskDetailView(Vertical):
    """Interactive 4-tab Task Detail workspace preserving selected round across 15s background polls."""

    def __init__(
        self,
        task_id: str,
        *,
        initial_tab: str = "pipeline",
        initial_round: int | None = None,
        initial_run_id: int | None = None,
        highlight_step_idx: int | None = None,
    ) -> None:
        super().__init__(id="task-detail-view")
        self._task_id = task_id
        self.active_tab: str = initial_tab if initial_tab in ("pipeline", "artifacts", "trace", "events") else "pipeline"
        self.selected_round_n: int | None = initial_round
        self._initial_run_id = initial_run_id
        self._highlight_step_idx = highlight_step_idx
        self._pipeline_raw_mode = False
        self._data: dict[str, Any] | None = None
        self._cfg: dict[str, Any] = {}
        self._artifact_source = "workspace"
        self._artifact_sources: list[str] = ["workspace"]
        self._artifact_items: list[dict[str, Any]] = []
        self._selected_artifact_path: str | None = None
        self._hydrating_sources = False
        self._expanded_check_logs: set[str] = set()
        self._check_log_texts: dict[str, str] = {}

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    @property
    def shell(self) -> AppShellScreen:
        return self.screen  # type: ignore[return-value]

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        with Horizontal(classes="row gap-1"):
            yield Button(f"← {tr.t('common.back')}", id="task-back-btn")
            yield Static(tr.t("taskDetail.heading", id=self._task_id[:8]), classes="section-title")
            yield Button(tr.t("common.copy"), id="task-copy-id-btn")
            yield Button("", id="task-open-problem-btn", classes="hidden")
            yield Button(tr.t("taskDetail.resumeTask"), id="task-resume-btn", variant="primary", classes="hidden")
            yield Button(tr.t("taskPin.button"), id="task-pin-btn", classes="hidden")
            yield Button(tr.t("telemetry.refresh"), id="task-refresh-btn")

        with Horizontal(id="task-approval-banner", classes="card-ready row gap-1 hidden"):
            yield Static(tr.t("taskDetail.approvalBannerTitle"), classes="section-title")
            yield Button(tr.t("taskDetail.approveSubmission"), id="approve-submission-btn", variant="primary")

        with Vertical(classes="card"):
            yield Static("", id="task-meta-summary")
            yield Horizontal(id="task-submission-links", classes="row gap-1")
            with Collapsible(title="Rework Context", collapsed=True, id="task-rework-context-box", classes="hidden"):
                yield Static("", id="task-rework-context-body")

        with Horizontal(classes="row gap-1"):
            yield Button(tr.t("taskDetail.tabPipeline"), id="task-tab-pipeline", classes="pill-btn")
            yield Button(tr.t("taskDetail.tabArtifacts"), id="task-tab-artifacts", classes="pill-btn")
            yield Button(tr.t("taskDetail.tabTrace"), id="task-tab-trace", classes="pill-btn")
            yield Button(tr.t("taskDetail.tabEvents", count=0), id="task-tab-events", classes="pill-btn")

        # Tab 1: Pipeline
        with Vertical(id="pane-pipeline"):
            with Horizontal(classes="row gap-1"):
                yield Horizontal(id="round-selector-row", classes="row gap-1")
                yield Button(tr.t("common.structured"), id="round-mode-structured", classes="pill-btn active-pill")
                yield Button(tr.t("common.rawJson"), id="round-mode-raw", classes="pill-btn")
            yield Vertical(id="round-detail-body")

        # Tab 2: Artifacts
        with Vertical(id="pane-artifacts", classes="hidden"):
            with Horizontal(classes="row gap-1"):
                yield Static("Source:")
                yield Select([("workspace", "workspace")], value="workspace", id="artifact-source-select")
            yield Horizontal(id="artifact-files-row", classes="row gap-1")
            yield Vertical(id="artifact-viewer-host")

        # Tab 3: Trace
        with Vertical(id="pane-trace", classes="hidden"):
            yield AgentTracePane(
                task_id=self._task_id,
                initial_run_id=self._initial_run_id,
                highlight_step_idx=self._highlight_step_idx,
                id="task-agent-trace-pane",
            )

        # Tab 4: Events
        with Vertical(id="pane-events", classes="hidden"):
            yield Vertical(id="task-events-body")

    def on_mount(self) -> None:
        self._apply_active_tab()
        self.refresh_data()
        self.set_interval(15.0, self._poll_tick)

    def _poll_tick(self) -> None:
        store = self.tlmc_app.telemetry
        if store is not None and store.auto_poll:
            self.refresh_data()

    def refresh_data(self) -> None:
        self._load_task()
        if self.active_tab == "artifacts":
            self._load_artifacts_list()
        elif self.active_tab == "trace":
            self.query_one("#task-agent-trace-pane", AgentTracePane).refresh_data()

    def _apply_active_tab(self) -> None:
        for tab in ("pipeline", "artifacts", "trace", "events"):
            btn = self.query_one(f"#task-tab-{tab}", Button)
            pane = self.query_one(f"#pane-{tab}", Vertical)
            if tab == self.active_tab:
                btn.add_class("active-pill")
                pane.remove_class("hidden")
            else:
                btn.remove_class("active-pill")
                pane.add_class("hidden")
        if self.active_tab == "artifacts":
            self._load_artifacts_list()

    @work(exclusive=True)
    async def _load_task(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            data = await client.api_json("GET", f"tasks/{self._task_id}")
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
            return
        if data.get("submission") and not self._cfg:
            try:
                cfg = await client.api_json("GET", "config")
                if isinstance(cfg, dict):
                    self._cfg = cfg
            except ApiError:
                pass
        self._data = data
        await self._render_task(data)

    async def _render_task(self, data: dict[str, Any]) -> None:
        tr = self.tlmc_app.translator
        state = str(data.get("state", ""))
        alive = bool(data.get("alive", False))

        # Action visibility
        banner = self.query_one("#task-approval-banner", Horizontal)
        if state == "READY_TO_SUBMIT":
            banner.remove_class("hidden")
        else:
            banner.add_class("hidden")

        resume_btn = self.query_one("#task-resume-btn", Button)
        if not alive and state in ("PAUSED_QUOTA", "PAUSED_MANUAL", "CRASHED"):
            resume_btn.remove_class("hidden")
        else:
            resume_btn.add_class("hidden")

        pin_btn = self.query_one("#task-pin-btn", Button)
        if not alive and not data.get("finished_at"):
            pin_btn.remove_class("hidden")
        else:
            pin_btn.add_class("hidden")

        prob_btn = self.query_one("#task-open-problem-btn", Button)
        if data.get("problem_id"):
            prob_btn.label = f"Problem {data['problem_id']} →"
            prob_btn.remove_class("hidden")
        else:
            prob_btn.add_class("hidden")

        # Metadata strip
        prov = data.get("last_prover_provider_id") or data.get("prover_provider")
        model = data.get("last_prover_model") or data.get("prover_model")
        prover = " / ".join(x for x in (prov, model) if x) or "-"
        affinity_parts = [
            x
            for x in (
                data.get("affinity_coding_agent"),
                data.get("affinity_provider_id"),
                str(data["affinity_account_id"])[:8] if data.get("affinity_account_id") else None,
            )
            if x
        ]
        affinity_str = " / ".join(affinity_parts) if affinity_parts else "-"
        pinned_prof = data.get("pinned_profile_name")
        pinned_acct = str(data["pinned_account_id"])[:8] if data.get("pinned_account_id") else None
        pinned_str = (
            f"{pinned_prof}" + (f" ({pinned_acct})" if pinned_acct else "")
            if pinned_prof
            else "-"
        )
        meta_lines = [
            f"Problem: {data.get('problem_id')}  |  State: {tr.format_status(state, show_raw_in_zh=True)}  |  Round: #{data.get('round', 0)}  |  Outcome: {data.get('outcome') or '-'}",
            f"Prover: {prover}  |  Alive: {'yes' if alive else 'no'}  |  Crashes: {data.get('crash_count', 0)}",
            f"{tr.t('taskPin.affinity')}: {affinity_str}  |  {tr.t('taskPin.pinned')}: {pinned_str}",
        ]
        if data.get("pause_reason"):
            meta_lines.append(f"Pause Reason: {data['pause_reason']}")
        if data.get("resume_stage") or data.get("resume_after"):
            meta_lines.append(f"Resume: {data.get('resume_stage') or '-'} · {data.get('resume_after') or '-'}")
        self.query_one("#task-meta-summary", Static).update("\n".join(meta_lines))

        # Submission pill & GitHub proof links
        sub_row = self.query_one("#task-submission-links", Horizontal)
        await sub_row.remove_children()
        sub = data.get("submission")
        if isinstance(sub, dict):
            pr_lbl = f"PR #{sub['pr_number']}" if sub.get("pr_number") is not None else f"Submission #{sub.get('id')}"
            await sub_row.mount(Button(f"{pr_lbl} [{sub.get('pr_state', '')}]", id="task-open-pr-drawer", classes="pill-btn"))
            if sub.get("pr_url"):
                await sub_row.mount(Button("GitHub PR ↗", id="task-ext-pr", classes="pill-btn"))
            proof = build_github_proof_links(
                fork_repo=self._cfg.get("fork_repo") if isinstance(self._cfg.get("fork_repo"), str) else None,
                upstream_repo=self._cfg.get("upstream_repo") if isinstance(self._cfg.get("upstream_repo"), str) else None,
                pr_url=sub.get("pr_url"),
                branch=sub.get("branch"),
                commit_sha=sub.get("commit_sha"),
                submission_dir=sub.get("submission_dir"),
                problem_id=data.get("problem_id"),
            )
            if proof is not None:
                await sub_row.mount(Button("Main.lean ↗", id="task-ext-lean", classes="pill-btn"))
                await sub_row.mount(Button("report.tex ↗", id="task-ext-tex", classes="pill-btn"))
                await sub_row.mount(Button("report.pdf ↗", id="task-ext-pdf", classes="pill-btn"))
                if proof.commit_url:
                    await sub_row.mount(Button("Commit ↗", id="proof-link-commit", classes="pill-btn"))

        rw_box = self.query_one("#task-rework-context-box", Collapsible)
        if data.get("rework_context"):
            rw_box.remove_class("hidden")
            self.query_one("#task-rework-context-body", Static).update(str(data["rework_context"]))
        else:
            rw_box.add_class("hidden")

        # Update Events tab count
        events = list(data.get("events") or [])
        self.query_one("#task-tab-events", Button).label = tr.t("taskDetail.tabEvents", count=len(events))

        # Rounds selector — sorted descending by n, preserving user's selected_round_n across 15s polls!
        rounds = sorted(list(data.get("rounds") or []), key=lambda r: int(r.get("n", 0)), reverse=True)
        round_nums = [int(r["n"]) for r in rounds if "n" in r]
        if round_nums:
            if self.selected_round_n is None or self.selected_round_n not in round_nums:
                self.selected_round_n = max(round_nums)
        else:
            self.selected_round_n = None

        rrow = self.query_one("#round-selector-row", Horizontal)
        await rrow.remove_children()
        for r in rounds:
            rn = int(r["n"])
            cls = "pill-btn active-pill" if rn == self.selected_round_n else "pill-btn"
            dur = format_duration(r.get("started_at"), r.get("finished_at")) if r.get("started_at") else ""
            dur_s = f" ({dur})" if dur and dur != "—" else ""
            await rrow.mount(Button(f"R{rn} {r.get('status', '')}{dur_s}", id=f"round-select-{rn}", classes=cls))

        await self._render_selected_round()
        await self._render_events(events)

    def _snapshot_expanded_check_logs(self) -> None:
        for box in self.query("#round-detail-body Collapsible"):
            cid = box.id or ""
            if cid.startswith("chk-log-"):
                if not box.collapsed:
                    self._expanded_check_logs.add(cid)
                else:
                    self._expanded_check_logs.discard(cid)

    async def _render_selected_round(self) -> None:
        self._snapshot_expanded_check_logs()
        body = self.query_one("#round-detail-body", Vertical)
        await body.remove_children()
        self._check_log_texts.clear()
        if self._data is None or self.selected_round_n is None:
            await body.mount(Static("No rounds recorded yet.", classes="muted"))
            return
        rounds = list(self._data.get("rounds") or [])
        cur = next((r for r in rounds if int(r.get("n", -1)) == self.selected_round_n), None)
        if cur is None:
            return
        if self._pipeline_raw_mode:
            viewer = CodeViewer()
            await body.mount(viewer)
            viewer.set_code(json.dumps(cur, indent=2, ensure_ascii=False), language="json", title=f"Round #{cur['n']} JSON")
            return

        # Structured ChecksMatrix (canonical order + Copy Log + preserved expand state)
        checks_card = Vertical(classes="card")
        await body.mount(checks_card)
        tr = self.tlmc_app.translator
        chk = cur.get("check_result")
        if isinstance(chk, dict) and isinstance(chk.get("items"), list):
            order_map = {n: idx for idx, n in enumerate(_CANONICAL_CHECKS)}
            items = sorted(chk["items"], key=lambda it: order_map.get(str(it.get("name", "")), 99))
            passed = sum(1 for i in items if i.get("ok"))
            all_ok = bool(chk.get("ok", passed == len(items)))
            badge_s = f"[bold #34d399]{passed}/{len(items)} Passed[/]" if all_ok else f"[bold #f87171]{passed}/{len(items)} Failed[/]"
            await checks_card.mount(Static(f"{tr.t('taskDetail.checksTitle')} ({badge_s})", classes="section-title"))
            for idx, item in enumerate(items):
                ok = bool(item.get("ok"))
                icon = "[bold #34d399]✔[/]" if ok else "[bold #f87171]✖[/]"
                name = str(item.get("name", ""))
                detail = str(item.get("detail") or "").strip()
                needs_box = bool(detail) and ((not ok) or ("\n" in detail) or len(detail) > 80)
                if needs_box:
                    cid = f"chk-log-{cur['n']}-{idx}"
                    self._check_log_texts[cid] = detail
                    was_expanded = cid in self._expanded_check_logs
                    await checks_card.mount(
                        Horizontal(
                            Static(f"{icon} {name}"),
                            Button(tr.t("common.copy"), id=f"copy-{cid}"),
                            classes="row gap-1",
                        )
                    )
                    box = Collapsible(
                        Static(detail, markup=False),
                        title=f"{name} log",
                        collapsed=ok and not was_expanded,
                        id=cid,
                    )
                    await checks_card.mount(box)
                else:
                    suffix = f" — {detail}" if detail else ""
                    await checks_card.mount(Static(f"{icon} {name}{suffix}"))
        elif isinstance(chk, dict) and chk:
            cv = CodeViewer()
            await checks_card.mount(cv)
            cv.set_code(json.dumps(chk, indent=2, ensure_ascii=False), language="json", title=tr.t("taskDetail.checksTitle"))
        else:
            await checks_card.mount(Static(f"{tr.t('taskDetail.checksTitle')}: pending", classes="muted"))

        # Structured ReviewVerdictPane (tri-state gates + severity-sorted issues)
        rev_card = Vertical(classes="card")
        await body.mount(rev_card)
        rev = cur.get("review_verdict")
        await rev_card.mount(
            Static(
                f"{tr.t('taskDetail.reviewTitle')} ({cur.get('reviewer_provider') or '-'} / {cur.get('reviewer_model') or '-'})",
                classes="section-title",
            )
        )
        if isinstance(rev, dict) and any(k in rev for k in ("pass", "passed", "compiled", "semantic_match", "format_ok", "summary", "issues")):
            def _tri(val: Any) -> str:
                if val is True:
                    return "[bold #34d399]✔[/]"
                if val is False:
                    return "[bold #f87171]✖[/]"
                return "[dim]?[/]"

            pass_val = rev.get("pass") if "pass" in rev else rev.get("passed")
            gates = (
                f"Pass: {_tri(pass_val)}  |  "
                f"Compiled: {_tri(rev.get('compiled'))}  |  "
                f"Semantic Match: {_tri(rev.get('semantic_match'))}  |  "
                f"Format OK: {_tri(rev.get('format_ok'))}"
            )
            await rev_card.mount(Static(gates))
            if rev.get("summary"):
                await rev_card.mount(Static(str(rev["summary"]), markup=False))
            issues = sorted(
                list(rev.get("issues") or []),
                key=lambda iss: _SEVERITY_ORDER.get(str(iss.get("severity", "minor")).lower(), 9),
            )
            await rev_card.mount(Static(f"Issues ({len(issues)})", classes="muted"))
            for issue in issues:
                sev = str(issue.get("severity", "minor")).upper()
                loc = str(issue.get("location") or "-")
                desc = str(issue.get("description") or "")
                hint = str(issue.get("fix_hint") or "")
                text = f"[{sev}] {loc}: {desc}" + (f"\n  Fix: {hint}" if hint else "")
                await rev_card.mount(
                    Static(text, classes="card-warn" if sev in ("BLOCKER", "MAJOR") else "card", markup=False)
                )
        elif isinstance(rev, dict) and rev:
            cv = CodeViewer()
            await rev_card.mount(cv)
            cv.set_code(json.dumps(rev, indent=2, ensure_ascii=False), language="json", title=tr.t("taskDetail.reviewTitle"))
        else:
            await rev_card.mount(Static("No AI review verdict yet.", classes="muted"))

    async def _render_events(self, events: list[dict[str, Any]]) -> None:
        body = self.query_one("#task-events-body", Vertical)
        await body.remove_children()
        if not events:
            await body.mount(Static(self.tlmc_app.translator.t("common.empty"), classes="muted"))
            return
        for ev in events:
            ts = str(ev.get("ts") or "")[:19].replace("T", " ")
            payload = ev.get("payload") or {}
            chips = " ".join(f"{k}={str(v)[:60]}" for k, v in list(payload.items())[:4])
            has_complex = len(payload) > 4 or any(isinstance(v, (dict, list)) for v in payload.values())
            await body.mount(Static(f"#{ev.get('id')}  {ts}  [{ev.get('type')}]  {chips}", markup=False))
            if has_complex:
                await body.mount(
                    Collapsible(
                        Static(json.dumps(payload, indent=2, ensure_ascii=False), markup=False),
                        title=f"#{ev.get('id')} Raw JSON",
                        collapsed=True,
                    )
                )

    @work(exclusive=True, group="artifacts_list")
    async def _load_artifacts_list(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            resp = await client.api_json(
                "GET", f"tasks/{self._task_id}/artifacts?source={quote(self._artifact_source, safe='')}"
            )
        except ApiError as exc:
            host = self.query_one("#artifact-viewer-host", Vertical)
            await host.remove_children()
            await host.mount(Static(f"Artifacts unavailable: {exc.detail or exc.code}", classes="muted"))
            return

        sources = list(resp.get("available_sources") or ["workspace"])
        if sources != self._artifact_sources:
            self._artifact_sources = sources
            self._hydrating_sources = True
            try:
                sel = self.query_one("#artifact-source-select", Select)
                sel.set_options([(s, s) for s in sources])
                if self._artifact_source in sources:
                    sel.value = self._artifact_source
            finally:
                self._hydrating_sources = False

        self._artifact_items = list(resp.get("items") or [])
        frow = self.query_one("#artifact-files-row", Horizontal)
        await frow.remove_children()
        if not self._artifact_items:
            host = self.query_one("#artifact-viewer-host", Vertical)
            await host.remove_children()
            await host.mount(Static("No artifacts found for this source.", classes="muted"))
            return

        if not self._selected_artifact_path or not any(
            i["path"] == self._selected_artifact_path for i in self._artifact_items
        ):
            main_lean = next((i["path"] for i in self._artifact_items if i["path"] == "submission/lean/Main.lean"), None)
            first_non_pdf = next((i["path"] for i in self._artifact_items if i.get("kind") != "pdf"), None)
            self._selected_artifact_path = main_lean or first_non_pdf or self._artifact_items[0]["path"]

        for idx, item in enumerate(self._artifact_items):
            active = item["path"] == self._selected_artifact_path
            cls = "pill-btn active-pill" if active else "pill-btn"
            sz = format_byte_size(item.get("size_bytes"))
            await frow.mount(
                Button(f"{item['path']} ({item['kind']} · {sz})", id=f"artifact-file-{idx}", classes=cls)
            )
        await self._render_selected_artifact()

    async def _render_selected_artifact(self) -> None:
        host = self.query_one("#artifact-viewer-host", Vertical)
        await host.remove_children()
        entry = next((i for i in self._artifact_items if i["path"] == self._selected_artifact_path), None)
        if entry is None:
            return
        if entry["kind"] == "pdf":
            tr = self.tlmc_app.translator
            pid = (self._data or {}).get("problem_id", "problem")
            default_dest = get_downloads_dir() / f"tlmc-{pid}-{self._task_id[:8]}-report.pdf"
            card = Vertical(
                Static(f"PDF Artifact: {entry['path']} ({entry['size_bytes']:,} B)", classes="section-title"),
                Input(value=str(default_dest), id="pdf-dest-input"),
                Horizontal(
                    Button(tr.t("taskDetail.pdfSave"), id="pdf-save-btn", variant="primary"),
                    Button(tr.t("taskDetail.pdfOpen"), id="pdf-open-btn"),
                    classes="row gap-1",
                ),
                classes="card",
            )
            await host.mount(card)
            return

        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            text_res = await client.api_json(
                "GET",
                f"tasks/{self._task_id}/artifacts/text?source={quote(self._artifact_source, safe='')}&path={quote(entry['path'], safe='')}",
            )
        except ApiError as exc:
            await host.mount(Static(f"Error: {exc.detail or exc.code}", classes="card-err"))
            return
        if entry["kind"] == "markdown":
            md_title = f"{entry['path']} ({format_byte_size(text_res.get('size_bytes'))})"
            if text_res.get("truncated"):
                md_title += " [TRUNCATED]"
            md = MarkdownMathView(title=md_title)
            await host.mount(md)
            md.set_content(str(text_res.get("content") or ""))
        else:
            cv = CodeViewer()
            await host.mount(cv)
            cv.set_code(
                str(text_res.get("content") or ""),
                language=str(entry["kind"]),
                title=str(text_res.get("path") or entry["path"]),
                size_bytes=int(text_res.get("size_bytes", 0)),
                truncated=bool(text_res.get("truncated", False)),
            )

    @work(exclusive=True, group="pdf_export")
    async def _export_pdf(self, *, open_after: bool) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        raw_dest = self.query_one("#pdf-dest-input", Input).value.strip()
        dest = Path(raw_dest).expanduser() if raw_dest else get_downloads_dir() / f"tlmc-{self._task_id[:8]}-report.pdf"
        try:
            saved_path, size_b, digest = await client.download_task_pdf(
                self._task_id, dest, source=self._artifact_source
            )
            self.app.notify(f"Saved {size_b:,} B (sha256:{digest[:12]}...) to {saved_path}")
            if open_after:
                self.tlmc_app.open_pdf_file(saved_path)
        except (ApiError, OSError) as exc:
            self.app.notify(f"PDF download failed: {exc}", severity="error")

    def on_select_changed(self, event: Select.Changed) -> None:
        if self._hydrating_sources:
            return
        if event.select.id == "artifact-source-select" and event.value is not Select.BLANK:
            val = str(event.value)
            if val != self._artifact_source:
                self._artifact_source = val
                self._selected_artifact_path = None
                self._load_artifacts_list()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        tr = self.tlmc_app.translator
        if bid == "task-back-btn":
            self.shell.action_go_back()
        elif bid == "task-copy-id-btn":
            self.tlmc_app.copy_text(self._task_id)
        elif bid == "task-open-problem-btn" and self._data and self._data.get("problem_id"):
            self.shell.push_view("problem_detail", {"id": str(self._data["problem_id"])})
        elif bid.startswith("copy-chk-log-"):
            cid = bid.removeprefix("copy-")
            if cid in self._check_log_texts:
                self.tlmc_app.copy_text(self._check_log_texts[cid])
        elif bid == "task-refresh-btn":
            self.refresh_data()
        elif bid.startswith("task-tab-"):
            self.active_tab = bid.removeprefix("task-tab-")
            self._apply_active_tab()
        elif bid.startswith("round-select-"):
            self.selected_round_n = int(bid.removeprefix("round-select-"))
            self._switch_round_ui()
        elif bid == "round-mode-structured":
            self._pipeline_raw_mode = False
            self.query_one("#round-mode-structured", Button).add_class("active-pill")
            self.query_one("#round-mode-raw", Button).remove_class("active-pill")
            self._switch_round_ui()
        elif bid == "round-mode-raw":
            self._pipeline_raw_mode = True
            self.query_one("#round-mode-raw", Button).add_class("active-pill")
            self.query_one("#round-mode-structured", Button).remove_class("active-pill")
            self._switch_round_ui()
        elif bid.startswith("artifact-file-"):
            idx = int(bid.removeprefix("artifact-file-"))
            if 0 <= idx < len(self._artifact_items):
                self._selected_artifact_path = self._artifact_items[idx]["path"]
                self._switch_artifact_ui()
        elif bid == "pdf-save-btn":
            self._export_pdf(open_after=False)
        elif bid == "pdf-open-btn":
            self._export_pdf(open_after=True)
        elif bid == "approve-submission-btn" and self._data is not None:
            dry = (self.tlmc_app.telemetry.status.data or {}).get("dry_run", True) if self.tlmc_app.telemetry else True
            mode_lbl = tr.t("telemetry.dryRun") if dry else tr.t("telemetry.liveSubmit")
            self.app.push_screen(
                ConfirmModal(
                    title=tr.t("taskDetail.approveConfirmTitle"),
                    description=tr.t(
                        "taskDetail.approveConfirmDesc",
                        problemId=self._data.get("problem_id", ""),
                        taskShort=self._task_id[:8],
                        round=self._data.get("round", 0),
                        mode=mode_lbl,
                    ),
                    confirm_label=tr.t("taskDetail.approveSubmission"),
                ),
                callback=self._on_approve_confirm,
            )
        elif bid == "task-resume-btn":
            self.app.push_screen(
                ConfirmModal(
                    title=tr.t("taskDetail.resumeConfirmTitle", id=self._task_id[:8]),
                    description=tr.t("taskDetail.resumeConfirmDesc"),
                    confirm_label=tr.t("taskDetail.resumeTask"),
                ),
                callback=self._on_resume_confirm,
            )
        elif bid == "task-pin-btn":
            cur_prof = (self._data or {}).get("pinned_profile_name")
            self.app.push_screen(PinTaskModal(self._task_id, current_profile=cur_prof, on_updated=self.refresh_data))
        elif bid == "task-open-pr-drawer" and self._data and isinstance(self._data.get("submission"), dict):
            self.app.push_screen(PrDetailDrawer(int(self._data["submission"]["id"]), on_mutated=self.refresh_data))
        elif bid in ("task-ext-pr", "task-ext-lean", "task-ext-tex", "task-ext-pdf", "proof-link-commit") and self._data:
            sub = self._data.get("submission") or {}
            if bid == "task-ext-pr" and sub.get("pr_url"):
                self.tlmc_app.open_url(str(sub["pr_url"]))
            else:
                proof = build_github_proof_links(
                    fork_repo=self._cfg.get("fork_repo") if isinstance(self._cfg.get("fork_repo"), str) else None,
                    upstream_repo=self._cfg.get("upstream_repo") if isinstance(self._cfg.get("upstream_repo"), str) else None,
                    pr_url=sub.get("pr_url"),
                    branch=sub.get("branch"),
                    commit_sha=sub.get("commit_sha"),
                    submission_dir=sub.get("submission_dir"),
                    problem_id=self._data.get("problem_id"),
                )
                if proof is not None:
                    url = (
                        proof.main_lean_url
                        if bid == "task-ext-lean"
                        else proof.report_tex_url
                        if bid == "task-ext-tex"
                        else proof.report_pdf_url
                        if bid == "task-ext-pdf"
                        else proof.commit_url
                    )
                    if url:
                        self.tlmc_app.open_url(url)

    @work(exclusive=True, group="round_switch")
    async def _switch_round_ui(self) -> None:
        if self._data is not None:
            for r in self._data.get("rounds") or []:
                rn = int(r["n"])
                b = self.query_one(f"#round-select-{rn}", Button)
                if rn == self.selected_round_n:
                    b.add_class("active-pill")
                else:
                    b.remove_class("active-pill")
        await self._render_selected_round()

    @work(exclusive=True, group="artifact_switch")
    async def _switch_artifact_ui(self) -> None:
        for idx, item in enumerate(self._artifact_items):
            b = self.query_one(f"#artifact-file-{idx}", Button)
            if item["path"] == self._selected_artifact_path:
                b.add_class("active-pill")
            else:
                b.remove_class("active-pill")
        await self._render_selected_artifact()

    def _on_approve_confirm(self, res: ConfirmResult | None) -> None:
        if res is not None and res.confirmed:
            self._do_approve()

    @work(exclusive=True)
    async def _do_approve(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            await client.api_json("POST", f"submissions/{self._task_id}/approve", {})
            self.app.notify(self.tlmc_app.translator.t("toast.actionOk"))
            self.refresh_data()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")

    def _on_resume_confirm(self, res: ConfirmResult | None) -> None:
        if res is not None and res.confirmed:
            self._do_resume()

    @work(exclusive=True)
    async def _do_resume(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        try:
            await client.api_json("POST", f"tasks/{self._task_id}/resume", {})
            self.app.notify(self.tlmc_app.translator.t("toast.actionOk"))
            self.refresh_data()
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
