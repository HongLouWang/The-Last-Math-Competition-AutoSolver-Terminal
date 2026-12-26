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
ProviderKind = Literal["subscription", "metered_api"]
ProviderProtocol = Literal[
    "agy",
    "claude_sub",
    "codex_sub",
    "zai_sub",
    "minimax_sub",
    "cli_native",
    "openai_chat",
    "openai_responses",
    "anthropic_messages",
    "gemini",
]
AuthMethod = Literal["cli_oauth", "coding_plan_key", "api_key"]
RoleName = Literal["triage", "prover", "reviewer", "rework"]
SelectionPolicy = Literal["earliest_reset_balanced", "most_headroom", "priority_drain"]
ReviewIndependence = Literal["distinct_provider", "distinct_model", "none"]

CODING_AGENT_IDS: tuple[str, ...] = ("zcode", "opencode", "mcode", "agy", "claudecode", "codex")
BUILTIN_SUBSCRIPTION_PROVIDER_IDS: tuple[str, ...] = (
    "agy",
    "claude_sub",
    "codex_sub",
    "zai_sub",
    "minimax_sub",
)
METERED_WIRE_PROTOCOLS: tuple[str, ...] = ("openai_chat", "openai_responses", "anthropic_messages", "gemini")
PROVIDER_PROTOCOLS: tuple[str, ...] = METERED_WIRE_PROTOCOLS
TASK_STATES: tuple[str, ...] = (
    "QUEUED",
    "PROVING",
    "CHECKING",
    "REVIEWING",
    "READY_TO_SUBMIT",
    "SUBMITTED",
    "PAUSED_QUOTA",
    "PAUSED_MANUAL",
    "CRASHED",
    "UNPROVABLE",
    "FAILED_BUDGET",
    "FAILED_CRASH",
    "ABORTED",
)
PROBLEM_LOCAL_STATUSES: tuple[str, ...] = (
    "available",
    "in_progress",
    "ready_to_submit",
    "submitted",
    "merged",
    "pr_closed",
    "resubmit_exhausted",
    "unprovable",
    "solved_upstream",
)
ROLE_NAMES: tuple[str, ...] = ("triage", "prover", "reviewer", "rework")
SELECTION_POLICIES: tuple[str, ...] = ("earliest_reset_balanced", "most_headroom", "priority_drain")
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


def parse_nullable_rate(raw: str) -> float | None:
    """Parse a per-1M-token USD pricing input preserving explicit 0.0 (Free) vs blank None (Fallback)."""
    cleaned = raw.strip()
    if cleaned == "":
        return None
    val = float(cleaned)
    if val < 0:
        raise ValueError("rate must be non-negative")
    return val


def format_nullable_rate(val: float | None) -> str:
    """Format a nullable USD/1M rate for modal input fields: None -> '', 0.0 -> '0', float -> compact string."""
    if val is None:
        return ""
    if val == 0.0:
        return "0"
    return f"{val:g}"


def format_rate_cell(val: float | None) -> str:
    """Format a nullable USD/1M rate for table display: None -> 'Fallback', 0.0 -> '$0 (Free)'."""
    if val is None:
        return "Fallback"
    if val == 0.0:
        return "$0 (Free)"
    return f"${val:g}"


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
    provider_id: str
    provider_kind: ProviderKind
    auth_method: AuthMethod
    provider: str
    status: str
    roles: list[str]
    active_leases: int
    max_concurrent: int
    day_tokens: int
    daily_token_limit: int | None
    week_tokens: int
    weekly_token_limit: int | None
    day_cost_usd: float
    week_cost_usd: float
    daily_budget_usd: float | None
    weekly_budget_usd: float | None
    readings: list[QuotaReading]


class QuotaPayload(TypedDict, total=False):
    mode: Literal["single_account", "managed"]
    roles: dict[str, QuotaRoleInfo]
    accounts: list[QuotaAccountItem]
    slots: dict[str, int]


class ProviderModelItem(TypedDict, total=False):
    provider_id: str
    model_id: str
    display_name: str | None
    input_per_1m_usd: float | None
    output_per_1m_usd: float | None
    cache_hit_per_1m_usd: float | None
    cache_miss_per_1m_usd: float | None
    cache_write_30m_per_1m_usd: float | None
    cache_write_12h_per_1m_usd: float | None
    source: str


