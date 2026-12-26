"""Slimmed editable and protected static configuration field registry aligned with Stage 2 config_store.py."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

ConfigFieldType = Literal[
    "number",
    "nullable_number",
    "boolean",
    "string",
    "enum",
    "nullable_enum",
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


DOMAIN_GROUPS: tuple[DomainGroupDef, ...] = (
    DomainGroupDef(
        id="concurrency",
        title="Concurrency & Pause",
        fields=(
            FieldDef("max_parallel", "Max Parallel Workers", "number"),
            FieldDef("adaptive_concurrency", "Adaptive Concurrency", "boolean"),
            FieldDef("pause", "Config Pause Level", "enum", ("none", "drain", "stop")),
            FieldDef("triage.batch_size", "Triage Batch Size", "number"),
        ),
    ),
    DomainGroupDef(
        id="review",
        title="Review Policy",
        fields=(
            FieldDef("review.mode", "Review Mode", "enum", ("layered_with_prior", "layered_fresh", "gemini_only")),
            FieldDef("review.max_rounds", "Review Max Rounds", "number"),
            FieldDef(
                "review.independence",
                "Review Independence",
                "enum",
                ("distinct_provider", "distinct_model", "none"),
            ),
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
            FieldDef("accounts.quota_cache_seconds", "Quota Cache Seconds", "number", advanced=True),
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
    FieldDef("upstream_repo", "Upstream Repo", "string", protected=True, advanced=True),
    FieldDef("lean.toolchain", "Lean Toolchain", "string", protected=True, advanced=True),
    FieldDef("lean.mathlib_tag", "Mathlib Tag", "string", protected=True, advanced=True),
    FieldDef("lean.build_semaphore", "Lean Build Semaphore", "number", protected=True, advanced=True),
    FieldDef("accounts.refresh_interval_seconds", "Accounts Refresh Interval (s)", "number", protected=True, advanced=True),
    FieldDef("accounts.refresh_lead_seconds", "Accounts Refresh Lead (s)", "number", protected=True, advanced=True),
    FieldDef("accounts.rate_limit_cooldown_seconds", "Rate Limit Cooldown (s)", "number", protected=True, advanced=True),
    FieldDef("accounts.rate_limit_max_cooldown_seconds", "Rate Limit Max Cooldown (s)", "number", protected=True, advanced=True),
    FieldDef("control.read_workers", "Control Read Workers", "number", protected=True, advanced=True),
    FieldDef("control.max_reply_bytes", "Control Max Reply Bytes", "number", protected=True, advanced=True),
    FieldDef("control.stream_maxlen", "Control Stream Maxlen", "number", protected=True, advanced=True),
    FieldDef("control.clock_skew_seconds", "Control Clock Skew (s)", "number", protected=True, advanced=True),
)
