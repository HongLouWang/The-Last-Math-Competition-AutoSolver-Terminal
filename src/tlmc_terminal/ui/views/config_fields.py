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
    label_key: str = ""


@dataclass(frozen=True)
class DomainGroupDef:
    id: str
    title: str
    fields: tuple[FieldDef, ...]
    title_key: str = ""


DOMAIN_GROUPS: tuple[DomainGroupDef, ...] = (
    DomainGroupDef(
        id="concurrency",
        title="Concurrency & Pause",
        title_key="config.groupConcurrency",
        fields=(
            FieldDef("max_parallel", "Max Parallel Workers", "number", label_key="config.fieldMaxParallel"),
            FieldDef("adaptive_concurrency", "Adaptive Concurrency", "boolean", label_key="config.fieldAdaptiveConcurrency"),
            FieldDef("pause", "Config Pause Level", "enum", ("none", "drain", "stop"), label_key="config.fieldPause"),
        ),
    ),
    DomainGroupDef(
        id="review",
        title="Review Policy",
        title_key="config.groupReview",
        fields=(
            FieldDef("review.mode", "Review Mode", "enum", ("layered_with_prior", "layered_fresh", "gemini_only"), label_key="config.fieldReviewMode"),
            FieldDef("review.max_rounds", "Review Max Rounds", "number", label_key="config.fieldReviewMaxRounds"),
            FieldDef(
                "review.independence",
                "Review Independence",
                "enum",
                ("distinct_provider", "distinct_model", "none"),
                label_key="config.fieldReviewIndependence",
            ),
        ),
    ),
    DomainGroupDef(
        id="triage",
        title="Triage Policy",
        title_key="config.groupTriage",
        fields=(
            FieldDef("triage.batch_size", "Triage Batch Size", "number", label_key="config.fieldTriageBatchSize"),
        ),
    ),
    DomainGroupDef(
        id="submit_polling",
        title="Submission, Polling & Rework",
        title_key="config.groupSubmitPolling",
        fields=(
            FieldDef("dry_run", "Dry Run (Simulate Submissions)", "boolean", label_key="config.fieldDryRun"),
            FieldDef("submit.mode", "Submit Mode", "enum", ("manual", "auto"), label_key="config.fieldSubmitMode"),
            FieldDef("submit.max_prs_per_hour", "Max PRs / Hour", "number", label_key="config.fieldMaxPrsPerHour"),
            FieldDef("pr_tracker.poll_minutes", "PR Tracker Poll (min)", "number", label_key="config.fieldPrTrackerPoll"),
            FieldDef("resumer.interval_seconds", "Resumer Interval (s)", "number", label_key="config.fieldResumerInterval"),
            FieldDef("accounts.quota_cache_seconds", "Quota Cache Seconds", "number", label_key="config.fieldQuotaCacheSeconds"),
            FieldDef("submit.recheck_upstream", "Recheck Upstream Before Submit", "boolean", advanced=True, label_key="config.fieldRecheckUpstream"),
            FieldDef("resumer.max_crash_retries", "Max Crash Retries", "number", advanced=True, label_key="config.fieldMaxCrashRetries"),
            FieldDef("resumer.unknown_reset_probe_minutes", "Unknown Reset Probe (min)", "number", advanced=True, label_key="config.fieldUnknownResetProbe"),
            FieldDef("rework.mode", "Rework Approval Mode", "nullable_enum", ("auto", "manual"), nullable=True, advanced=True, label_key="config.fieldReworkMode"),
            FieldDef("rework.detect", "Rework Detection", "enum", ("closed", "changes_requested", "both"), advanced=True, label_key="config.fieldReworkDetect"),
            FieldDef("rework.resubmit_strategy", "Resubmit Strategy", "enum", ("new_pr", "update_or_new", "reopen"), advanced=True, label_key="config.fieldReworkStrategy"),
            FieldDef("rework.max_submissions_per_problem", "Rework Max Submissions", "number", advanced=True, label_key="config.fieldReworkMaxSub"),
            FieldDef("rework.poll_minutes", "Rework Poll (min)", "number", advanced=True, label_key="config.fieldReworkPoll"),
        ),
    ),
)

EDITABLE_FIELDS: tuple[FieldDef, ...] = tuple(f for g in DOMAIN_GROUPS for f in g.fields)

PROTECTED_FIELDS: tuple[FieldDef, ...] = (
    FieldDef("isolation.enabled", "Isolation Enabled", "boolean", protected=True, label_key="config.fieldIsolationEnabled"),
    FieldDef("isolation.triage", "Isolation Triage", "boolean", protected=True, advanced=True, label_key="config.fieldIsolationTriage"),
    FieldDef("isolation.resolve", "Isolation Resolve", "boolean", protected=True, advanced=True, label_key="config.fieldIsolationResolve"),
    FieldDef("isolation.filesystem", "Isolation Filesystem", "boolean", protected=True, advanced=True, label_key="config.fieldIsolationFilesystem"),
    FieldDef("isolation.network", "Isolation Network", "boolean", protected=True, advanced=True, label_key="config.fieldIsolationNetwork"),
    FieldDef("isolation.block_configured_repos", "Block Configured Repos", "boolean", protected=True, advanced=True, label_key="config.fieldIsolationBlockRepos"),
    FieldDef("isolation.blocked_urls", "Blocked URLs", "string_list", protected=True, advanced=True, label_key="config.fieldIsolationBlockedUrls"),
    FieldDef("isolation.extra_blocked_paths", "Extra Blocked Paths", "string_list", protected=True, advanced=True, label_key="config.fieldIsolationExtraPaths"),
    FieldDef("upstream_repo", "Upstream Repo", "string", protected=True, advanced=True, label_key="config.fieldUpstreamRepo"),
    FieldDef("lean.toolchain", "Lean Toolchain", "string", protected=True, advanced=True, label_key="config.fieldLeanToolchain"),
    FieldDef("lean.mathlib_tag", "Mathlib Tag", "string", protected=True, advanced=True, label_key="config.fieldLeanMathlibTag"),
    FieldDef("lean.build_semaphore", "Lean Build Semaphore", "number", protected=True, advanced=True, label_key="config.fieldLeanBuildSemaphore"),
    FieldDef("accounts.refresh_interval_seconds", "Accounts Refresh Interval (s)", "number", protected=True, advanced=True, label_key="config.fieldAcctRefreshInterval"),
    FieldDef("accounts.refresh_lead_seconds", "Accounts Refresh Lead (s)", "number", protected=True, advanced=True, label_key="config.fieldAcctRefreshLead"),
    FieldDef("accounts.rate_limit_cooldown_seconds", "Rate Limit Cooldown (s)", "number", protected=True, advanced=True, label_key="config.fieldRateLimitCooldown"),
    FieldDef("accounts.rate_limit_max_cooldown_seconds", "Rate Limit Max Cooldown (s)", "number", protected=True, advanced=True, label_key="config.fieldRateLimitMaxCooldown"),
    FieldDef("control.read_workers", "Control Read Workers", "number", protected=True, advanced=True, label_key="config.fieldControlReadWorkers"),
    FieldDef("control.max_reply_bytes", "Control Max Reply Bytes", "number", protected=True, advanced=True, label_key="config.fieldControlMaxReplyBytes"),
    FieldDef("control.stream_maxlen", "Control Stream Maxlen", "number", protected=True, advanced=True, label_key="config.fieldControlStreamMaxlen"),
    FieldDef("control.clock_skew_seconds", "Control Clock Skew (s)", "number", protected=True, advanced=True, label_key="config.fieldControlClockSkew"),
)
