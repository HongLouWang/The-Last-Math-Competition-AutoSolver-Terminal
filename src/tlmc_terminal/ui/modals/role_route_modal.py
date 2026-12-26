"""RoleRouteEditModal: edit role enabled, follow_role, ordered profile steps, policy, floors, and timeout."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from textual import work
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Input, Label, Select, Static, Switch

from tlmc_terminal.api.client import ApiError
from tlmc_terminal.types import ROLE_NAMES, SELECTION_POLICIES

if TYPE_CHECKING:
    from tlmc_terminal.ui.app import TlmcTerminalApp


class RoleRouteEditModal(ModalScreen[None]):
    """Modal for PUT /api/v1/roles/:role."""

    BINDINGS = [("escape", "dismiss", "Cancel")]

    def __init__(
        self,
        role_data: dict[str, Any],
        profiles: list[dict[str, Any]],
        *,
        review_independence: str | None = None,
        on_saved: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(id="role-route-modal")
        self._role = str(role_data.get("role", "prover"))
        self._role_data = dict(role_data)
        self._profiles = list(profiles)
        self._review_independence = review_independence or "distinct_provider"
        self._steps: list[str] = list(role_data.get("steps") or [])
        self._on_saved = on_saved

    @property
    def tlmc_app(self) -> TlmcTerminalApp:
        return self.app  # type: ignore[return-value]

    def _profile_label(self, p: dict[str, Any]) -> str:
        name = str(p.get("name") or "")
        cli = str(p.get("coding_agent") or "-")
        pid = str(p.get("provider_id") or "-")
        mid = str(p.get("model_id") or "-")
        return f"{name} ({cli} · {pid} / {mid})"

    def compose(self) -> ComposeResult:
        tr = self.tlmc_app.translator
        rd = self._role_data
        can_disable = self._role not in ("prover", "reviewer")
        can_follow = self._role == "rework"
        follow_opts = [("None (use own steps)", "")] + [(r, r) for r in ROLE_NAMES if r != self._role]
        cur_follow = str(rd.get("follow_role") or "") if can_follow else ""
        cur_policy = str(rd.get("selection_policy") or SELECTION_POLICIES[0])
        if cur_policy not in SELECTION_POLICIES:
            cur_policy = SELECTION_POLICIES[0]
        prof_opts = [(self._profile_label(p), str(p.get("name"))) for p in self._profiles] or [("(no profiles)", "")]

        with Vertical(classes="modal-card"):
            yield Static(f"{tr.t('routing.editRole')}: {self._role}", classes="section-title")
            with Horizontal(classes="row gap-1"):
                yield Label(tr.t("routing.providerEnabled"))
                yield Switch(
                    value=True if not can_disable else bool(rd.get("enabled", True)),
                    id="role-enabled-switch",
                    disabled=not can_disable,
                )
            with Vertical(id="role-follow-group", classes="" if can_follow else "hidden"):
                yield Label(tr.t("routing.roleFollow"))
                yield Select(follow_opts, value=cur_follow, id="role-follow-select")

            eff_preview = " → ".join(rd.get("effective_steps") or []) or "-"
            yield Static(
                f"{tr.t('routing.roleEffectiveSteps')}: {eff_preview}",
                id="role-follow-preview",
                classes="card hidden",
                markup=False,
            )

            with Vertical(id="role-steps-editor"):
                yield Label(tr.t("routing.roleSteps"))
                yield DataTable(id="role-steps-table", cursor_type="row")
                with Horizontal(classes="row gap-1"):
                    yield Select(prof_opts, value=prof_opts[0][1], id="role-step-add-select")
                    yield Button(tr.t("routing.stepAdd"), id="role-step-add-btn")
                    yield Button(tr.t("routing.stepReplace"), id="role-step-replace-btn")
                    yield Button(tr.t("routing.stepUp"), id="role-step-up-btn")
                    yield Button(tr.t("routing.stepDown"), id="role-step-down-btn")
                    yield Button(tr.t("routing.stepRemove"), id="role-step-remove-btn", variant="error")

            yield Label(tr.t("routing.rolePolicy"))
            yield Select([(p, p) for p in SELECTION_POLICIES], value=cur_policy, id="role-policy-select")
            with Horizontal(classes="row gap-1"):
                yield Label(tr.t("routing.roleWeeklyMin"))
                yield Input(value=str(rd.get("weekly_min", 0.05)), id="role-weekly-min-input")
                yield Label(tr.t("routing.roleFiveHourMin"))
                yield Input(value=str(rd.get("five_hour_min", 0.05)), id="role-five-hour-min-input")
                yield Label(tr.t("routing.roleTimeoutHours"))
                yield Input(value=str(rd.get("timeout_hours", 2.0)), id="role-timeout-input")

            if self._role == "reviewer":
                yield Label(tr.t("routing.reviewIndependence"))
                indep_opts = [
                    ("distinct_provider", "distinct_provider"),
                    ("distinct_model", "distinct_model"),
                    ("none", "none"),
                ]
                cur_indep = self._review_independence if any(v == self._review_independence for _, v in indep_opts) else "distinct_provider"
                yield Select(indep_opts, value=cur_indep, id="role-review-independence-select")

            with Horizontal(classes="row gap-1"):
                yield Button(tr.t("common.cancel"), id="role-cancel-btn")
                yield Button(tr.t("common.save"), id="role-save-btn", variant="primary")

    def on_mount(self) -> None:
        tr = self.tlmc_app.translator
        tbl = self.query_one("#role-steps-table", DataTable)
        tbl.add_columns("#", tr.t("col.profile"))
        self._render_steps()
        self._sync_follow_ui()

    def _sync_follow_ui(self) -> None:
        if self._role != "rework":
            return
        follow_val = self.query_one("#role-follow-select", Select).value
        following = follow_val not in (Select.BLANK, "")
        editor = self.query_one("#role-steps-editor", Vertical)
        preview = self.query_one("#role-follow-preview", Static)
        if following:
            editor.add_class("hidden")
            preview.remove_class("hidden")
        else:
            editor.remove_class("hidden")
            preview.add_class("hidden")

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "role-follow-select":
            self._sync_follow_ui()

    def _render_steps(self) -> None:
        tbl = self.query_one("#role-steps-table", DataTable)
        prev = tbl.cursor_row
        tbl.clear()
        for idx, pname in enumerate(self._steps, start=1):
            slot = "Primary" if idx == 1 else f"Fallback #{idx - 1}"
            tbl.add_row(slot, pname, key=f"step-{idx - 1}")
        if tbl.row_count > 0:
            tbl.move_cursor(row=min(prev, tbl.row_count - 1))

    def _selected_step_index(self) -> int | None:
        tbl = self.query_one("#role-steps-table", DataTable)
        if tbl.row_count == 0:
            return None
        idx = tbl.cursor_row
        return idx if 0 <= idx < len(self._steps) else None

    def on_button_pressed(self, event: Button.Pressed) -> None:
        bid = event.button.id or ""
        if bid == "role-cancel-btn":
            self.dismiss(None)
        elif bid == "role-step-add-btn":
            val = self.query_one("#role-step-add-select", Select).value
            if val not in (Select.BLANK, ""):
                pname = str(val)
                if pname not in self._steps:
                    self._steps.append(pname)
                    self._render_steps()
        elif bid == "role-step-replace-btn":
            idx = self._selected_step_index()
            val = self.query_one("#role-step-add-select", Select).value
            if idx is not None and val not in (Select.BLANK, ""):
                self._steps[idx] = str(val)
                self._render_steps()
                self.query_one("#role-steps-table", DataTable).move_cursor(row=idx)
        elif bid == "role-step-up-btn":
            idx = self._selected_step_index()
            if idx is not None and idx > 0:
                self._steps[idx - 1], self._steps[idx] = self._steps[idx], self._steps[idx - 1]
                self._render_steps()
                self.query_one("#role-steps-table", DataTable).move_cursor(row=idx - 1)
        elif bid == "role-step-down-btn":
            idx = self._selected_step_index()
            if idx is not None and idx < len(self._steps) - 1:
                self._steps[idx + 1], self._steps[idx] = self._steps[idx], self._steps[idx + 1]
                self._render_steps()
                self.query_one("#role-steps-table", DataTable).move_cursor(row=idx + 1)
        elif bid == "role-step-remove-btn":
            idx = self._selected_step_index()
            if idx is not None:
                self._steps.pop(idx)
                self._render_steps()
        elif bid == "role-save-btn":
            self._submit()

    @work(exclusive=True)
    async def _submit(self) -> None:
        client = self.tlmc_app.api_client
        if client is None:
            return
        follow_role: str | None = None
        if self._role == "rework":
            follow_val = self.query_one("#role-follow-select", Select).value
            follow_role = None if follow_val in (Select.BLANK, "") else str(follow_val)
        policy_val = self.query_one("#role-policy-select", Select).value
        selection_policy = SELECTION_POLICIES[0] if policy_val is Select.BLANK else str(policy_val)
        try:
            weekly_min = float(self.query_one("#role-weekly-min-input", Input).value.strip())
            five_hour_min = float(self.query_one("#role-five-hour-min-input", Input).value.strip())
            timeout_hours = float(self.query_one("#role-timeout-input", Input).value.strip())
        except ValueError as exc:
            self.app.notify(f"Invalid numeric field: {exc}", severity="error")
            return

        payload: dict[str, Any] = {
            "enabled": True if self._role in ("prover", "reviewer") else self.query_one("#role-enabled-switch", Switch).value,
            "follow_role": follow_role,
            "steps": [] if follow_role else list(self._steps),
            "selection_policy": selection_policy,
            "weekly_min": weekly_min,
            "five_hour_min": five_hour_min,
            "timeout_hours": timeout_hours,
        }
        try:
            await client.api_json("PUT", f"roles/{self._role}", payload)
            if self._role == "reviewer":
                indep_val = self.query_one("#role-review-independence-select", Select).value
                if indep_val is not Select.BLANK and str(indep_val) != self._review_independence:
                    await client.api_json("PUT", "config", {"patch": {"review.independence": str(indep_val)}})
            self.app.notify(self.tlmc_app.translator.t("toast.saved"))
            if self._on_saved is not None:
                self._on_saved()
            self.dismiss(None)
        except ApiError as exc:
            self.app.notify(f"{exc.code}: {exc.detail}", severity="error")
