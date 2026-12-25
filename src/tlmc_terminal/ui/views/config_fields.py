"""Complete 60+ editable and protected configuration field registry aligned with Frontend configFields.ts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from tlmc_terminal.types import CODING_AGENT_IDS

ConfigFieldType = Literal[
    "number",
    "nullable_number",
    "boolean",
    "string",
    "enum",
    "nullable_enum",
    "fallbacks",
    "string_list",
]


@dataclass(frozen=True)
class FieldDef:
    path: str
    label: str
    field_type: ConfigFieldType
    options: tuple[str, ...] = ()
    nullable: bool = False
    protected: bool = False
    advanced: bool = False


@dataclass(frozen=True)
class DomainGroupDef:
    id: str
    title: str
    fields: tuple[FieldDef, ...]


CLI_OPTIONS = CODING_AGENT_IDS
SELECTION_POLICY_OPTIONS = ("earliest_reset_balanced", "most_headroom", "priority_drain")

DOMAIN_GROUPS: tuple[DomainGroupDef, ...] = (
    DomainGroupDef(
        id="concurrency",
        title="Concurrency & Pause",
        fields=(
            FieldDef("max_parallel", "Max Parallel Workers", "number"),
            FieldDef("adaptive_concurrency", "Adaptive Concurrency", "boolean"),
            FieldDef("pause", "Config Pause Level", "enum", ("none", "drain", "stop")),
        ),
    ),
    DomainGroupDef(
        id="triage",
        title="Triage",
        fields=(
            FieldDef("triage.enabled", "Triage Enabled", "boolean"),
            FieldDef("triage.batch_size", "Triage Batch Size", "number"),
            FieldDef("triage.profile", "Triage Agent Profile", "string", nullable=True),
            FieldDef("triage.cli", "Triage CLI", "enum", CLI_OPTIONS, advanced=True),
            FieldDef("triage.model", "Triage Model", "string", advanced=True),
            FieldDef("triage.thinking_effort", "Triage Thinking Effort", "string", nullable=True, advanced=True),
            FieldDef("triage.reasoning_level", "Triage Reasoning Level", "string", advanced=True),
            FieldDef("triage.effort", "Triage Effort", "string", nullable=True, advanced=True),
            FieldDef("triage.selection_policy", "Triage Selection Policy", "nullable_enum", SELECTION_POLICY_OPTIONS, nullable=True, advanced=True),
            FieldDef("triage.fallbacks", "Triage Fallbacks", "fallbacks", advanced=True),
        ),
    ),
    DomainGroupDef(
        id="models_review",
        title="Models & Review Policy",
        fields=(
            FieldDef("prover.profile", "Prover Agent Profile", "string", nullable=True),
            FieldDef("prover.model", "Prover Model", "string"),
            FieldDef("reviewer.profile", "Reviewer Agent Profile", "string", nullable=True),
            FieldDef("reviewer.model", "Reviewer Model", "string"),
            FieldDef("review.mode", "Review Mode", "enum", ("layered_with_prior", "layered_fresh", "gemini_only")),
            FieldDef("review.max_rounds", "Review Max Rounds", "number"),
            FieldDef("prover.cli", "Prover CLI", "enum", CLI_OPTIONS, advanced=True),
            FieldDef("prover.thinking_effort", "Prover Thinking Effort", "string", nullable=True, advanced=True),
            FieldDef("prover.reasoning_level", "Prover Reasoning Level", "string", advanced=True),
            FieldDef("prover.effort", "Prover Effort", "string", nullable=True, advanced=True),
            FieldDef("prover.timeout_hours", "Prover Timeout (h)", "number", advanced=True),
            FieldDef("prover.session_db_per_task", "Prover Session DB Per Task", "boolean", advanced=True),
            FieldDef("prover.selection_policy", "Prover Selection Policy", "nullable_enum", SELECTION_POLICY_OPTIONS, nullable=True, advanced=True),
            FieldDef("prover.fallbacks", "Prover Fallbacks", "fallbacks", advanced=True),
            FieldDef("reviewer.cli", "Reviewer CLI", "enum", CLI_OPTIONS, advanced=True),
            FieldDef("reviewer.thinking_effort", "Reviewer Thinking Effort", "string", nullable=True, advanced=True),
            FieldDef("reviewer.reasoning_level", "Reviewer Reasoning Level", "string", nullable=True, advanced=True),
            FieldDef("reviewer.effort", "Reviewer Effort", "string", nullable=True, advanced=True),
            FieldDef("reviewer.timeout_hours", "Reviewer Timeout (h)", "number", advanced=True),
            FieldDef("reviewer.isolated_project", "Reviewer Isolated Project", "boolean", advanced=True),
            FieldDef("reviewer.selection_policy", "Reviewer Selection Policy", "nullable_enum", SELECTION_POLICY_OPTIONS, nullable=True, advanced=True),
            FieldDef("reviewer.fallbacks", "Reviewer Fallbacks", "fallbacks", advanced=True),
            FieldDef("review.require_distinct_provider", "Require Distinct Provider", "boolean", advanced=True),
        ),
    ),
    DomainGroupDef(
        id="quota",
        title="Quota Thresholds",
        fields=(
            FieldDef("quota.weekly_min", "Quota Weekly Min", "number"),
            FieldDef("quota.five_hour_min", "Quota 5h Min", "number"),
            FieldDef("quota.cache_seconds", "Quota Cache Seconds", "number", advanced=True),
            FieldDef("quota.triage.weekly_min", "Triage Weekly Min", "nullable_number", nullable=True, advanced=True),
            FieldDef("quota.triage.five_hour_min", "Triage 5h Min", "nullable_number", nullable=True, advanced=True),
            FieldDef("quota.prover.weekly_min", "Prover Weekly Min", "nullable_number", nullable=True, advanced=True),
            FieldDef("quota.prover.five_hour_min", "Prover 5h Min", "nullable_number", nullable=True, advanced=True),
            FieldDef("quota.reviewer.weekly_min", "Reviewer Weekly Min", "nullable_number", nullable=True, advanced=True),
            FieldDef("quota.reviewer.five_hour_min", "Reviewer 5h Min", "nullable_number", nullable=True, advanced=True),
        ),
    ),
    DomainGroupDef(
        id="submit_polling",
        title="Submission, Polling & Rework",
        fields=(
            FieldDef("dry_run", "Dry Run (Simulate Submissions)", "boolean"),
            FieldDef("submit.mode", "Submit Mode", "enum", ("manual", "auto")),
            FieldDef("submit.max_prs_per_hour", "Max PRs / Hour", "number"),
            FieldDef("pr_tracker.poll_minutes", "PR Tracker Poll (min)", "number"),
            FieldDef("resumer.interval_seconds", "Resumer Interval (s)", "number"),
            FieldDef("submit.recheck_upstream", "Recheck Upstream Before Submit", "boolean", advanced=True),
            FieldDef("resumer.max_crash_retries", "Max Crash Retries", "number", advanced=True),
            FieldDef("resumer.unknown_reset_probe_minutes", "Unknown Reset Probe (min)", "number", advanced=True),
            FieldDef("rework.enabled", "Rework Enabled", "boolean", advanced=True),
            FieldDef("rework.mode", "Rework Approval Mode", "nullable_enum", ("auto", "manual"), nullable=True, advanced=True),
            FieldDef("rework.detect", "Rework Detection", "enum", ("closed", "changes_requested", "both"), advanced=True),
            FieldDef("rework.resubmit_strategy", "Resubmit Strategy", "enum", ("new_pr", "update_or_new", "reopen"), advanced=True),
            FieldDef("rework.max_submissions_per_problem", "Rework Max Submissions", "number", advanced=True),
            FieldDef("rework.poll_minutes", "Rework Poll (min)", "number", advanced=True),
        ),
    ),
)

EDITABLE_FIELDS: tuple[FieldDef, ...] = tuple(f for g in DOMAIN_GROUPS for f in g.fields)

PROTECTED_FIELDS: tuple[FieldDef, ...] = (
    FieldDef("isolation.enabled", "Isolation Enabled", "boolean", protected=True),
    FieldDef("isolation.triage", "Isolation Triage", "boolean", protected=True, advanced=True),
    FieldDef("isolation.resolve", "Isolation Resolve", "boolean", protected=True, advanced=True),
    FieldDef("isolation.filesystem", "Isolation Filesystem", "boolean", protected=True, advanced=True),
    FieldDef("isolation.network", "Isolation Network", "boolean", protected=True, advanced=True),
    FieldDef("isolation.block_configured_repos", "Block Configured Repos", "boolean", protected=True, advanced=True),
    FieldDef("isolation.blocked_urls", "Blocked URLs", "string_list", protected=True, advanced=True),
    FieldDef("isolation.extra_blocked_paths", "Extra Blocked Paths", "string_list", protected=True, advanced=True),
    FieldDef("github_id", "GitHub ID", "string", protected=True, advanced=True),
    FieldDef("fork_repo", "Fork Repo", "string", protected=True, advanced=True),
    FieldDef("upstream_repo", "Upstream Repo", "string", protected=True, advanced=True),
    FieldDef("lean.toolchain", "Lean Toolchain", "string", protected=True, advanced=True),
    FieldDef("lean.mathlib_tag", "Mathlib Tag", "string", protected=True, advanced=True),
    FieldDef("lean.build_semaphore", "Lean Build Semaphore", "number", protected=True, advanced=True),
    FieldDef("quota.glm_token_source", "GLM Token Source", "enum", ("sk_json",), protected=True, advanced=True),
    FieldDef("quota.glm_auth_header", "GLM Auth Header", "enum", ("raw", "bearer"), protected=True, advanced=True),
    FieldDef("quota.glm_base_url", "GLM Base URL", "string", protected=True, advanced=True),
    FieldDef("accounts.selection_policy", "Accounts Selection Policy", "enum", SELECTION_POLICY_OPTIONS, protected=True, advanced=True),
    FieldDef("accounts.refresh_interval_seconds", "Accounts Refresh Interval (s)", "number", protected=True, advanced=True),
    FieldDef("accounts.refresh_lead_seconds", "Accounts Refresh Lead (s)", "number", protected=True, advanced=True),
    FieldDef("accounts.rate_limit_cooldown_seconds", "Rate Limit Cooldown (s)", "number", protected=True, advanced=True),
    FieldDef("accounts.rate_limit_max_cooldown_seconds", "Rate Limit Max Cooldown (s)", "number", protected=True, advanced=True),
    FieldDef("accounts.github_min_remaining", "GitHub Min Remaining", "number", protected=True, advanced=True),
    FieldDef("control.read_workers", "Control Read Workers", "number", protected=True, advanced=True),
    FieldDef("control.max_reply_bytes", "Control Max Reply Bytes", "number", protected=True, advanced=True),
    FieldDef("control.stream_maxlen", "Control Stream Maxlen", "number", protected=True, advanced=True),
    FieldDef("control.clock_skew_seconds", "Control Clock Skew (s)", "number", protected=True, advanced=True),
)
