"""Typed API payload contracts aligned 1:1 with Dashboard Server and Frontend."""

from __future__ import annotations

import re
from typing import Any, Literal, TypedDict

ThemeMode = Literal["dark", "light", "system"]
ResolvedTheme = Literal["dark", "light"]
LocaleCode = Literal["en", "zh"]
PauseLevel = Literal["none", "drain", "stop"]
TlsMode = Literal["strict", "custom_ca", "pinned_sha256"]
ArtifactKind = Literal["pdf", "lean", "latex", "markdown", "json", "text"]

CodingAgentId = Literal["zcode", "opencode", "mcode", "agy", "claudecode", "codex"]
AccountProviderId = Literal[
    "agy",
    "claude_sub",
    "codex_sub",
    "zai",
    "minimax",
    "openai_compat",
    "anthropic_compat",
    "gemini_api",
    "github",
]

CODING_AGENT_IDS: tuple[str, ...] = ("zcode", "opencode", "mcode", "agy", "claudecode", "codex")
ACCOUNT_PROVIDER_IDS: tuple[str, ...] = (
    "agy",
    "claude_sub",
    "codex_sub",
    "zai",
    "minimax",
    "openai_compat",
    "anthropic_compat",
    "gemini_api",
    "github",
)
OPEN_ACCOUNT_PROVIDERS: tuple[str, ...] = (
    "zai",
    "minimax",
    "openai_compat",
    "anthropic_compat",
    "gemini_api",
)
PROPRIETARY_AGENT_PROVIDERS: dict[str, str] = {
    "agy": "agy",
    "claudecode": "claude_sub",
    "codex": "codex_sub",
}
NATIVE_THINKING_EFFORTS: dict[str, tuple[str, ...]] = {
    "agy": ("none", "low", "medium", "high", "xhigh", "max"),
    "claudecode": ("low", "medium", "high", "xhigh", "max"),
    "codex": ("none", "minimal", "low", "medium", "high", "xhigh"),
    "zcode": ("none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra_high"),
    "mcode": ("off", "minimal", "low", "medium", "high", "xhigh", "max"),
    "opencode": ("none", "minimal", "low", "medium", "high", "xhigh", "max"),
}
AGY_TIER_SUFFIX_RE = re.compile(r"-(none|low|medium|high|xhigh|max)$", re.IGNORECASE)


def agy_model_has_tier_suffix(model: str) -> bool:
    return bool(AGY_TIER_SUFFIX_RE.search(model.strip()))


class ProbeStatus(TypedDict, total=False):
    configured: bool
    ok: bool
    schema_present: bool
    error_type: str | None


class HealthPayload(TypedDict, total=False):
    status: str
    service: str
    timestamp_utc: str
    postgres: ProbeStatus
    redis: ProbeStatus


class RunningTaskSummary(TypedDict):
    id: str
    problem_id: str
    state: str
    round: int
    pause_reason: str | None
    alive: bool


class StatusPayload(TypedDict):
    effective_pause: PauseLevel
    config_pause: str
    redis_pause: str
    dry_run: bool
    problems: dict[str, int]
    tasks: dict[str, int]
    running: list[RunningTaskSummary]


class QuotaReading(TypedDict):
    window: str
    remaining: float
    reset_at: str | None


class QuotaRoleInfo(TypedDict, total=False):
    provider: str
    ok: bool
    reason: str | None
    error: str
    weekly_min: float
    five_hour_min: float
    readings: list[QuotaReading]


class QuotaAccountItem(TypedDict, total=False):
    name: str
    provider: str
    status: str
    roles: list[str]
    active_leases: int
    max_concurrent: int
    day_tokens: int
    daily_token_limit: int | None
    week_tokens: int
    weekly_token_limit: int | None
    readings: list[QuotaReading]


class QuotaPayload(TypedDict, total=False):
    mode: Literal["single_account", "managed"]
    roles: dict[str, QuotaRoleInfo]
    accounts: list[QuotaAccountItem]
    slots: dict[str, int]


class ProblemListItem(TypedDict, total=False):
    id: str
    local_status: str
    upstream_status: str
    first_solver: str | None
    triage_score: float | None
    triage_notes: dict[str, Any] | None
    unprovable_category: str | None
    rework_max_submissions: int | None
    submissions: int
    foreign_open_prs: list[dict[str, Any]]
    last_synced_at: str | None


class RejectionSummary(TypedDict, total=False):
    id: int
    submission_id: int
    kind: str
    category: str | None
    summary: str | None
    action_items: list[str]
    status: str
    detected_at: str | None


class SubmissionSummary(TypedDict, total=False):
    id: int
    task_id: str
    problem_id: str
    branch: str
    pr_number: int | None
    pr_url: str | None
    pr_state: str
    attempt_no: int
    rework_of_submission_id: int | None
    comments_count: int
    rejection: RejectionSummary | None
    last_polled_at: str | None
    merged_at: str | None
    closed_at: str | None
    created_at: str | None


class ProblemTaskSummary(TypedDict, total=False):
    id: str
    state: str
    outcome: str | None
    round: int
    prover_model: str | None
    submit_approved: bool
    rework_of_submission_id: int | None
    pause_reason: str | None
    created_at: str | None
    finished_at: str | None


class ProblemDetailPayload(ProblemListItem, total=False):
    statement_md: str
    statement_truncated: bool
    effective_rework_limit: int
    created_at: str | None
    updated_at: str | None
    tasks: list[ProblemTaskSummary]
    submissions: list[SubmissionSummary]
    rejections: list[RejectionSummary]