class ProviderItem(TypedDict, total=False):
    id: str
    display_name: str
    kind: ProviderKind
    is_builtin: bool
    protocol: ProviderProtocol
    base_url: str | None
    custom_headers: dict[str, str]
    enabled: bool
    created_at: str | None
    updated_at: str | None
    models: list[ProviderModelItem]
    accounts_count: int
    profiles_count: int


class ProvidersListPayload(TypedDict):
    items: list[ProviderItem]


class ProfileItem(TypedDict, total=False):
    name: str
    coding_agent: CodingAgentId
    provider_id: str
    provider_kind: ProviderKind
    model_id: str
    thinking_effort: str | None
    description: str | None
    allowed_accounts: list[str]
    referenced_by_roles: list[str]


class ProfilesListPayload(TypedDict):
    items: list[ProfileItem]


class RoleRouteItem(TypedDict, total=False):
    role: RoleName
    enabled: bool
    follow_role: str | None
    steps: list[str]
    effective_steps: list[str]
    selection_policy: SelectionPolicy
    weekly_min: float
    five_hour_min: float
    timeout_hours: float
    extra_options: dict[str, Any]
    available_slots: int


class RolesListPayload(TypedDict):
    items: list[RoleRouteItem]


class RoutingCapabilitiesPayload(TypedDict, total=False):
    agents: dict[str, Any]
    builtin_providers: list[dict[str, Any]]
    metered_presets: list[dict[str, Any]]


class GitHubAccountItem(TypedDict, total=False):
    id: str
    name: str
    github_id: str
    fork_repo: str | None
    can_sync: bool
    can_submit: bool
    priority: int
    max_concurrent: int
    active_leases: int
    min_remaining_ratio: float
    status: str
    status_reason: str | None
    cooldown_until: str | None
    rate_limit_remaining: int | None
    rate_limit_limit: int | None
    rate_limit_reset_at: str | None
    last_checked_at: str | None
    last_used_at: str | None
    created_at: str | None


class GitHubAccountsListPayload(TypedDict):
    upstream_repo: str
    items: list[GitHubAccountItem]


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
    last_prover_model: str | None
    pinned_profile_name: str | None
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
    affinity_account_id: str | None
    affinity_provider_id: str | None
    affinity_coding_agent: str | None
    affinity_session_id: str | None
    pinned_profile_name: str | None
    pinned_account_id: str | None
    last_prover_provider_id: str | None
    last_prover_coding_agent: str | None
    last_prover_model: str | None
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
    reviewer_agent_profile: str | None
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


class AccountSummary(TypedDict, total=False):
    id: str
    name: str
    provider_id: str
    provider_kind: ProviderKind
    auth_method: AuthMethod
    region: str | None
    compatible_agents: list[str]
    subject: str | None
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
    daily_budget_usd: float | None
    weekly_budget_usd: float | None
    daily_request_limit: int | None
    day_cost_usd: float
    week_cost_usd: float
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
    account_name_snapshot: str | None
    provider_id: str | None
    agent: str
    agent_profile: str | None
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
    cache_hit_tokens: int | None
    cache_miss_tokens: int | None
    cache_write_30m_tokens: int | None
    cache_write_12h_tokens: int | None
    cost_usd: float | None
    started_at: str | None
    ended_at: str | None
    archived: bool
    running: bool
    live: bool
    step_count: int


CtxRunItem = AgentRunSummary


class AgentRunsPayload(TypedDict):
    items: list[AgentRunSummary]
    total: int
    limit: int
    offset: int


class AgentStepItem(TypedDict, total=False):
    id: int
    step_idx: int
    kind: str
    content: str
    truncated: bool
    ts: str | None
    duration_ms: int | None
    input_tokens: int | None
    output_tokens: int | None
    cache_hit_tokens: int | None
    cache_miss_tokens: int | None
    cache_write_30m_tokens: int | None
    cache_write_12h_tokens: int | None


CtxStepItem = AgentStepItem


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