class TaskListItem(TypedDict, total=False):
    id: str
    problem_id: str
    state: str
    outcome: str | None
    round: int
    prover_profile: str | None
    prover_coding_agent: str | None
    prover_provider: str | None
    prover_model: str | None
    prover_thinking_effort: str | None
    submit_approved: bool
    rework_of_submission_id: int | None
    pause_reason: str | None
    crash_count: int
    alive: bool
    created_at: str | None
    updated_at: str | None
    finished_at: str | None


class TaskRoundItem(TypedDict, total=False):
    id: int
    n: int
    status: str
    check_result: dict[str, Any] | None
    reviewer_profile: str | None
    reviewer_coding_agent: str | None
    reviewer_provider: str | None
    reviewer_model: str | None
    reviewer_thinking_effort: str | None
    review_verdict: dict[str, Any] | None
    started_at: str | None
    finished_at: str | None


class TaskDetailPayload(TaskListItem, total=False):
    resume_stage: str | None
    resume_after: str | None
    rework_context: str | None
    rounds: list[TaskRoundItem]
    submission: dict[str, Any] | None
    events: list[dict[str, Any]]


class PrDetailPayload(SubmissionSummary, total=False):
    submission_dir: str
    commit_sha: str | None
    pr_comments: list[dict[str, Any]]
    history: list[dict[str, Any]]


class ConfigSchemaPayload(TypedDict, total=False):
    editable: list[str]
    protected: list[str]
    settings_schema: dict[str, Any]
    agent_capabilities: dict[str, Any]


class ConfigRevisionItem(TypedDict, total=False):
    id: int
    ts: str | None
    actor: str
    diff: dict[str, list[Any]]


class ReworkSettingsPayload(TypedDict, total=False):
    settings: dict[str, Any]
    rejections: dict[str, int]


class EventItem(TypedDict, total=False):
    id: int
    task_id: str | None
    problem_id: str | None
    type: str
    payload: dict[str, Any]
    ts: str | None


class EventsListPayload(TypedDict, total=False):
    items: list[EventItem]
    next_after_id: int


class AgentProfileSpec(TypedDict, total=False):
    coding_agent: CodingAgentId
    account_provider: str | None
    model: str
    thinking_effort: str | None
    disable_thinking_effort: bool
    reasoning_level: str | None
    effort: str | None


class RoleFallbackSpec(TypedDict, total=False):
    profile: str | None
    cli: CodingAgentId
    account_provider: str | None
    model: str
    thinking_effort: str | None
    disable_thinking_effort: bool
    reasoning_level: str | None
    effort: str | None


class AccountSummary(TypedDict, total=False):
    id: str
    name: str
    provider: str
    subject: str | None
    roles: list[str]
    compatible_agents: list[str]
    priority: int
    status: str
    status_reason: str | None
    cooldown_until: str | None
    consecutive_rate_limits: int
    max_concurrent: int
    active_leases: int
    weekly_min: float | None
    five_hour_min: float | None
    daily_token_limit: int | None
    weekly_token_limit: int | None
    daily_request_limit: int | None
    day_tokens: int
    week_tokens: int
    day_requests: int
    token_expires_at: str | None
    last_refreshed_at: str | None
    last_quota_at: str | None
    last_used_at: str | None
    created_at: str | None
    metadata: dict[str, Any] | None
    readings: list[dict[str, Any]]


class AccountDetailPayload(TypedDict, total=False):
    account: AccountSummary
    snapshots: list[dict[str, Any]]
    pinned_tasks: int
    recent_events: list[EventItem]


class AccountsListPayload(TypedDict, total=False):
    mode: Literal["single_account", "managed"]
    accounts: list[AccountSummary]


class ArtifactEntry(TypedDict):
    path: str
    size_bytes: int
    kind: ArtifactKind


class ArtifactListPayload(TypedDict):
    task_id: str
    source: str
    available_sources: list[str]
    items: list[ArtifactEntry]


class ArtifactTextPayload(TypedDict):
    task_id: str
    source: str
    path: str
    size_bytes: int
    truncated: bool
    content: str


class UnprovableReportPayload(TypedDict):
    problem_id: str
    path: str
    content: str
    truncated: bool


class AgentRunSummary(TypedDict, total=False):
    id: int
    task_id: str | None
    problem_id: str | None
    round_n: int | None
    account_id: str | None
    account_name: str | None
    agent: str
    coding_agent: str | None
    account_provider: str | None
    model: str | None
    thinking_effort: str | None
    role: str
    session_id: str | None
    exit_code: int | None
    timed_out: bool
    failure_kind: str | None
    failure_code: str | None
    input_tokens: int | None
    output_tokens: int | None
    started_at: str | None
    ended_at: str | None
    archived: bool
    step_count: int


class AgentRunsPayload(TypedDict):
    items: list[AgentRunSummary]
    total: int
    limit: int
    offset: int


class AgentStepItem(TypedDict):
    id: int
    step_idx: int
    kind: str
    content: str
    truncated: bool
    ts: str | None


class AgentStepsPayload(TypedDict):
    run: AgentRunSummary
    items: list[AgentStepItem]
    total: int
    limit: int
    offset: int


class CtxSearchHit(TypedDict):
    run_id: int
    step_idx: int
    kind: str
    agent: str
    role: str
    problem_id: str | None
    task_id: str | None
    round_n: int | None
    snippet: str


class CtxSearchPayload(TypedDict):
    items: list[CtxSearchHit]


class SystemHealthPayload(TypedDict):
    supervisor_available: bool
    daemons: list[dict[str, Any]]
    redis: dict[str, Any]


class SyncRunsPayload(TypedDict):
    items: list[dict[str, Any]]
    total: int
    limit: int
    offset: int


class AuthSessionsPayload(TypedDict):
    items: list[dict[str, Any]]


class AuditLogsPayload(TypedDict):
    items: list[dict[str, Any]]
    total: int
    limit: int
    offset: int
