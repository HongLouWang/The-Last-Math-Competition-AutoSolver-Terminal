# TLMC AutoResolver Terminal (`tlmc-terminal`) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `tlmc-terminal` into a standalone cross-platform Python Rich + Textual TUI client achieving 100% functional parity with `The-Last-Math-Competition-AutoResolver-Dashboard-Server-Frontend` (all 12 views, 3 inspector drawers, 60+ field configuration editor, bilingual `en`/`zh` localization, dark/light themes, smart `IP:Port` `80`/`443` `HTTP`/`HTTPS` discovery, TOFU SHA-256 TLS pinning, and native OS credential storage across macOS Keychain, Windows Credential Manager, and Ubuntu GNOME Keyring / SecretService) with **zero backend modifications**.

**Architecture:** Unidirectional three-layer async client inside `src/tlmc_terminal/`: (1) `config/` + `auth/` managing `0600` non-secret server profiles and deterministic native OS keyring backends (with headless SSH memory fallback); (2) `api/` + `state/` providing pre-flight `/healthz` endpoint discovery, `httpcore` `start_tls` TOFU SHA-256 certificate pinning, connection-pooled `httpx.AsyncClient` with single-flight `401` auto-relogin, and stale-while-revalidate `ResourceController`s preserving snapshots across `503`/`504` control timeouts; and (3) `ui/` rendering a responsive Textual + Rich mission-control console (`AuthGateScreen`, `AppShellScreen`, filter-preserving history stack, right-docked drawers, and guarded modals) compiled into single-file macOS/Windows/Ubuntu binaries via PyInstaller.

**Tech Stack:** Python `>=3.12`, `textual>=1.0.0`, `rich>=13.9.0`, `httpx>=0.28.0`, `httpcore>=1.0.7`, `certifi>=2024.8.30`, `keyring>=25.5.0` (`pywin32-ctypes` on Windows; `SecretStorage`, `jeepney`, `cryptography` on Linux), `platformdirs>=4.3.0`, `pyperclip>=1.9.0`, `pytest>=8.3.0`, `pytest-asyncio>=0.24.0`, `respx>=0.21.1`, `pyinstaller>=6.11.0`.

**Spec:** `docs/design/2026-12-25-terminal-tui-design.md`

## Global Constraints

- **Zero backend changes**: Never modify `The-Last-Math-Competition-AutoResolver-Dashboard-Server` or parent `tlmc` files. Communicate exclusively via existing `/healthz`, `/api/auth/*`, and `/api/v1/*` HTTP endpoints (all 45 routes in Spec §7).
- **Zero plaintext secrets on disk**: `settings.json` and `profiles.json` (`0600` permissions) must never store `token` or `access_key`. Secrets live strictly in native OS vaults (`macOS Keychain`, `Windows Credential Manager`, `Ubuntu GNOME Keyring / SecretService`) or ephemeral process memory when headless.
- **Zero secret leakage during endpoint discovery**: Candidate probing across `http`/`https` and `80`/`443` must issue only unauthenticated `GET /healthz` requests (`3.0s` timeout) verifying `payload["service"] == "tlmc-autoresolver-dashboard-server"` before ever transmitting `Access Key`.
- **No silent TLS downgrade**: When an `https://` probe raises `ssl.SSLCertVerificationError`, halt automatic fallback to `http://` and require explicit operator approval in `TlsTrustModal` (pinning the peer leaf certificate's DER SHA-256 digest in `ServerProfile.tls_pin_sha256` or specifying a custom CA bundle).
- **PyInstaller `--onefile` compatibility**: Embed all Textual TCSS stylesheets as Python string constants in `src/tlmc_terminal/ui/theme.py` (no external `.tcss` file lookups), preserve `tlmc-terminal --version` and `tlmc-terminal --info` CLI exit-0 contracts, and collect `rich._unicode_data`, `textual.widgets`, and platform `keyring.backends.*` in `.github/workflows/build.yml`.
- **Silent polling invariants**: Background SWR refreshes (`10s` status, `30s` healthz/quota, `15s` tasks/task_detail, `8s` events tail) must update rows in-place without resetting `DataTable` cursor row, scroll offset, open disclosures, active tab, or user-selected `Round #n`, and must retain last-known-good snapshots with `DegradedChannelBanner` during `502`/`503`/`504`/network timeouts.
- **Repository language & bilingual UI**: All source code, docstrings, comments, tests, and commit messages are written in **English**; runtime UI defaults to `"zh"` when system locale starts with `zh` (else `"en"`) and preserves canonical protocol enums and dotted config keys alongside localized labels.
- **Commit scope**: Execute all edits, tests, and commits strictly inside the `The-Last-Math-Competition-AutoResolver-Terminal` repository.

## File Structure

```text
pyproject.toml                                     # Modify: declare runtime & [dev] dependencies
requirements.txt                                   # Modify: pin runtime dependencies with OS markers
requirements-build.txt                             # Modify: pin PyInstaller & pytest/respx test dependencies
.github/workflows/build.yml                        # Modify: add PyInstaller hidden-imports/collects & headless smoke checks
src/tlmc_terminal/
  __init__.py                                      # Existing: package __version__
  cli.py                                           # Modify: add --server, --profile, --lang, --theme, --ca-bundle, --logout, TUI boot
  types.py                                         # Create: complete dataclasses/TypedDicts for all 45 API payloads
  config/
    __init__.py                                    # Create
    paths.py                                       # Create: platformdirs resolution & 0600 atomic JSON file writer
    settings.py                                    # Create: UserSettings, ServerProfile, ProfileRegistry
  auth/
    __init__.py                                    # Create
    keyring_store.py                               # Create: deterministic macOS/Windows/SecretService vault + MemoryFallback
  api/
    __init__.py                                    # Create
    discovery.py                                   # Create: IP:Port / 80 / 443 candidate parser & /healthz probe engine
    tls.py                                         # Create: X.509 cert metadata extractor & httpcore start_tls SHA-256 pinning transport
    client.py                                      # Create: TlmcApiClient, single-flight 401 auto-relogin, chunked PDF stream
  state/
    __init__.py                                    # Create
    resource.py                                    # Create: async SWR ResourceController[T] with 503/504 snapshot retention
    telemetry.py                                   # Create: shared status (10s) + healthz (30s) poller & Pause controller
  i18n/
    __init__.py                                    # Create
    en.py                                          # Create: complete English UI message catalog
    zh.py                                          # Create: complete Simplified Chinese UI message catalog
    translator.py                                  # Create: detect_default_locale(), Translator, format_enum()
  utils/
    __init__.py                                    # Create
    clipboard.py                                   # Create: dual-channel pyperclip + ANSI OSC 52 clipboard helper
    external.py                                    # Create: OS browser & PDF viewer launcher with headless fallback
    github_links.py                                # Create: Main.lean / report.tex / report.pdf / commit URL builder
    math_markdown.py                               # Create: safe LaTeX-to-Unicode math transcriber & FTS <<...>> highlighter
    unicode_charts.py                              # Create: stacked LifecycleFunnelBar & Braille QuotaSnapshotsChart renderers
  ui/
    __init__.py                                    # Create
    theme.py                                       # Create: Dark Carbon & Light Paper Textual themes + embedded TCSS constants
    app.py                                         # Create: TlmcTerminalApp, startup auth flow, CommandPalette, global bindings
    shell.py                                       # Create: AppShellScreen, GlobalTelemetryBar, Sidebar, WorkspaceNavigator
    widgets/
      __init__.py                                  # Create
      status_badge.py                              # Create: semantic Rich/Textual StatusBadge
      pager.py                                     # Create: DataTablePager widget
      code_viewer.py                               # Create: line-numbered Rich Syntax viewer with copy trigger
      markdown_math.py                             # Create: dual-mode [Rendered | Raw] Markdown/Math viewer widget
    modals/
      __init__.py                                  # Create
      confirm.py                                   # Create: guarded ConfirmModal (supporting optional input/checkbox slot)
      tls_trust.py                                 # Create: TlsTrustModal (fingerprint display, Pin SHA-256, Custom CA, HTTP fallback)
      account_limits.py                            # Create: AccountLimitsModal
      rebind_account.py                            # Create: RebindAccountModal (auto / listed prover / manual)
      fallback_chain.py                            # Create: FallbackChainModal (add/edit/reorder/remove RoleFallbackSpec)
      string_list.py                               # Create: StringListModal (add/reorder/remove string lists)
      help_sheet.py                                # Create: keyboard shortcut cheat-sheet modal
    drawers/
      __init__.py                                  # Create
      pr_detail.py                                 # Create: shared 4-section PrDetailDrawer
      account_detail.py                            # Create: AccountDetailDrawer + Braille QuotaSnapshotsChart
      agent_trace.py                               # Create: AgentTracePane & single-run AgentRunTraceDrawer
    views/
      __init__.py                                  # Create
      auth_gate.py                                 # Create: AuthGateScreen
      overview.py                                  # Create: OverviewView
      problems.py                                  # Create: ProblemsView
      problem_detail.py                            # Create: ProblemDetailView
      tasks.py                                     # Create: TasksView
      task_detail.py                               # Create: TaskDetailView + RoundPipelineInspector + ArtifactExplorerPane
      prs.py                                       # Create: PullRequestsView
      context.py                                   # Create: ContextView
      activity.py                                  # Create: ActivityView (Events live-tail + Audit Logs)
      accounts.py                                  # Create: AccountsView
      rework.py                                    # Create: ReworkView
      system.py                                    # Create: SystemView
      config_fields.py                             # Create: complete 60+ editable & protected field metadata definitions
      config.py                                    # Create: ConfigView + UnsavedChangesBar + RevisionDiffTable
tests/
  test_config_and_types.py                         # Create: Task 1 unit tests
  test_keyring_store.py                            # Create: Task 2 unit tests
  test_discovery_and_tls.py                        # Create: Task 3 unit tests
  test_api_client_and_swr.py                       # Create: Task 4 unit tests
  test_i18n_and_utils.py                           # Create: Task 5 unit tests
  test_tui_auth_and_shell.py                       # Create: Task 6 Textual Pilot tests
  test_tui_overview_and_prs.py                     # Create: Task 7 Textual Pilot tests
  test_tui_problems.py                             # Create: Task 8 Textual Pilot tests
  test_tui_tasks.py                                # Create: Task 9 Textual Pilot tests
  test_tui_context_and_activity.py                 # Create: Task 10 Textual Pilot tests
  test_tui_accounts_rework_system.py               # Create: Task 11 Textual Pilot tests
  test_tui_config.py                               # Create: Task 12 Textual Pilot tests
```

---

### Task 1: Dependencies, Typed API Models, and `0600` Local Config / Profile Persistence

**Files:**
- Modify: `pyproject.toml`
- Modify: `requirements.txt`
- Modify: `requirements-build.txt`
- Create: `src/tlmc_terminal/types.py`
- Create: `src/tlmc_terminal/config/__init__.py`
- Create: `src/tlmc_terminal/config/paths.py`
- Create: `src/tlmc_terminal/config/settings.py`
- Test: `tests/test_config_and_types.py`

**Interfaces:**
- Consumes: `platformdirs.user_config_dir`, `platformdirs.user_downloads_dir`, Spec §2.3 & §7 payload schemas.
- Produces:
  - `src/tlmc_terminal/types.py`: `ThemeMode`, `LocaleCode`, `PauseLevel`, `TlsMode`, `HealthPayload`, `StatusPayload`, `QuotaPayload`, `ProblemListItem`, `ProblemDetailPayload`, `TaskListItem`, `TaskDetailPayload`, `PrDetailPayload`, `AccountsListPayload`, `AccountDetailPayload`, `ArtifactListPayload`, `ArtifactTextPayload`, `AgentRunsPayload`, `AgentStepsPayload`, `CtxSearchPayload`, `EventsListPayload`, `AuditLogsPayload`, `SystemHealthPayload`, `SyncRunsPayload`, `AuthSessionsPayload`, `ConfigSchemaPayload`, `ConfigRevisionItem`, `ReworkSettingsPayload`, `RoleFallbackSpec`, `Paged`.
  - `src/tlmc_terminal/config/paths.py`: `get_config_dir(override: Path | None = None) -> Path`, `get_downloads_dir() -> Path`, `atomic_write_json(path: Path, data: dict[str, Any]) -> None` (enforcing `0700` dir / `0600` file on POSIX).
  - `src/tlmc_terminal/config/settings.py`: `@dataclass ServerProfile`, `@dataclass UserSettings`, `LocalConfigStore(config_dir: Path | None = None)` with `.load_settings() -> UserSettings`, `.save_settings(settings: UserSettings) -> None`, `.list_profiles() -> list[ServerProfile]`, `.upsert_profile(profile: ServerProfile) -> ServerProfile`, `.remove_profile(profile_id: str) -> None`, `.get_profile(key: str) -> ServerProfile | None`.

- [ ] **Step 1: Update `pyproject.toml`, `requirements.txt`, and `requirements-build.txt` and install into `.venv`**

Update `pyproject.toml`:
```toml
[build-system]
requires = ["setuptools>=68.0"]
build-backend = "setuptools.build_meta"

[project]
name = "tlmc-terminal"
version = "0.1.0"
description = "Cross-platform terminal client for The Last Math Competition AutoResolver"
readme = "README.md"
requires-python = ">=3.12"
dependencies = [
  "textual>=1.0.0",
  "rich>=13.9.0",
  "httpx>=0.28.0",
  "httpcore>=1.0.7",
  "certifi>=2024.8.30",
  "keyring>=25.5.0",
  "platformdirs>=4.3.0",
  "pyperclip>=1.9.0",
  "pywin32-ctypes>=0.2.3; sys_platform == 'win32'",
  "SecretStorage>=3.3.3; sys_platform == 'linux'",
  "jeepney>=0.8.0; sys_platform == 'linux'",
  "cryptography>=43.0.0; sys_platform == 'linux'",
]

[project.optional-dependencies]
dev = [
  "pytest>=8.3.0",
  "pytest-asyncio>=0.24.0",
  "respx>=0.21.1",
  "pyinstaller>=6.11.0",
]

[project.scripts]
tlmc-terminal = "tlmc_terminal.cli:main"

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
```

Mirror runtime lines in `requirements.txt` and dev/build lines in `requirements-build.txt`. Create/install virtualenv:
```bash
python3.12 -m venv .venv && .venv/bin/pip install -e '.[dev]'
```

- [ ] **Step 2: Write the failing config & secret-prohibition unit tests**

Create `tests/test_config_and_types.py`:
```python
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

from tlmc_terminal.config.settings import LocalConfigStore, ServerProfile, UserSettings


def test_config_store_roundtrip_and_posix_0600_permissions(tmp_path: Path) -> None:
    store = LocalConfigStore(config_dir=tmp_path / "cfg")
    settings = store.load_settings()
    assert settings.theme == "dark"
    assert settings.auto_poll is True

    prof = ServerProfile.create(
        raw_input="10.0.0.8",
        base_url="https://10.0.0.8",
        remember_key=True,
        tls_mode="pinned_sha256",
        tls_pin_sha256="ab" * 32,
    )
    saved = store.upsert_profile(prof)
    settings.active_profile_id = saved.id
    settings.locale = "zh"
    store.save_settings(settings)

    reloaded = store.load_settings()
    assert reloaded.locale == "zh"
    assert reloaded.active_profile_id == saved.id
    assert store.get_profile(saved.id) == saved
    assert store.get_profile("https://10.0.0.8") == saved

    raw_profiles_text = (tmp_path / "cfg" / "profiles.json").read_text(encoding="utf-8")
    parsed = json.loads(raw_profiles_text)
    for entry in parsed["profiles"]:
        assert "token" not in entry
        assert "access_key" not in entry

    if sys.platform != "win32":
        mode = (tmp_path / "cfg" / "profiles.json").stat().st_mode & 0o777
        assert mode == 0o600


def test_upsert_profile_deduplicates_by_canonical_base_url(tmp_path: Path) -> None:
    store = LocalConfigStore(config_dir=tmp_path)
    p1 = store.upsert_profile(ServerProfile.create(raw_input="10.0.0.8", base_url="https://10.0.0.8"))
    p2 = store.upsert_profile(
        ServerProfile.create(raw_input="10.0.0.8:443", base_url="https://10.0.0.8", remember_key=True)
    )
    assert p1.id == p2.id
    assert len(store.list_profiles()) == 1
    assert store.list_profiles()[0].remember_key is True
```

- [ ] **Step 3: Run test to verify it fails**

Run: `.venv/bin/pytest tests/test_config_and_types.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'tlmc_terminal.config'`

- [ ] **Step 4: Implement `types.py`, `config/paths.py`, and `config/settings.py`**

Implement `src/tlmc_terminal/config/paths.py` using `tempfile.NamedTemporaryFile(dir=target.parent, delete=False)` + `os.chmod(tmp_name, 0o600)` + `os.replace(tmp_name, target)`. Implement `ServerProfile` (generating deterministic ID `prof_<sha256(base_url)[:8]>`, strictly serializing only non-secret fields `id`, `label`, `raw_input`, `base_url`, `remember_key`, `tls_mode`, `tls_pin_sha256`, `ca_bundle_path`, `last_connected_at`), `UserSettings` (`locale: str | None = None`, `theme: str = "dark"`, `sidebar_collapsed: bool = False`, `auto_poll: bool = True`, `active_profile_id: str | None = None`, `pdf_download_dir: str | None = None`), and `src/tlmc_terminal/types.py` defining TypedDicts/dataclasses for all API responses in Spec §7.

- [ ] **Step 5: Run test to verify it passes and commit**

Run: `.venv/bin/pytest tests/test_config_and_types.py -v`
Expected: PASS

```bash
git add pyproject.toml requirements.txt requirements-build.txt src/tlmc_terminal/types.py src/tlmc_terminal/config tests/test_config_and_types.py
git commit -m "feat(config): add typed API contracts and 0600 local profile store"
```

---

### Task 2: Cross-Platform Native OS Credential Store & CLI `--logout` / `--info`

**Files:**
- Create: `src/tlmc_terminal/auth/__init__.py`
- Create: `src/tlmc_terminal/auth/keyring_store.py`
- Modify: `src/tlmc_terminal/cli.py`
- Test: `tests/test_keyring_store.py`

**Interfaces:**
- Consumes: `keyring.backend.KeyringBackend`, `keyring.errors.KeyringError`, `sys.platform`.
- Produces:
  - `StoredSession(token: str, expires_at: str | None)`
  - `EphemeralMemoryBackend(KeyringBackend)`: in-memory dictionary vault that never touches disk.
  - `select_native_backend(platform_name: str | None = None) -> tuple[KeyringBackend, str, bool]`: returns `(backend_instance, human_label, is_persistent)`:
    - `"darwin"` → `keyring.backends.macOS.Keyring()` (`"macOS Keychain"`)
    - `"win32"` → `keyring.backends.Windows.WinVaultKeyring()` (`"Windows Credential Manager"`)
    - `"linux"` → `keyring.backends.SecretService.Keyring()` (`"GNOME Keyring / SecretService"`), probing D-Bus availability and degrading cleanly to `(EphemeralMemoryBackend(), "Memory-Only Session (Keyring Unavailable)", False)` on `KeyringError` / `InitError` / missing D-Bus.
  - `CredentialStore(backend: KeyringBackend | None = None)`:
    - `.backend_label: str`, `.is_persistent: bool`
    - `.save_session(base_url: str, token: str, expires_at: str | None = None) -> None`
    - `.load_session(base_url: str) -> StoredSession | None`
    - `.clear_session(base_url: str) -> None`
    - `.save_access_key(base_url: str, key: str) -> None`
    - `.load_access_key(base_url: str) -> str | None`
    - `.clear_access_key(base_url: str) -> None`
    - `.purge_server(base_url: str) -> None`
  - Extended `cli.py` supporting `--version`, `--info` (including `keyring=<backend_label>`), `--server`, `--profile`, `--lang`, `--theme`, `--ca-bundle`, `--logout`, `--all`.

- [ ] **Step 1: Write the failing keyring mapping, isolation, fallback, and CLI tests**

Create `tests/test_keyring_store.py`:
```python
from __future__ import annotations

import pytest
from keyring.backend import KeyringBackend
from keyring.errors import KeyringError

from tlmc_terminal.auth.keyring_store import (
    CredentialStore,
    EphemeralMemoryBackend,
    select_native_backend,
)
from tlmc_terminal.cli import main as cli_main


class BrokenKeyringBackend(KeyringBackend):
    priority = 1

    def get_password(self, service: str, username: str) -> str | None:
        raise KeyringError("D-Bus session bus not available")

    def set_password(self, service: str, username: str, password: str) -> None:
        raise KeyringError("D-Bus session bus not available")

    def delete_password(self, service: str, username: str) -> None:
        raise KeyringError("D-Bus session bus not available")


def test_session_and_optional_key_isolation_across_servers() -> None:
    store = CredentialStore(backend=EphemeralMemoryBackend(), backend_label="TestMemory", is_persistent=False)
    store.save_session("https://10.0.0.8", "tok_a", "2027-01-24T00:00:00Z")
    store.save_session("http://127.0.0.1:8080", "tok_b", None)
    store.save_access_key("https://10.0.0.8", "secret_key_a")

    assert store.load_session("https://10.0.0.8").token == "tok_a"
    assert store.load_session("http://127.0.0.1:8080").token == "tok_b"
    assert store.load_access_key("https://10.0.0.8") == "secret_key_a"
    assert store.load_access_key("http://127.0.0.1:8080") is None

    store.purge_server("https://10.0.0.8")
    assert store.load_session("https://10.0.0.8") is None
    assert store.load_access_key("https://10.0.0.8") is None
    assert store.load_session("http://127.0.0.1:8080").token == "tok_b"


def test_broken_os_keyring_gracefully_degrades_to_ephemeral_memory() -> None:
    store = CredentialStore.from_backend_with_probe(BrokenKeyringBackend(), "GNOME Keyring / SecretService")
    assert store.is_persistent is False
    assert "Memory-Only" in store.backend_label
    store.save_session("https://10.0.0.8", "ephemeral_tok", None)
    assert store.load_session("https://10.0.0.8").token == "ephemeral_tok"


def test_cli_info_and_version_preserve_ci_smoke_contracts(capsys: pytest.CaptureFixture[str]) -> None:
    rc = cli_main(["--info"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "tlmc-terminal" in out
    assert "os=" in out and "python=" in out and "keyring=" in out
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest tests/test_keyring_store.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'tlmc_terminal.auth'`

- [ ] **Step 3: Implement `auth/keyring_store.py` and extend `cli.py`**

In `src/tlmc_terminal/auth/keyring_store.py`, implement `SERVICE_NAME = "tlmc-autoresolver-terminal"`, explicit platform backend loading (`keyring.backends.macOS.Keyring`, `keyring.backends.Windows.WinVaultKeyring`, `keyring.backends.SecretService.Keyring`), a read-only probe (`backend.get_password(SERVICE_NAME, "__probe__")`) catching `(KeyringError, Exception)` to fall back to `EphemeralMemoryBackend` without writing dummy credentials, and runtime fallback if a locked keyring fails during `set_password`. Update `src/tlmc_terminal/cli.py` with the full argument set in Spec §6.1 while keeping `--version` and `--info` fast and non-interactive.

- [ ] **Step 4: Run test to verify it passes and commit**

Run: `.venv/bin/pytest tests/test_keyring_store.py -v`
Expected: PASS

```bash
git add src/tlmc_terminal/auth src/tlmc_terminal/cli.py tests/test_keyring_store.py
git commit -m "feat(auth): bind native OS credential vaults with safe headless memory fallback"
```

---

### Task 3: Smart `IP:Port` (`80`/`443` × `HTTP`/`HTTPS`) Endpoint Discovery & TOFU SHA-256 TLS Pinning

**Files:**
- Create: `src/tlmc_terminal/api/__init__.py`
- Create: `src/tlmc_terminal/api/discovery.py`
- Create: `src/tlmc_terminal/api/tls.py`
- Test: `tests/test_discovery_and_tls.py`

**Interfaces:**
- Consumes: `httpx`, `httpcore`, `ssl`, `hashlib`, `hmac`, `ServerProfile`.
- Produces:
  - `src/tlmc_terminal/api/discovery.py`:
    - `EXPECTED_SERVICE_NAME = "tlmc-autoresolver-dashboard-server"`
    - `canonicalize_base_url(url: str) -> str`
    - `build_probe_candidates(raw_input: str) -> list[str]` (implementing all 7 rows of Spec §2.1, including bare IPv4, bracketed IPv6 `[2001:db8::1]`, `:80`, `:443`, `:custom`, explicit `http://`/`https://`, and trailing subpaths).
    - `@dataclass TlsUntrustedCertChallenge(candidate_url: str, cert_info: PeerCertInfo, remaining_candidates: list[str])`
    - `@dataclass ProbeOutcome(resolved_base_url: str | None, health: HealthPayload | None, tls_challenge: TlsUntrustedCertChallenge | None, attempt_errors: list[tuple[str, str]])`
    - `async def discover_endpoint(raw_input: str, tls_policy: TlsPolicy | None = None, timeout_s: float = 3.0, transport_factory: Callable[[TlsPolicy], httpx.AsyncBaseTransport] | None = None) -> ProbeOutcome`
  - `src/tlmc_terminal/api/tls.py`:
    - `@dataclass PeerCertInfo(sha256_hex: str, subject: str, issuer: str, not_before: str | None, not_after: str | None)`
    - `@dataclass TlsPolicy(mode: Literal["strict", "custom_ca", "pinned_sha256"] = "strict", pin_sha256: str | None = None, ca_bundle_path: str | None = None)`
    - `class TlsPinMismatchError(ssl.SSLError)`
    - `build_httpx_transport(policy: TlsPolicy) -> httpx.AsyncHTTPTransport` (wrapping `httpcore.AsyncNetworkBackend.start_tls` for `pinned_sha256` so DER SHA-256 is verified via `hmac.compare_digest` immediately after TLS handshake and **before** any HTTP payload leaves the client).

- [ ] **Step 1: Write the failing candidate matrix, `/healthz` signature, zero-key-leak, and TOFU SHA-256 pinning tests**

Create `tests/test_discovery_and_tls.py`:
```python
from __future__ import annotations

import ssl
import httpx
import pytest
import respx

from tlmc_terminal.api.discovery import (
    EXPECTED_SERVICE_NAME,
    build_probe_candidates,
    canonicalize_base_url,
    discover_endpoint,
)
from tlmc_terminal.api.tls import PeerCertInfo, TlsPinMismatchError, verify_der_sha256


def test_build_probe_candidates_covers_bare_host_ports_ipv6_and_explicit_schemes() -> None:
    assert build_probe_candidates("10.0.0.8") == [
        "https://10.0.0.8",
        "http://10.0.0.8",
        "https://10.0.0.8:80",
        "http://10.0.0.8:443",
    ]
    assert build_probe_candidates("10.0.0.8:443") == [
        "https://10.0.0.8",
        "http://10.0.0.8:443",
    ]
    assert build_probe_candidates("10.0.0.8:80") == [
        "http://10.0.0.8",
        "https://10.0.0.8:80",
    ]
    assert build_probe_candidates("10.0.0.8:8080") == [
        "https://10.0.0.8:8080",
        "http://10.0.0.8:8080",
    ]
    assert build_probe_candidates("[2001:db8::1]:8080") == [
        "https://[2001:db8::1]:8080",
        "http://[2001:db8::1]:8080",
    ]
    assert build_probe_candidates("http://10.0.0.8:8080/") == ["http://10.0.0.8:8080"]
    assert canonicalize_base_url("https://10.0.0.8:443/") == "https://10.0.0.8"


@pytest.mark.asyncio
async def test_discover_endpoint_skips_non_tlmc_port_and_locks_matching_service() -> None:
    with respx.mock(assert_all_called=False) as router:
        router.get("https://10.0.0.8/healthz").mock(side_effect=httpx.ConnectError("refused"))
        router.get("http://10.0.0.8/healthz").mock(
            return_value=httpx.Response(
                200,
                json={
                    "status": "ok",
                    "service": EXPECTED_SERVICE_NAME,
                    "timestamp_utc": "2026-12-25T10:00:00Z",
                },
            )
        )
        outcome = await discover_endpoint("10.0.0.8")
        assert outcome.resolved_base_url == "http://10.0.0.8"
        assert outcome.tls_challenge is None
        for call in router.calls:
            assert "Authorization" not in call.request.headers


@pytest.mark.asyncio
async def test_discover_endpoint_halts_silent_http_downgrade_on_ssl_verification_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_cert = PeerCertInfo(
        sha256_hex="aa" * 32,
        subject="CN=10.0.0.8",
        issuer="CN=10.0.0.8",
        not_before="2026-01-01",
        not_after="2028-01-01",
    )
    monkeypatch.setattr("tlmc_terminal.api.discovery.fetch_unverified_peer_cert", lambda *a, **kw: fake_cert)

    with respx.mock(assert_all_called=False) as router:
        ssl_err = ssl.SSLCertVerificationError(1, "self-signed certificate")
        router.get("https://10.0.0.8/healthz").mock(side_effect=httpx.ConnectError("tls", request=None) )
        # Inject underlying __cause__ = ssl_err
        err = httpx.ConnectError("certificate verify failed")
        err.__cause__ = ssl_err
        router.get("https://10.0.0.8/healthz").mock(side_effect=err)
        http_route = router.get("http://10.0.0.8/healthz").mock(
            return_value=httpx.Response(200, json={"service": EXPECTED_SERVICE_NAME, "status": "ok"})
        )

        outcome = await discover_endpoint("10.0.0.8")
        assert outcome.resolved_base_url is None
        assert outcome.tls_challenge is not None
        assert outcome.tls_challenge.cert_info.sha256_hex == "aa" * 32
        assert http_route.called is False


def test_verify_der_sha256_accepts_pinned_and_raises_on_rotation() -> None:
    import hashlib

    sample_der = b"fake-x509-der-bytes"
    expected = hashlib.sha256(sample_der).hexdigest()
    verify_der_sha256(sample_der, expected)
    with pytest.raises(TlsPinMismatchError):
        verify_der_sha256(b"tampered-cert-bytes", expected)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest tests/test_discovery_and_tls.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'tlmc_terminal.api'`

- [ ] **Step 3: Implement `api/tls.py` and `api/discovery.py`**

In `src/tlmc_terminal/api/tls.py`:
- Implement `verify_der_sha256(der_bytes: bytes, expected_hex: str) -> None` using normalized lowercase hex and `hmac.compare_digest`.
- Implement `_PinningBackend(httpcore.AsyncNetworkBackend)` wrapping `httpcore.AnyIOBackend()` so `start_tls(...)` inspects `stream.get_extra_info("ssl_object").getpeercert(binary_form=True)` immediately after handshake, closes `stream` on mismatch, and raises `TlsPinMismatchError(expected_hex, actual_hex)`.
- Implement `fetch_unverified_peer_cert(host: str, port: int, timeout_s: float = 3.0) -> PeerCertInfo` to inspect X.509 details when an untrusted cert triggers `TlsTrustModal`.

In `src/tlmc_terminal/api/discovery.py`:
- Parse bare IPv4, bracketed IPv6, `host:port`, and full `http(s)://` strings cleanly using `urllib.parse.urlsplit` (prepending `//` when `://` is absent).
- Probe `/healthz` sequentially, walking `exc.__cause__` / `exc.__context__` to detect `ssl.SSLCertVerificationError` and return `TlsUntrustedCertChallenge` immediately without falling through to `http://`.

- [ ] **Step 4: Run test to verify it passes and commit**

Run: `.venv/bin/pytest tests/test_discovery_and_tls.py -v`
Expected: PASS

```bash
git add src/tlmc_terminal/api/discovery.py src/tlmc_terminal/api/tls.py src/tlmc_terminal/api/__init__.py tests/test_discovery_and_tls.py
git commit -m "feat(api): add IP:Port 80/443 /healthz discovery and TOFU SHA-256 TLS pinning"
```

---

### Task 4: Async `TlmcApiClient` (Single-Flight `401` Auto-Relogin & PDF Streaming) and SWR `ResourceController` / `TelemetryStore`

**Files:**
- Create: `src/tlmc_terminal/api/client.py`
- Create: `src/tlmc_terminal/state/__init__.py`
- Create: `src/tlmc_terminal/state/resource.py`
- Create: `src/tlmc_terminal/state/telemetry.py`
- Test: `tests/test_api_client_and_swr.py`

**Interfaces:**
- Consumes: `TlsPolicy`, `build_httpx_transport`, `CredentialStore`, `types.py`.
- Produces:
  - `ApiError(status: int, code: str, detail: str = "", retry_after: int | None = None)`
  - `TlmcApiClient(base_url: str, credential_store: CredentialStore, tls_policy: TlsPolicy | None = None, on_unauthorized: Callable[[], None] | None = None)`:
    - `async def login(key: str, remember_key: bool = False) -> StoredSession`
    - `async def check_session() -> bool` (`GET /api/auth/me`)
    - `async def logout(forget_key: bool = True) -> None`
    - `async def fetch_healthz() -> HealthPayload`
    - `async def api_json(method: str, path: str, body: dict[str, Any] | None = None) -> Any` (`/api/v1/<path>`)
    - `async def auth_json(method: str, path: str, body: dict[str, Any] | None = None) -> Any` (`/api/auth/<path>`)
    - `async def download_task_pdf(task_id: str, dest_path: Path, source: str = "workspace") -> tuple[Path, int, str]` (streams `/api/v1/tasks/{task_id}/artifacts/pdf?source=...` atomically and returns `(path, byte_len, sha256_hex)`).
  - `ResourceSnapshot[T](data: T | None, error: ApiError | None, initial_loading: bool, is_refreshing: bool, is_stale_error: bool, last_updated_at: float | None)`
  - `ResourceController[T](fetcher: Callable[[], Awaitable[T]], on_change: Callable[[ResourceSnapshot[T]], None])`: `.load()`, `.reload()`, retaining `data` and setting `is_stale_error=True` when `status in {0, 502, 503, 504}` and `data is not None`.
  - `TelemetryStore(client: TlmcApiClient)`: manages deduplicated `status` (`10s`) & `healthz` (`30s`) controllers, `auto_poll: bool`, and `async def set_pause(level: PauseLevel) -> None`.

- [ ] **Step 1: Write the failing `401` single-flight relogin, `429` Retry-After, PDF streaming, and `503`/`504` stale-snapshot tests**

Create `tests/test_api_client_and_swr.py`:
```python
from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest
import respx

from tlmc_terminal.api.client import ApiError, TlmcApiClient
from tlmc_terminal.auth.keyring_store import CredentialStore, EphemeralMemoryBackend
from tlmc_terminal.state.resource import ResourceController, ResourceSnapshot


@pytest.mark.asyncio
async def test_single_flight_401_auto_relogin_when_key_remembered() -> None:
    vault = CredentialStore(backend=EphemeralMemoryBackend(), backend_label="Mem", is_persistent=False)
    vault.save_session("https://10.0.0.8", "expired_tok", None)
    vault.save_access_key("https://10.0.0.8", "valid_master_key")

    unauth_events = 0
    client = TlmcApiClient(
        base_url="https://10.0.0.8",
        credential_store=vault,
        on_unauthorized=lambda: nonlocal_inc(),
    )

    def nonlocal_inc() -> None:
        nonlocal unauth_events
        unauth_events += 1

    with respx.mock as router:
        login_route = router.post("https://10.0.0.8/api/auth/login").mock(
            return_value=httpx.Response(200, json={"token": "fresh_tok", "expires_at": "2027-01-25T00:00:00Z"})
        )

        def status_handler(request: httpx.Request) -> httpx.Response:
            if request.headers.get("Authorization") == "Bearer fresh_tok":
                return httpx.Response(200, json={"effective_pause": "none", "dry_run": True})
            return httpx.Response(401, json={"error": "unauthorized"})

        router.get("https://10.0.0.8/api/v1/status").mock(side_effect=status_handler)

        r1, r2 = await asyncio.gather(
            client.api_json("GET", "status"),
            client.api_json("GET", "status"),
        )
        assert r1["effective_pause"] == "none"
        assert r2["effective_pause"] == "none"
        assert login_route.call_count == 1
        assert unauth_events == 0
        assert vault.load_session("https://10.0.0.8").token == "fresh_tok"
    await client.aclose()


@pytest.mark.asyncio
async def test_resource_controller_retains_snapshot_on_504_control_timeout() -> None:
    snapshots: list[ResourceSnapshot[dict]] = []
    calls = 0

    async def fetcher() -> dict:
        nonlocal calls
        calls += 1
        if calls == 1:
            return {"effective_pause": "none"}
        raise ApiError(504, "control_timeout", "Redis control timed out")

    ctrl = ResourceController(fetcher=fetcher, on_change=snapshots.append)
    await ctrl.reload()
    assert ctrl.snapshot.data == {"effective_pause": "none"}
    assert ctrl.snapshot.is_stale_error is False

    await ctrl.reload()
    assert ctrl.snapshot.data == {"effective_pause": "none"}
    assert ctrl.snapshot.is_stale_error is True
    assert ctrl.snapshot.error is not None and ctrl.snapshot.error.status == 504


@pytest.mark.asyncio
async def test_download_task_pdf_streams_bytes_and_computes_sha256(tmp_path: Path) -> None:
    vault = CredentialStore(backend=EphemeralMemoryBackend(), backend_label="Mem", is_persistent=False)
    vault.save_session("https://10.0.0.8", "tok_1", None)
    client = TlmcApiClient(base_url="https://10.0.0.8", credential_store=vault)
    pdf_bytes = b"%PDF-1.7\nfake-lean-proof-report\n%%EOF"

    with respx.mock as router:
        router.get("https://10.0.0.8/api/v1/tasks/11111111-1111-1111-1111-111111111111/artifacts/pdf").mock(
            return_value=httpx.Response(200, content=pdf_bytes, headers={"Content-Type": "application/pdf"})
        )
        out_path, size, digest = await client.download_task_pdf(
            "11111111-1111-1111-1111-111111111111", tmp_path / "report.pdf", source="workspace"
        )
        assert out_path.read_bytes() == pdf_bytes
        assert size == len(pdf_bytes)
        assert len(digest) == 64
    await client.aclose()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest tests/test_api_client_and_swr.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'tlmc_terminal.api.client'`

- [ ] **Step 3: Implement `api/client.py`, `state/resource.py`, and `state/telemetry.py`**

Implement `TlmcApiClient` with an `asyncio.Lock` around `_try_auto_relogin(failed_token: str) -> bool` (if another coroutine already refreshed the token while waiting on the lock, immediately reuse the new token without calling `/api/auth/login` a second time; if no stored `access_key` exists, purge session and invoke `on_unauthorized`). Parse `Retry-After` headers on `429` responses into `ApiError.retry_after`. Implement `ResourceController[T]` with in-flight deduplication and `502`/`503`/`504`/network stale-snapshot retention, and `TelemetryStore`.

- [ ] **Step 4: Run test to verify it passes and commit**

Run: `.venv/bin/pytest tests/test_api_client_and_swr.py -v`
Expected: PASS

```bash
git add src/tlmc_terminal/api/client.py src/tlmc_terminal/state tests/test_api_client_and_swr.py
git commit -m "feat(state): add async API client with single-flight 401 renewal and SWR store"
```

---

### Task 5: Bilingual `i18n` (`en`/`zh`), LaTeX-to-Unicode Math, Unicode Charts, Dual-Channel Clipboard, and External Launchers

**Files:**
- Create: `src/tlmc_terminal/i18n/__init__.py`
- Create: `src/tlmc_terminal/i18n/en.py`
- Create: `src/tlmc_terminal/i18n/zh.py`
- Create: `src/tlmc_terminal/i18n/translator.py`
- Create: `src/tlmc_terminal/utils/__init__.py`
- Create: `src/tlmc_terminal/utils/math_markdown.py`
- Create: `src/tlmc_terminal/utils/unicode_charts.py`
- Create: `src/tlmc_terminal/utils/clipboard.py`
- Create: `src/tlmc_terminal/utils/external.py`
- Create: `src/tlmc_terminal/utils/github_links.py`
- Test: `tests/test_i18n_and_utils.py`

**Interfaces:**
- Consumes: `rich.text.Text`, `rich.markdown.Markdown`, `pyperclip`, `os`, `locale`, `base64`.
- Produces:
  - `detect_default_locale(env: Mapping[str, str] | None = None) -> Literal["en", "zh"]` (`"zh"` when `TLMC_LANG`/`LC_ALL`/`LANG` starts with `zh`, else `"en"`).
  - `Translator(locale: Literal["en", "zh"])`: `.t(key: str, **kwargs: Any) -> str`, `.format_status(raw: str, show_raw_in_zh: bool = False) -> str`.
  - `transcribe_latex_math_in_markdown(md: str) -> str` (converts `$...$` and `$$...$$` LaTeX macros `\forall, \exists, \in, \leq, \geq, \neq, \to, \iff, \sum, \prod, \mathbb{N,Z,Q,R,C}`, Greek symbols, `\frac{a}{b}`, superscripts/subscripts into clean Unicode math while leaving fenced ` ```lean ` code blocks untouched).
  - `render_fts_highlighted_text(snippet: str) -> rich.text.Text` (safely splits `<<...>>` into highlighted spans without Rich markup injection).
  - `render_funnel_bar(counts: Mapping[str, int], width: int) -> list[tuple[str, int, int, str]]` & `render_braille_timeseries(series: Mapping[str, list[float]], width: int = 48, height_rows: int = 6) -> rich.text.Text`.
  - `copy_to_clipboard(value: str, osc52_writer: Callable[[str], None] | None = None) -> bool` (always emits OSC 52 `\x1b]52;c;<b64>\a` when writer provided + best-effort `pyperclip.copy`).
  - `open_external_target(url_or_path: str) -> bool` (`webbrowser.open` / `open` / `os.startfile` / `xdg-open`, returning `False` cleanly on headless SSH).
  - `build_github_proof_links(...) -> GithubProofLinks | None` (1:1 port of `Frontend/src/utils/githubLinks.ts`).

- [ ] **Step 1: Write the failing i18n, math transcription, FTS highlight safety, Braille chart, OSC 52, and GitHub links tests**

Create `tests/test_i18n_and_utils.py`:
```python
from __future__ import annotations

from tlmc_terminal.i18n.en import EN_MESSAGES
from tlmc_terminal.i18n.translator import Translator, detect_default_locale
from tlmc_terminal.i18n.zh import ZH_MESSAGES
from tlmc_terminal.utils.clipboard import build_osc52_sequence, copy_to_clipboard
from tlmc_terminal.utils.github_links import build_github_proof_links
from tlmc_terminal.utils.math_markdown import (
    render_fts_highlighted_text,
    transcribe_latex_math_in_markdown,
)
from tlmc_terminal.utils.unicode_charts import render_braille_timeseries


def test_en_and_zh_message_catalogs_have_identical_keys_and_locale_detection() -> None:
    assert set(EN_MESSAGES.keys()) == set(ZH_MESSAGES.keys())
    assert detect_default_locale({"LANG": "zh_CN.UTF-8"}) == "zh"
    assert detect_default_locale({"LANG": "en_US.UTF-8"}) == "en"
    tr = Translator("zh")
    assert "READY_TO_SUBMIT" in tr.format_status("READY_TO_SUBMIT", show_raw_in_zh=True)


def test_latex_math_transcriber_converts_math_but_preserves_lean_code_fences() -> None:
    src = (
        "For all $n \\in \\mathbb{N}$ with $n \\geq 2$, $\\alpha_1 + \\beta^2 \\neq 0$.\n"
        "```lean\ntheorem foo (n : \\mathbb_not_touched) : True := trivial\n```"
    )
    out = transcribe_latex_math_in_markdown(src)
    assert "∀" not in out  # only \in, \mathbb{N}, \geq, \alpha, \beta, \neq present
    assert "∈ ℕ" in out and "≥ 2" in out and "α₁ + β² ≠ 0" in out
    assert "\\mathbb_not_touched" in out


def test_fts_highlight_prevents_rich_markup_injection() -> None:
    txt = render_fts_highlighted_text("[bold red]unsafe[/bold red] <<induction>> step")
    assert txt.plain == "[bold red]unsafe[/bold red] induction step"
    assert any("induction" in txt.plain[s.start : s.end] for s in txt.spans)


def test_osc52_and_braille_chart_and_github_proof_links() -> None:
    emitted: list[str] = []
    copy_to_clipboard("task-uuid-123", osc52_writer=emitted.append)
    assert emitted == [build_osc52_sequence("task-uuid-123")]

    chart = render_braille_timeseries({"weekly": [0.95, 0.80, 0.60, 0.45], "five_hour": [0.5, 0.7, 0.9]}, width=24, height_rows=4)
    assert len(chart.plain.splitlines()) >= 4

    links = build_github_proof_links(
        fork_repo="Alice/The-Last-Math-Competition",
        upstream_repo="RSI-Labs/The-Last-Math-Competition",
        pr_url="https://github.com/RSI-Labs/The-Last-Math-Competition/pull/42",
        branch="solve-00000000007",
        commit_sha="deadbeef1234",
        submission_dir="submissions/00000000007/Alice",
        problem_id="00000000007",
    )
    assert links is not None
    assert links.main_lean_url.endswith("/submissions/00000000007/Alice/lean/Main.lean")
    assert links.commit_url == "https://github.com/Alice/The-Last-Math-Competition/commit/deadbeef1234"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest tests/test_i18n_and_utils.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'tlmc_terminal.i18n'`

- [ ] **Step 3: Implement `i18n/*` and `utils/*`**

Populate `en.py` and `zh.py` porting the complete UI vocabulary from `Frontend/src/i18n/messages/{en,zh}.ts` plus TUI-specific keys (TLS trust dialog, vault status, PDF save/open, shortcut hints). Implement `transcribe_latex_math_in_markdown` (skipping fenced code blocks ` ```...``` ` and inline backticks `` `...` `` before transforming `$...$` and `$$...$$`), `render_fts_highlighted_text`, `render_funnel_bar`, `render_braille_timeseries` (mapping `2×4` sub-cell dot grids into Unicode Braille `U+2800..U+28FF`), `copy_to_clipboard`, `open_external_target`, and `build_github_proof_links`.

- [ ] **Step 4: Run test to verify it passes and commit**

Run: `.venv/bin/pytest tests/test_i18n_and_utils.py -v`
Expected: PASS

```bash
git add src/tlmc_terminal/i18n src/tlmc_terminal/utils tests/test_i18n_and_utils.py
git commit -m "feat(i18n,utils): add bilingual catalogs, Unicode math/charts, OSC52 copy, and GitHub links"
```

---

### Task 6: Textual App Core, Embedded Dark/Light Themes, Domain Widgets, `AuthGateScreen` (`TlsTrustModal`), and Responsive `AppShellScreen`

**Files:**
- Create: `src/tlmc_terminal/ui/__init__.py`
- Create: `src/tlmc_terminal/ui/theme.py`
- Create: `src/tlmc_terminal/ui/widgets/__init__.py`
- Create: `src/tlmc_terminal/ui/widgets/status_badge.py`
- Create: `src/tlmc_terminal/ui/widgets/pager.py`
- Create: `src/tlmc_terminal/ui/widgets/code_viewer.py`
- Create: `src/tlmc_terminal/ui/widgets/markdown_math.py`
- Create: `src/tlmc_terminal/ui/modals/__init__.py`
- Create: `src/tlmc_terminal/ui/modals/confirm.py`
- Create: `src/tlmc_terminal/ui/modals/tls_trust.py`
- Create: `src/tlmc_terminal/ui/modals/help_sheet.py`
- Create: `src/tlmc_terminal/ui/views/__init__.py`
- Create: `src/tlmc_terminal/ui/views/auth_gate.py`
- Create: `src/tlmc_terminal/ui/shell.py`
- Create: `src/tlmc_terminal/ui/app.py`
- Modify: `src/tlmc_terminal/cli.py`
- Test: `tests/test_tui_auth_and_shell.py`

**Interfaces:**
- Consumes: `LocalConfigStore`, `CredentialStore`, `discover_endpoint`, `TlmcApiClient`, `TelemetryStore`, `Translator`.
- Produces:
  - `TLMC_DARK_THEME`, `TLMC_LIGHT_THEME`, `APP_TCSS` (embedded Python string constant in `ui/theme.py`).
  - `StatusBadge(value: str, show_raw_in_zh: bool = False)`, `DataTablePager`, `CodeViewer`, `MarkdownMathView`, `ConfirmModal`, `TlsTrustModal`, `HelpSheetModal`.
  - `AuthGateScreen`: server profile dropdown, server address input (triggering `/healthz` pre-flight discovery & `TlsTrustModal` on untrusted HTTPS cert), masked Access Key input + `Show/Hide`, `Remember Access Key` checkbox, vault status badge, `EN | 中文` & `Theme` toggles, and `401` / `429 Retry-After` / `503` error banner.
  - `AppShellScreen`: sticky `GlobalTelemetryBar` (`Breadcrumb`, server chip, `DRY RUN`/`LIVE SUBMIT`, interactive `Pause: none|drain|stop` with `ConfirmModal` guard on `stop`, `PG·Redis` health dot, relative age counter, `Auto-Poll` toggle, `Refresh`), conditional `DegradedChannelBanner` on `503`/`504`, responsive `CollapsibleSidebar` (`>=120` expanded, `90–119` 6-col rail, `<90` overlay drawer), `WorkspaceNavigator` (view history stack preserving filter state & page offsets on `Esc`/`Backspace`), and `TlmcCommandProvider` (`Ctrl+P`).
  - `TlmcTerminalApp`: root Textual `App` handling startup session resume (`GET /api/auth/me` → auto-relogin if key remembered → `AppShellScreen` or `AuthGateScreen`).

- [ ] **Step 1: Write the failing Textual Pilot headless tests for `AuthGateScreen`, TOFU modal flow, responsive sidebar breakpoints, and guarded global `Pause: stop`**

Create `tests/test_tui_auth_and_shell.py`:
```python
from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from tlmc_terminal.api.discovery import EXPECTED_SERVICE_NAME
from tlmc_terminal.auth.keyring_store import CredentialStore, EphemeralMemoryBackend
from tlmc_terminal.config.settings import LocalConfigStore
from tlmc_terminal.ui.app import TlmcTerminalApp


@pytest.mark.asyncio
async def test_auth_gate_discovers_ip_port_logs_in_and_transitions_to_shell(tmp_path: Path) -> None:
    cfg = LocalConfigStore(config_dir=tmp_path)
    vault = CredentialStore(backend=EphemeralMemoryBackend(), backend_label="TestVault", is_persistent=False)

    with respx.mock(assert_all_called=False) as router:
        router.get("https://10.0.0.8/healthz").mock(side_effect=httpx.ConnectError("refused"))
        router.get("http://10.0.0.8/healthz").mock(
            return_value=httpx.Response(
                200,
                json={"status": "ok", "service": EXPECTED_SERVICE_NAME, "timestamp_utc": "2026-12-25T10:00:00Z"},
            )
        )
        router.post("http://10.0.0.8/api/auth/login").mock(
            return_value=httpx.Response(200, json={"token": "sess_tok_1", "expires_at": "2027-01-24T00:00:00Z"})
        )
        router.get("http://10.0.0.8/api/v1/status").mock(
            return_value=httpx.Response(
                200,
                json={
                    "effective_pause": "none",
                    "config_pause": "none",
                    "redis_pause": "none",
                    "dry_run": True,
                    "problems": {"available": 10},
                    "tasks": {"READY_TO_SUBMIT": 2},
                    "running": [],
                },
            )
        )
        router.get("http://10.0.0.8/api/v1/quota").mock(
            return_value=httpx.Response(200, json={"mode": "single_account", "roles": {}})
        )
        router.get("http://10.0.0.8/api/v1/events").mock(
            return_value=httpx.Response(200, json={"items": [], "next_after_id": 0})
        )

        app = TlmcTerminalApp(config_store=cfg, credential_store=vault)
        async with app.run_test(size=(130, 36)) as pilot:
            await pilot.pause()
            server_input = app.screen.query_one("#server-address-input")
            key_input = app.screen.query_one("#access-key-input")
            server_input.value = "10.0.0.8"
            key_input.value = "my-secret-key"
            await pilot.click("#unlock-btn")
            await pilot.pause()

            assert app.screen.id == "app-shell-screen"
            assert vault.load_session("http://10.0.0.8").token == "sess_tok_1"
            assert vault.load_access_key("http://10.0.0.8") is None

            # Responsive sidebar: wide >= 120 expanded; resize to 100 collapses to rail
            sidebar = app.screen.query_one("#primary-sidebar")
            assert not sidebar.has_class("rail-collapsed")
            await pilot.resize_terminal(100, 36)
            await pilot.pause()
            assert sidebar.has_class("rail-collapsed")

            # Clicking Pause 'stop' opens ConfirmModal instead of immediately mutating
            await pilot.click("#pause-btn-stop")
            await pilot.pause()
            assert app.screen.id == "confirm-modal"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest tests/test_tui_auth_and_shell.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'tlmc_terminal.ui'`

- [ ] **Step 3: Implement `ui/theme.py`, reusable widgets/modals, `AuthGateScreen`, `AppShellScreen`, and `TlmcTerminalApp`**

Implement `ui/theme.py` registering `tlmc-dark` and `tlmc-light` Textual `Theme` instances and `APP_TCSS`. Implement `StatusBadge`, `DataTablePager`, `CodeViewer`, `MarkdownMathView`, `ConfirmModal`, `TlsTrustModal`, `HelpSheetModal`, `AuthGateScreen`, `AppShellScreen` (handling `on_resize` column breakpoints `>=120`, `90–119`, `<90`, `1`–`9`/`0` view bindings, `Ctrl+P` commands, and guarded `Pause` controls), and wire `cli.py` to launch `TlmcTerminalApp(...).run()` when invoked without exit-early flags.

- [ ] **Step 4: Run test to verify it passes and commit**

Run: `.venv/bin/pytest tests/test_tui_auth_and_shell.py -v`
Expected: PASS

```bash
git add src/tlmc_terminal/ui src/tlmc_terminal/cli.py tests/test_tui_auth_and_shell.py
git commit -m "feat(ui): add Textual theme system, AuthGate with TOFU modal, and responsive AppShell"
```

---

### Task 7: `OverviewView` Command Center & `PullRequestsView` + Shared 4-Section `PrDetailDrawer`

**Files:**
- Create: `src/tlmc_terminal/ui/drawers/__init__.py`
- Create: `src/tlmc_terminal/ui/drawers/pr_detail.py`
- Create: `src/tlmc_terminal/ui/views/overview.py`
- Create: `src/tlmc_terminal/ui/views/prs.py`
- Modify: `src/tlmc_terminal/ui/shell.py`
- Test: `tests/test_tui_overview_and_prs.py`

**Interfaces:**
- Consumes: `TelemetryStore`, `ResourceController`, `render_funnel_bar`, `build_github_proof_links`, `StatusBadge`, `DataTablePager`, `ConfirmModal`.
- Produces:
  - `OverviewView`:
    - 4 KPI cards (`Problems Synced`, `Active Tasks`, `Ready to Approve`, `Merged / Submitted`).
    - Interactive Unicode `LifecycleFunnelBar` dispatching `NavigateToView("problems", params={"local_status": seg_status})` on click/Enter.
    - Priority-sorted `ActiveTasksTable` (`READY_TO_SUBMIT` pinned first, then `!alive` / paused anomalies, then active workers; `Enter` drills into `TaskDetailView`).
    - Adaptive `QuotaPanel` rendering 3 role cards + window progress bars when `mode == "single_account"`, or Healthy Slots strip + Pooled Account Matrix when `mode == "managed"`.
    - `RecentActivityCard` (`GET /api/v1/events?limit=8` + `View All Activity` jump).
  - `PullRequestsView`: state filter pills (`All`, `open`, `merged`, `closed`, `superseded`), `DataTable`, `DataTablePager`, and `Details` trigger opening `PrDetailDrawer`.
  - `PrDetailDrawer(submission_id: int, on_mutated: Callable[[], None] | None = None)`: right-docked `ModalScreen` rendering (1) Git metadata + GitHub PR & proof links (`Main.lean`, `report.tex`, `report.pdf`, `Commit`) + copy chips, (2) AI Rejection Diagnosis + inline `Unlock Rework` modal trigger when `rejection.status == "exhausted"`, (3) Same-Problem `history[]` attempt switcher reloading drawer in-place, and (4) Markdown-rendered `pr_comments[]`.

- [ ] **Step 1: Write the failing Textual Pilot tests for `OverviewView` (both quota modes, pinned `READY_TO_SUBMIT`, funnel jump) and `PrDetailDrawer` (attempt switching & inline unlock)**

Create `tests/test_tui_overview_and_prs.py`:
```python
from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from tlmc_terminal.auth.keyring_store import CredentialStore, EphemeralMemoryBackend
from tlmc_terminal.config.settings import LocalConfigStore, ServerProfile
from tlmc_terminal.ui.app import TlmcTerminalApp


def _seed_authed_app(tmp_path: Path) -> TlmcTerminalApp:
    cfg = LocalConfigStore(config_dir=tmp_path)
    prof = cfg.upsert_profile(ServerProfile.create(raw_input="10.0.0.8", base_url="https://10.0.0.8"))
    settings = cfg.load_settings()
    settings.active_profile_id = prof.id
    settings.locale = "en"
    cfg.save_settings(settings)
    vault = CredentialStore(backend=EphemeralMemoryBackend(), backend_label="Mem", is_persistent=False)
    vault.save_session("https://10.0.0.8", "valid_tok", "2027-01-25T00:00:00Z")
    return TlmcTerminalApp(config_store=cfg, credential_store=vault)


@pytest.mark.asyncio
async def test_overview_pins_ready_to_submit_and_renders_managed_quota_and_pr_drawer(tmp_path: Path) -> None:
    app = _seed_authed_app(tmp_path)
    with respx.mock(assert_all_called=False) as router:
        router.get("https://10.0.0.8/api/auth/me").mock(
            return_value=httpx.Response(200, json={"ok": True, "session_id": 1, "expires_at": "2027-01-25T00:00:00Z"})
        )
        router.get("https://10.0.0.8/healthz").mock(
            return_value=httpx.Response(200, json={"status": "ok", "service": "tlmc-autoresolver-dashboard-server", "timestamp_utc": "2026-12-25T10:00:00Z"})
        )
        router.get("https://10.0.0.8/api/v1/status").mock(
            return_value=httpx.Response(
                200,
                json={
                    "effective_pause": "none",
                    "config_pause": "none",
                    "redis_pause": "none",
                    "dry_run": True,
                    "problems": {"available": 15, "merged": 3, "submitted": 5},
                    "tasks": {"PROVING": 1, "READY_TO_SUBMIT": 1},
                    "running": [
                        {"id": "11111111-1111-1111-1111-111111111111", "problem_id": "00000000001", "state": "PROVING", "round": 1, "pause_reason": None, "alive": True},
                        {"id": "22222222-2222-2222-2222-222222222222", "problem_id": "00000000002", "state": "READY_TO_SUBMIT", "round": 3, "pause_reason": None, "alive": False},
                    ],
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/quota").mock(
            return_value=httpx.Response(
                200,
                json={
                    "mode": "managed",
                    "slots": {"triage": 2, "prover": 4, "reviewer": 3},
                    "accounts": [
                        {"name": "agy-pool-1", "provider": "agy", "status": "active", "roles": ["prover"], "active_leases": 1, "max_concurrent": 2, "readings": []}
                    ],
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/events").mock(
            return_value=httpx.Response(200, json={"items": [], "next_after_id": 0})
        )
        router.get("https://10.0.0.8/api/v1/prs").mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": 101,
                            "task_id": "22222222-2222-2222-2222-222222222222",
                            "problem_id": "00000000002",
                            "branch": "solve-00000000002",
                            "pr_number": 42,
                            "pr_url": "https://github.com/RSI-Labs/The-Last-Math-Competition/pull/42",
                            "pr_state": "closed",
                            "attempt_no": 2,
                            "rework_of_submission_id": 100,
                            "comments_count": 1,
                            "rejection": {"id": 9, "kind": "review", "category": "proof_gap", "summary": "Missing lemma", "action_items": ["Prove helper"], "status": "exhausted", "detected_at": "2026-12-25T09:00:00Z"},
                            "created_at": "2026-12-25T08:00:00Z",
                        }
                    ],
                    "total": 1,
                    "limit": 50,
                    "offset": 0,
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/prs/101").mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": 101,
                    "task_id": "22222222-2222-2222-2222-222222222222",
                    "problem_id": "00000000002",
                    "branch": "solve-00000000002",
                    "submission_dir": "submissions/00000000002/user",
                    "commit_sha": "abcdef1234567890",
                    "pr_number": 42,
                    "pr_url": "https://github.com/RSI-Labs/The-Last-Math-Competition/pull/42",
                    "pr_state": "closed",
                    "attempt_no": 2,
                    "rework_of_submission_id": 100,
                    "rejection": {"id": 9, "kind": "review", "category": "proof_gap", "summary": "Missing lemma", "action_items": ["Prove helper"], "status": "exhausted", "detected_at": "2026-12-25T09:00:00Z"},
                    "pr_comments": [{"author": "maintainer", "state": "CHANGES_REQUESTED", "body": "Please fix lemma", "created_at": "2026-12-25T08:30:00Z"}],
                    "history": [
                        {"id": 100, "task_id": "00000000-0000-0000-0000-000000000001", "pr_number": 39, "pr_url": None, "pr_state": "superseded", "attempt_no": 1, "created_at": "2026-12-24T08:00:00Z"},
                        {"id": 101, "task_id": "22222222-2222-2222-2222-222222222222", "pr_number": 42, "pr_url": None, "pr_state": "closed", "attempt_no": 2, "created_at": "2026-12-25T08:00:00Z"},
                    ],
                    "created_at": "2026-12-25T08:00:00Z",
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/config").mock(return_value=httpx.Response(200, json={}))

        async with app.run_test(size=(130, 38)) as pilot:
            await pilot.pause()
            active_tbl = app.screen.query_one("#overview-active-tasks-table")
            first_row_key = list(active_tbl.rows.keys())[0].value
            assert first_row_key == "22222222-2222-2222-2222-222222222222"

            # Switch to Pull Requests view ('4') and open PrDetailDrawer
            await pilot.press("4")
            await pilot.pause()
            await pilot.click("#pr-details-btn-101")
            await pilot.pause()
            assert app.screen.id == "pr-detail-drawer"
            assert app.screen.query_one("#pr-unlock-rework-btn") is not None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest tests/test_tui_overview_and_prs.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'tlmc_terminal.ui.views.overview'`

- [ ] **Step 3: Implement `PrDetailDrawer`, `OverviewView`, and `PullRequestsView` and register in `AppShellScreen`**

Implement `src/tlmc_terminal/ui/drawers/pr_detail.py`, `src/tlmc_terminal/ui/views/overview.py`, and `src/tlmc_terminal/ui/views/prs.py` adhering to Spec §5.2 and §5.7, and mount them into `WorkspaceNavigator` inside `ui/shell.py`.

- [ ] **Step 4: Run test to verify it passes and commit**

Run: `.venv/bin/pytest tests/test_tui_overview_and_prs.py -v`
Expected: PASS

```bash
git add src/tlmc_terminal/ui/drawers/pr_detail.py src/tlmc_terminal/ui/views/overview.py src/tlmc_terminal/ui/views/prs.py src/tlmc_terminal/ui/shell.py tests/test_tui_overview_and_prs.py
git commit -m "feat(ui): implement Overview command center, PullRequests view, and PrDetailDrawer"
```

---

### Task 8: `ProblemsView` (Debounced Filters & Back-Stack Restoration) and `ProblemDetailView` (`65%/35%` Split, Math Reader, `UNPROVABLE.md`, & Rework/Reset Controls)

**Files:**
- Create: `src/tlmc_terminal/ui/drawers/agent_trace.py`
- Create: `src/tlmc_terminal/ui/views/problems.py`
- Create: `src/tlmc_terminal/ui/views/problem_detail.py`
- Modify: `src/tlmc_terminal/ui/shell.py`
- Test: `tests/test_tui_problems.py`

**Interfaces:**
- Consumes: `MarkdownMathView`, `PrDetailDrawer`, `ConfirmModal`, `DataTablePager`, `WorkspaceNavigator`.
- Produces:
  - `AgentTracePane(task_id: str | None = None, initial_run_id: int | None = None, highlight_step_idx: int | None = None, single_run_only: bool = False)` and `AgentRunTraceDrawer(run_id: int)` (reusable single-run inspector opened from `TriageDiagnosticsCard` and full multi-run trace pane reused in `TaskDetailView`).
  - `ProblemsView`: quick status pills, `local_status` & `upstream_status` selects, `min_triage` input, `300ms` debounced `q` search, `likely_false` & `foreign_open_prs` badges, pagination, and state snapshot serialization for `WorkspaceNavigator` history restoration.
  - `ProblemDetailView(problem_id: str)`: responsive 65%/35% split (`>=120 cols`) / vertical stack (`<120 cols`), `[Rendered | Raw Markdown]` conjecture statement reader, conditional `UNPROVABLE.md` card (`GET problems/:id/unprovable-report`), 3-tab relational table (`Tasks` / `Submissions` / `Rejections`), `TriageDiagnosticsCard`, `ForeignOpenPrs` alert card, rework limit override (`PUT problems/:id/rework/limit`), `Unlock Rework` modal (`POST problems/:id/rework/unlock`), and destructive `Reset Problem` modal (`POST problems/:id/reset`).

- [ ] **Step 1: Write the failing Textual Pilot tests for `ProblemsView` filter restoration and `ProblemDetailView` math toggle, `UNPROVABLE.md`, and guarded Reset**

Create `tests/test_tui_problems.py`:
```python
from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from tests.test_tui_overview_and_prs import _seed_authed_app


@pytest.mark.asyncio
async def test_problems_filter_drilldown_back_restoration_and_problem_detail_ops(tmp_path: Path) -> None:
    app = _seed_authed_app(tmp_path)
    with respx.mock(assert_all_called=False) as router:
        router.get("https://10.0.0.8/api/auth/me").mock(return_value=httpx.Response(200, json={"ok": True}))
        router.get("https://10.0.0.8/healthz").mock(return_value=httpx.Response(200, json={"status": "ok", "service": "tlmc-autoresolver-dashboard-server", "timestamp_utc": "2026-12-25T10:00:00Z"}))
        router.get("https://10.0.0.8/api/v1/status").mock(return_value=httpx.Response(200, json={"effective_pause": "none", "config_pause": "none", "redis_pause": "none", "dry_run": True, "problems": {}, "tasks": {}, "running": []}))
        router.get("https://10.0.0.8/api/v1/quota").mock(return_value=httpx.Response(200, json={"mode": "single_account", "roles": {}}))
        router.get("https://10.0.0.8/api/v1/events").mock(return_value=httpx.Response(200, json={"items": [], "next_after_id": 0}))
        router.get("https://10.0.0.8/api/v1/problems").mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "00000000042",
                            "local_status": "unprovable",
                            "upstream_status": "open",
                            "first_solver": None,
                            "triage_score": 0.88,
                            "triage_notes": {"est_difficulty": "hard", "well_defined": True, "likely_false": True, "agent_run_id": 77},
                            "unprovable_category": "counterexample",
                            "rework_max_submissions": 3,
                            "submissions": 1,
                            "foreign_open_prs": [{"number": 19, "author": "bob", "url": "https://github.com/org/repo/pull/19"}],
                            "last_synced_at": "2026-12-25T09:50:00Z",
                        }
                    ],
                    "total": 1,
                    "limit": 50,
                    "offset": 0,
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/problems/00000000042").mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": "00000000042",
                    "local_status": "unprovable",
                    "upstream_status": "open",
                    "first_solver": None,
                    "triage_score": 0.88,
                    "triage_notes": {"est_difficulty": "hard", "well_defined": True, "likely_false": True, "agent_run_id": 77},
                    "unprovable_category": "counterexample",
                    "rework_max_submissions": 3,
                    "effective_rework_limit": 3,
                    "foreign_open_prs": [{"number": 19, "author": "bob", "url": "https://github.com/org/repo/pull/19"}],
                    "last_synced_at": "2026-12-25T09:50:00Z",
                    "statement_md": "Conjecture: $\\forall n \\in \\mathbb{N}, n \\geq 0$.",
                    "statement_truncated": False,
                    "tasks": [{"id": "33333333-3333-3333-3333-333333333333", "state": "UNPROVABLE", "outcome": "unprovable", "round": 2, "prover_model": "glm-5", "submit_approved": False, "rework_of_submission_id": None, "pause_reason": None, "created_at": "2026-12-25T08:00:00Z", "finished_at": "2026-12-25T09:00:00Z"}],
                    "submissions": [],
                    "rejections": [],
                },
            )
        )
        router.get("https://10.0.0.8/api/v1/problems/00000000042/unprovable-report").mock(
            return_value=httpx.Response(200, json={"problem_id": "00000000042", "path": "UNPROVABLE.md", "content": "Counterexample at $n = 3$.", "truncated": False})
        )
        reset_route = router.post("https://10.0.0.8/api/v1/problems/00000000042/reset").mock(
            return_value=httpx.Response(200, json={"ok": True})
        )

        async with app.run_test(size=(130, 40)) as pilot:
            await pilot.pause()
            await pilot.press("2")
            await pilot.pause()
            await pilot.click("#pill-local-unprovable")
            await pilot.pause()

            # Drill into Problem 00000000042
            await pilot.click("#problem-open-00000000042")
            await pilot.pause()
            assert app.screen.query_one("#unprovable-report-card") is not None

            # Trigger guarded Reset Problem confirmation
            await pilot.click("#problem-reset-btn")
            await pilot.pause()
            assert app.screen.id == "confirm-modal"
            await pilot.click("#confirm-accept-btn")
            await pilot.pause()
            assert reset_route.called is True

            # Pop back to ProblemsView and verify filter pill stayed 'unprovable'
            await pilot.press("escape")
            await pilot.pause()
            assert app.screen.query_one("#pill-local-unprovable").has_class("active-pill")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest tests/test_tui_problems.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'tlmc_terminal.ui.views.problems'`

- [ ] **Step 3: Implement `AgentTracePane` / `AgentRunTraceDrawer`, `ProblemsView`, and `ProblemDetailView`**

Implement `src/tlmc_terminal/ui/drawers/agent_trace.py`, `src/tlmc_terminal/ui/views/problems.py`, and `src/tlmc_terminal/ui/views/problem_detail.py` adhering to Spec §5.3 and §5.4, and wire route navigation into `WorkspaceNavigator`.

- [ ] **Step 4: Run test to verify it passes and commit**

Run: `.venv/bin/pytest tests/test_tui_problems.py -v`
Expected: PASS

```bash
git add src/tlmc_terminal/ui/drawers/agent_trace.py src/tlmc_terminal/ui/views/problems.py src/tlmc_terminal/ui/views/problem_detail.py src/tlmc_terminal/ui/shell.py tests/test_tui_problems.py
git commit -m "feat(ui): add Problems list, ProblemDetail 65/35 split reader, and AgentTrace drawer"
```

---

### Task 9: `TasksView` & `TaskDetailView` (4-Tab Pipeline / Artifacts + PDF Export & Launch / Trace / Events, `Approve`, `Resume`, & `RebindAccountModal`)

**Files:**
- Create: `src/tlmc_terminal/ui/modals/rebind_account.py`
- Create: `src/tlmc_terminal/ui/views/tasks.py`
- Create: `src/tlmc_terminal/ui/views/task_detail.py`
- Modify: `src/tlmc_terminal/ui/shell.py`
- Test: `tests/test_tui_tasks.py`

**Interfaces:**
- Consumes: `ResourceController`, `AgentTracePane`, `PrDetailDrawer`, `CodeViewer`, `MarkdownMathView`, `ConfirmModal`, `TlmcApiClient.download_task_pdf`, `open_external_target`.
- Produces:
  - `RebindAccountModal(task_id: str, on_rebound: Callable[[], None])`: 3-mode radio form (`Auto-select` `{"auto": True}`, listed prover accounts from `GET /api/v1/accounts?role=prover` `{"account": name}`, or manual input `{"account": text}`).
  - `TasksView`: `15s` silent SWR poll, quick filter pills + full 13-state `Select`, crash & heartbeat indicators, pagination.
  - `TaskDetailView(task_id: str, initial_tab: str = "pipeline", initial_round: int | None = None, initial_run_id: int | None = None, highlight_step_idx: int | None = None)`:
    - `15s` silent SWR poll **preserving `selected_round_n`, active tab, scroll position, and open log disclosures**.
    - Emerald `READY_TO_SUBMIT` banner + guarded `Approve Submission` (`POST submissions/:id/approve`).
    - Conditional `Resume Task` (`POST tasks/:id/resume`) & `Rebind Account` (`RebindAccountModal`).
    - 4 Tabs: `Pipeline` (`RoundPipelineInspector`: `ChecksMatrix` 6 checks + auto-expanded failing build logs + `ReviewVerdictPane` 4 gates + graded `ReviewIssue` cards + `[Structured | Raw JSON]` toggle), `Artifacts` (`ArtifactExplorerPane`: source selector + file list + `CodeViewer` + `MarkdownMathView` + `report.pdf` `Save PDF As…` & `Open in System PDF Viewer`), `Trace` (`AgentTracePane` with deep-link `run_id` & `step_idx` focus), and `Events`.

- [ ] **Step 1: Write the failing Textual Pilot tests for round preservation across polls, 6-check matrix, `Approve Submission`, `RebindAccountModal`, and `report.pdf` save**

Create `tests/test_tui_tasks.py`:
```python
from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from tests.test_tui_overview_and_prs import _seed_authed_app


@pytest.mark.asyncio
async def test_task_detail_preserves_selected_round_approves_submission_and_exports_pdf(tmp_path: Path) -> None:
    app = _seed_authed_app(tmp_path)
    tid = "44444444-4444-4444-4444-444444444444"

    with respx.mock(assert_all_called=False) as router:
        router.get("https://10.0.0.8/api/auth/me").mock(return_value=httpx.Response(200, json={"ok": True}))
        router.get("https://10.0.0.8/healthz").mock(return_value=httpx.Response(200, json={"status": "ok", "service": "tlmc-autoresolver-dashboard-server", "timestamp_utc": "2026-12-25T10:00:00Z"}))
        router.get("https://10.0.0.8/api/v1/status").mock(return_value=httpx.Response(200, json={"effective_pause": "none", "config_pause": "none", "redis_pause": "none", "dry_run": True, "problems": {}, "tasks": {"READY_TO_SUBMIT": 1}, "running": []}))
        router.get("https://10.0.0.8/api/v1/quota").mock(return_value=httpx.Response(200, json={"mode": "single_account", "roles": {}}))
        router.get("https://10.0.0.8/api/v1/events").mock(return_value=httpx.Response(200, json={"items": [], "next_after_id": 0}))
        router.get("https://10.0.0.8/api/v1/tasks").mock(
            return_value=httpx.Response(
                200,
                json={
                    "items": [{"id": tid, "problem_id": "00000000007", "state": "READY_TO_SUBMIT", "outcome": None, "round": 2, "prover_provider": "zcode", "prover_model": "glm-5", "submit_approved": False, "rework_of_submission_id": None, "pause_reason": None, "crash_count": 0, "alive": False, "created_at": "2026-12-25T08:00:00Z", "finished_at": None}],
                    "total": 1,
                    "limit": 50,
                    "offset": 0,
                },
            )
        )
        router.get(f"https://10.0.0.8/api/v1/tasks/{tid}").mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": tid,
                    "problem_id": "00000000007",
                    "state": "READY_TO_SUBMIT",
                    "outcome": None,
                    "round": 2,
                    "prover_provider": "zcode",
                    "prover_model": "glm-5",
                    "submit_approved": False,
                    "rework_of_submission_id": None,
                    "pause_reason": None,
                    "crash_count": 0,
                    "alive": False,
                    "resume_stage": None,
                    "resume_after": None,
                    "rework_context": None,
                    "created_at": "2026-12-25T08:00:00Z",
                    "finished_at": None,
                    "submission": None,
                    "events": [{"id": 1, "type": "round_accepted", "payload": {"round": 2}, "ts": "2026-12-25T09:00:00Z"}],
                    "rounds": [
                        {"id": 10, "n": 1, "status": "REJECTED", "check_result": {"ok": False, "items": [{"name": "lake_build", "ok": False, "detail": "error: unknown identifier"}]}, "reviewer_provider": "agy", "reviewer_model": "gemini", "review_verdict": None, "started_at": "2026-12-25T08:00:00Z", "finished_at": "2026-12-25T08:20:00Z"},
                        {"id": 11, "n": 2, "status": "ACCEPTED", "check_result": {"ok": True, "items": [{"name": "lake_build", "ok": True, "detail": ""}]}, "reviewer_provider": "agy", "reviewer_model": "gemini", "review_verdict": {"pass": True, "compiled": True, "semantic_match": True, "format_ok": True, "summary": "Verified.", "issues": []}, "started_at": "2026-12-25T08:21:00Z", "finished_at": "2026-12-25T08:55:00Z"},
                    ],
                },
            )
        )
        router.get(f"https://10.0.0.8/api/v1/tasks/{tid}/artifacts").mock(
            return_value=httpx.Response(
                200,
                json={"task_id": tid, "source": "workspace", "available_sources": ["workspace"], "items": [{"path": "submission/report.pdf", "size_bytes": 1024, "kind": "pdf"}]},
            )
        )
        router.get(f"https://10.0.0.8/api/v1/tasks/{tid}/artifacts/pdf").mock(
            return_value=httpx.Response(200, content=b"%PDF-1.7-proof", headers={"Content-Type": "application/pdf"})
        )
        approve_route = router.post(f"https://10.0.0.8/api/v1/submissions/{tid}/approve").mock(
            return_value=httpx.Response(200, json={"result": "approved"})
        )

        async with app.run_test(size=(130, 40)) as pilot:
            await pilot.pause()
            await pilot.press("3")
            await pilot.pause()
            await pilot.click(f"#task-open-{tid[:8]}")
            await pilot.pause()

            # Select Round 1 and trigger background reload — Round 1 must stay selected
            await pilot.click("#round-select-1")
            await pilot.pause()
            await pilot.press("r")
            await pilot.pause()
            detail_view = app.screen.query_one("#task-detail-view")
            assert detail_view.selected_round_n == 1

            # Approve submission via guarded modal
            await pilot.click("#approve-submission-btn")
            await pilot.pause()
            assert app.screen.id == "confirm-modal"
            await pilot.click("#confirm-accept-btn")
            await pilot.pause()
            assert approve_route.called is True

            # Switch to Artifacts tab and export report.pdf
            await pilot.click("#task-tab-artifacts")
            await pilot.pause()
            dest_file = tmp_path / "exported-report.pdf"
            app.screen.query_one("#pdf-dest-input").value = str(dest_file)
            await pilot.click("#pdf-save-btn")
            await pilot.pause()
            assert dest_file.read_bytes() == b"%PDF-1.7-proof"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest tests/test_tui_tasks.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'tlmc_terminal.ui.views.tasks'`

- [ ] **Step 3: Implement `RebindAccountModal`, `TasksView`, and `TaskDetailView`**

Implement `src/tlmc_terminal/ui/modals/rebind_account.py`, `src/tlmc_terminal/ui/views/tasks.py`, and `src/tlmc_terminal/ui/views/task_detail.py` (`RoundPipelineInspector`, `ChecksMatrix`, `ReviewVerdictPane`, `ArtifactExplorerPane`) per Spec §5.5 and §5.6, and register routes in `ui/shell.py`.

- [ ] **Step 4: Run test to verify it passes and commit**

Run: `.venv/bin/pytest tests/test_tui_tasks.py -v`
Expected: PASS

```bash
git add src/tlmc_terminal/ui/modals/rebind_account.py src/tlmc_terminal/ui/views/tasks.py src/tlmc_terminal/ui/views/task_detail.py src/tlmc_terminal/ui/shell.py tests/test_tui_tasks.py
git commit -m "feat(ui): add Tasks list, 4-tab TaskDetail inspector, PDF export, and RebindAccount modal"
```

---

### Task 10: `ContextView` Full-Text Search (with Trace Deep-Linking) and `ActivityView` (Incremental Live Events + Audit Logs)

**Files:**
- Create: `src/tlmc_terminal/ui/views/context.py`
- Create: `src/tlmc_terminal/ui/views/activity.py`
- Modify: `src/tlmc_terminal/ui/shell.py`
- Test: `tests/test_tui_context_and_activity.py`

**Interfaces:**
- Consumes: `render_fts_highlighted_text`, `ResourceController`, `DataTablePager`, `WorkspaceNavigator`.
- Produces:
  - `ContextView` (`5`): `q`, `problem_id`, `task_id`, `agent` (`zcode`|`agy`|`codex`), `kind` (`thinking`|`text`|`tool_call`|`tool_result`) search form; highlighted FTS hit cards; `Open in Trace →` dispatching `NavigateToTaskDetail(task_id=hit.task_id, tab="trace", run_id=hit.run_id, step_idx=hit.step_idx)`.
  - `ActivityView` (`6`):
    - `Events` tab: `after_id` cursor incremental fetcher (`8s` live-tail toggle, 500-event ring buffer, 6 category pills `all|transitions|accounts|prs_sync|audit_ctl|errors`, entity search filter).
    - `Audit Logs` tab: `GET /api/v1/audit-logs` with `method` (`GET|POST|PUT|DELETE`), `status` integer input, `200ms` debounced `q` search, and `DataTablePager` (`limit=50`).

- [ ] **Step 1: Write the failing Textual Pilot tests for `ContextView` deep-link trace jump and `ActivityView` incremental cursor + Audit Logs**

Create `tests/test_tui_context_and_activity.py`:
```python
from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from tests.test_tui_overview_and_prs import _seed_authed_app


@pytest.mark.asyncio
async def test_context_search_jumps_to_task_trace_and_activity_loads_events_and_audit(tmp_path: Path) -> None:
    app = _seed_authed_app(tmp_path)
    tid = "55555555-5555-5555-5555-555555555555"

    with respx.mock(assert_all_called=False) as router:
        router.get("https://10.0.0.8/api/auth/me").mock(return_value=httpx.Response(200, json={"ok": True}))
        router.get("https://10.0.0.8/healthz").mock(return_value=httpx.Response(200, json={"status": "ok", "service": "tlmc-autoresolver-dashboard-server", "timestamp_utc": "2026-12-25T10:00:00Z"}))
        router.get("https://10.0.0.8/api/v1/status").mock(return_value=httpx.Response(200, json={"effective_pause": "none", "config_pause": "none", "redis_pause": "none", "dry_run": True, "problems": {}, "tasks": {}, "running": []}))
        router.get("https://10.0.0.8/api/v1/quota").mock(return_value=httpx.Response(200, json={"mode": "single_account", "roles": {}}))
        router.get("https://10.0.0.8/api/v1/events").mock(
            return_value=httpx.Response(
                200,
                json={"items": [{"id": 12, "task_id": tid, "problem_id": "00000000009", "type": "ctl_pause_set", "payload": {"level": "drain"}, "ts": "2026-12-25T09:59:00Z"}], "next_after_id": 12},
            )
        )
        router.get("https://10.0.0.8/api/v1/audit-logs").mock(
            return_value=httpx.Response(
                200,
                json={"items": [{"id": 1, "ts": "2026-12-25T09:59:00Z", "session_id": 1, "method": "POST", "path": "/api/v1/pause", "status": 200, "detail": {"action": "pause.set"}}], "total": 1, "limit": 50, "offset": 0},
            )
        )
        router.get("https://10.0.0.8/api/v1/ctx/search").mock(
            return_value=httpx.Response(
                200,
                json={"items": [{"run_id": 88, "step_idx": 14, "kind": "thinking", "agent": "agy", "role": "prover", "problem_id": "00000000009", "task_id": tid, "round_n": 1, "snippet": "Apply <<Cauchy-Schwarz>> inequality"}]},
            )
        )
        router.get(f"https://10.0.0.8/api/v1/tasks/{tid}").mock(
            return_value=httpx.Response(200, json={"id": tid, "problem_id": "00000000009", "state": "PROVING", "outcome": None, "round": 1, "prover_provider": "agy", "prover_model": "gemini", "submit_approved": False, "rework_of_submission_id": None, "pause_reason": None, "crash_count": 0, "alive": True, "resume_stage": None, "resume_after": None, "rework_context": None, "created_at": "2026-12-25T09:00:00Z", "finished_at": None, "submission": None, "rounds": [], "events": []})
        )
        router.get("https://10.0.0.8/api/v1/ctx/runs").mock(
            return_value=httpx.Response(200, json={"items": [{"id": 88, "task_id": tid, "problem_id": "00000000009", "round_n": 1, "account_id": None, "account_name": None, "agent": "agy", "role": "prover", "session_id": None, "exit_code": 0, "timed_out": False, "failure_kind": None, "failure_code": None, "input_tokens": 100, "output_tokens": 50, "started_at": None, "ended_at": None, "archived": True, "step_count": 20}], "total": 1, "limit": 50, "offset": 0})
        )
        router.get("https://10.0.0.8/api/v1/ctx/runs/88/steps").mock(
            return_value=httpx.Response(200, json={"run": {"id": 88, "agent": "agy", "role": "prover", "archived": True, "step_count": 20}, "items": [{"id": 501, "step_idx": 14, "kind": "thinking", "content": "Apply Cauchy-Schwarz inequality", "truncated": False, "ts": "2026-12-25T09:10:00Z"}], "total": 1, "limit": 100, "offset": 0})
        )

        async with app.run_test(size=(130, 38)) as pilot:
            await pilot.pause()
            await pilot.press("5")
            await pilot.pause()
            app.screen.query_one("#ctx-search-q").value = "Cauchy-Schwarz"
            await pilot.click("#ctx-search-submit")
            await pilot.pause()
            await pilot.click("#ctx-open-trace-88-14")
            await pilot.pause()

            detail = app.screen.query_one("#task-detail-view")
            assert detail.active_tab == "trace"

            # Switch to Activity ('6') and verify Audit Logs tab
            await pilot.press("6")
            await pilot.pause()
            await pilot.click("#activity-tab-audit")
            await pilot.pause()
            audit_tbl = app.screen.query_one("#audit-logs-table")
            assert len(audit_tbl.rows) == 1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest tests/test_tui_context_and_activity.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'tlmc_terminal.ui.views.context'`

- [ ] **Step 3: Implement `ContextView` and `ActivityView`**

Implement `src/tlmc_terminal/ui/views/context.py` and `src/tlmc_terminal/ui/views/activity.py` adhering to Spec §5.8 and §5.9, and register both in `ui/shell.py`.

- [ ] **Step 4: Run test to verify it passes and commit**

Run: `.venv/bin/pytest tests/test_tui_context_and_activity.py -v`
Expected: PASS

```bash
git add src/tlmc_terminal/ui/views/context.py src/tlmc_terminal/ui/views/activity.py src/tlmc_terminal/ui/shell.py tests/test_tui_context_and_activity.py
git commit -m "feat(ui): add Context FTS search with Trace deep-linking and Activity/Audit views"
```

---

### Task 11: `AccountsView` (`AccountDetailDrawer`, `AccountLimitsModal`, `409` Force-Remove, Braille Chart), `ReworkView`, and `SystemView` (Daemons, Watermarks, & Session Revocation)

**Files:**
- Create: `src/tlmc_terminal/ui/modals/account_limits.py`
- Create: `src/tlmc_terminal/ui/drawers/account_detail.py`
- Create: `src/tlmc_terminal/ui/views/accounts.py`
- Create: `src/tlmc_terminal/ui/views/rework.py`
- Create: `src/tlmc_terminal/ui/views/system.py`
- Modify: `src/tlmc_terminal/ui/shell.py`
- Test: `tests/test_tui_accounts_rework_system.py`

**Interfaces:**
- Consumes: `render_braille_timeseries`, `PrDetailDrawer`, `ConfirmModal`, `DataTablePager`.
- Produces:
  - `AccountsView` (`7`), `AccountDetailDrawer`, `AccountLimitsModal` (supporting `provider`/`role`/`status` filters, single-account notice, Enable, Disable with reason, Force Refresh, Limits editing across all 9 parameters, two-step `409 pinned_tasks` Force Remove + `purge_sandbox`, and Braille `QuotaSnapshotsChart`).
  - `ReworkView` (`8`): rejection status KPI strip, rework policy form saving via `PUT /api/v1/config`, and Tracked Rejections table linked to `PrDetailDrawer` & inline `Unlock`.
  - `SystemView` (`9`): Supervisor warning banner, Daemons status grid, Redis Watermarks bars, paginated Sync Runs table, and Active Auth Sessions table (`Revoke` single session & `Revoke All Others` via `/api/auth/sessions/*`).

- [ ] **Step 1: Write the failing Textual Pilot tests for `AccountDetailDrawer` (`409 pinned_tasks` escalation & limits edit), `ReworkView`, and `SystemView` session revocation**

Create `tests/test_tui_accounts_rework_system.py`:
```python
from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx

from tests.test_tui_overview_and_prs import _seed_authed_app


@pytest.mark.asyncio
async def test_accounts_409_force_remove_rework_save_and_system_session_revoke(tmp_path: Path) -> None:
    app = _seed_authed_app(tmp_path)

    with respx.mock(assert_all_called=False) as router:
        router.get("https://10.0.0.8/api/auth/me").mock(return_value=httpx.Response(200, json={"ok": True}))
        router.get("https://10.0.0.8/healthz").mock(return_value=httpx.Response(200, json={"status": "ok", "service": "tlmc-autoresolver-dashboard-server", "timestamp_utc": "2026-12-25T10:00:00Z"}))
        router.get("https://10.0.0.8/api/v1/status").mock(return_value=httpx.Response(200, json={"effective_pause": "none", "config_pause": "none", "redis_pause": "none", "dry_run": True, "problems": {}, "tasks": {}, "running": []}))
        router.get("https://10.0.0.8/api/v1/quota").mock(return_value=httpx.Response(200, json={"mode": "managed", "slots": {}, "accounts": []}))
        router.get("https://10.0.0.8/api/v1/events").mock(return_value=httpx.Response(200, json={"items": [], "next_after_id": 0}))

        router.get("https://10.0.0.8/api/v1/accounts").mock(
            return_value=httpx.Response(
                200,
                json={"mode": "managed", "accounts": [{"id": "a1", "name": "zcode-1", "provider": "zcode", "subject": "op@example.com", "roles": ["prover"], "priority": 10, "status": "active", "status_reason": None, "cooldown_until": None, "consecutive_rate_limits": 0, "max_concurrent": 2, "active_leases": 0, "token_expires_at": None, "created_at": "2026-12-20T00:00:00Z"}]},
            )
        )
        router.get("https://10.0.0.8/api/v1/accounts/zcode-1").mock(
            return_value=httpx.Response(
                200,
                json={
                    "account": {"id": "a1", "name": "zcode-1", "provider": "zcode", "subject": "op@example.com", "roles": ["prover"], "priority": 10, "status": "active", "status_reason": None, "cooldown_until": None, "consecutive_rate_limits": 0, "max_concurrent": 2, "active_leases": 0, "token_expires_at": None, "created_at": "2026-12-20T00:00:00Z"},
                    "snapshots": [{"id": 1, "provider": "zcode", "window": "five_hour", "remaining_fraction": 0.75, "reset_at": None, "taken_at": "2026-12-25T09:00:00Z"}],
                    "pinned_tasks": 2,
                    "recent_events": [],
                },
            )
        )

        delete_calls: list[dict] = []

        def handle_delete(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            delete_calls.append(body)
            if not body.get("force"):
                return httpx.Response(409, json={"error": "pinned_tasks", "detail": "2 tasks pinned"})
            return httpx.Response(200, json={"removed": True})

        router.delete("https://10.0.0.8/api/v1/accounts/zcode-1").mock(side_effect=handle_delete)

        router.get("https://10.0.0.8/api/v1/system/health").mock(
            return_value=httpx.Response(200, json={"supervisor_available": True, "daemons": [{"name": "scheduler", "alive": True, "heartbeat_ts": 1766656800, "age_seconds": 3, "pid": 1234, "host": "node1", "lock_held": True, "supervisor_state": "RUNNING"}], "redis": {"lake_slots_used": 1, "lake_slots_total": 4, "archive_queue_len": 0, "pr_rate_last_hour": 1, "pr_rate_limit": 5, "effective_concurrency": 2, "max_parallel": 4, "pause": "none"}})
        )
        router.get("https://10.0.0.8/api/v1/sync-runs").mock(return_value=httpx.Response(200, json={"items": [], "total": 0, "limit": 20, "offset": 0}))
        router.get("https://10.0.0.8/api/auth/sessions").mock(
            return_value=httpx.Response(
                200,
                json={"items": [{"id": 1, "created_at": "2026-12-25T08:00:00Z", "last_seen_at": "2026-12-25T10:00:00Z", "expires_at": "2027-01-24T10:00:00Z", "ip": "127.0.0.1", "revoked": False, "is_current": True}, {"id": 2, "created_at": "2026-12-24T08:00:00Z", "last_seen_at": "2026-12-24T10:00:00Z", "expires_at": "2027-01-23T10:00:00Z", "ip": "10.0.0.99", "revoked": False, "is_current": False}]},
            )
        )
        revoke_others = router.post("https://10.0.0.8/api/auth/sessions/revoke-others").mock(
            return_value=httpx.Response(200, json={"revoked_count": 1})
        )

        async with app.run_test(size=(130, 40)) as pilot:
            await pilot.pause()
            # Accounts ('7'): open zcode-1 drawer, trigger Remove -> 409 escalates to Force Remove
            await pilot.press("7")
            await pilot.pause()
            await pilot.click("#acct-details-zcode-1")
            await pilot.pause()
            await pilot.click("#acct-remove-btn")
            await pilot.pause()
            await pilot.click("#confirm-accept-btn")
            await pilot.pause()
            assert delete_calls[0]["force"] is False
            assert app.screen.id == "confirm-modal"  # escalated force-remove modal
            await pilot.click("#confirm-accept-btn")
            await pilot.pause()
            assert delete_calls[1]["force"] is True

            # System ('9'): revoke other sessions
            await pilot.press("9")
            await pilot.pause()
            await pilot.click("#revoke-other-sessions-btn")
            await pilot.pause()
            await pilot.click("#confirm-accept-btn")
            await pilot.pause()
            assert revoke_others.called is True
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest tests/test_tui_accounts_rework_system.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'tlmc_terminal.ui.views.accounts'`

- [ ] **Step 3: Implement `AccountLimitsModal`, `AccountDetailDrawer`, `AccountsView`, `ReworkView`, and `SystemView`**

Implement `src/tlmc_terminal/ui/modals/account_limits.py`, `src/tlmc_terminal/ui/drawers/account_detail.py`, `src/tlmc_terminal/ui/views/accounts.py`, `src/tlmc_terminal/ui/views/rework.py`, and `src/tlmc_terminal/ui/views/system.py` per Spec §5.10, §5.11, and §5.12, and register in `ui/shell.py`.

- [ ] **Step 4: Run test to verify it passes and commit**

Run: `.venv/bin/pytest tests/test_tui_accounts_rework_system.py -v`
Expected: PASS

```bash
git add src/tlmc_terminal/ui/modals/account_limits.py src/tlmc_terminal/ui/drawers/account_detail.py src/tlmc_terminal/ui/views/accounts.py src/tlmc_terminal/ui/views/rework.py src/tlmc_terminal/ui/views/system.py src/tlmc_terminal/ui/shell.py tests/test_tui_accounts_rework_system.py
git commit -m "feat(ui): add Accounts pool with 409 force-remove/charts, Rework center, and System view"
```

---

### Task 12: Full 60+ Field `ConfigView` (`FallbackChainModal`, `StringListModal`, Protected Guard, Revision Diffs) & Cross-Platform PyInstaller Build Hardening

**Files:**
- Create: `src/tlmc_terminal/ui/modals/fallback_chain.py`
- Create: `src/tlmc_terminal/ui/modals/string_list.py`
- Create: `src/tlmc_terminal/ui/views/config_fields.py`
- Create: `src/tlmc_terminal/ui/views/config.py`
- Modify: `src/tlmc_terminal/ui/shell.py`
- Modify: `.github/workflows/build.yml`
- Modify: `README.md`
- Test: `tests/test_tui_config.py`

**Interfaces:**
- Consumes: `TlmcApiClient`, `ResourceController`, `ConfirmModal`.
- Produces:
  - `DOMAIN_GROUPS`, `EDITABLE_FIELDS`, `PROTECTED_FIELDS` in `src/tlmc_terminal/ui/views/config_fields.py` (1:1 port of all 60+ basic, advanced, and protected fields in `Frontend/src/features/config/configFields.ts`).
  - `FallbackChainModal(field_path: str, initial: list[RoleFallbackSpec], on_apply: Callable[[list[RoleFallbackSpec]], None])` & `StringListModal(field_path: str, initial: list[str], on_apply: Callable[[list[str]], None])`.
  - `ConfigView` (`0`): `[Basic | Advanced]` toggle, 5 editable domain cards, per-field dirty amber highlight + `was <original>` + `↺ Revert`, sticky `UnsavedChangesBar` (`Discard` / `Save Changes` sending minimal `{"patch": ...}`), Protected Safety Settings card (`Edit Protected…` unlock + mandatory audit `reason` + confirmation checkbox sending `{"patch": ..., "confirm": True, "reason": ...}`), collapsible `config/schema` prefix viewer, and `RevisionDiffTable` (`[old]` strikethrough → `[new]` emerald).
  - Updated `.github/workflows/build.yml` bundling `rich._unicode_data`, `textual.widgets`, and OS-specific `keyring.backends.{macOS,Windows,SecretService}` into PyInstaller `--onefile` artifacts and verifying `--version`, `--info`, and `--help` on `macos-latest`, `windows-latest`, and `ubuntu-latest`.

- [ ] **Step 1: Write the failing Textual Pilot tests for `ConfigView` minimal patch diffing, `FallbackChainModal`, Protected unlock audit enforcement, and Revision Diff rendering**

Create `tests/test_tui_config.py`:
```python
from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx

from tests.test_tui_overview_and_prs import _seed_authed_app
from tlmc_terminal.ui.views.config_fields import EDITABLE_FIELDS, PROTECTED_FIELDS


def test_config_field_registry_covers_all_editable_and_protected_web_keys() -> None:
    editable_paths = {f.path for f in EDITABLE_FIELDS}
    protected_paths = {f.path for f in PROTECTED_FIELDS}
    assert {"max_parallel", "triage.fallbacks", "prover.fallbacks", "reviewer.fallbacks", "rework.resubmit_strategy"} <= editable_paths
    assert {"dry_run", "isolation.enabled", "isolation.blocked_urls", "control.read_workers"} <= protected_paths


@pytest.mark.asyncio
async def test_config_view_sends_minimal_editable_patch_and_enforces_protected_audit_reason(tmp_path: Path) -> None:
    app = _seed_authed_app(tmp_path)
    put_payloads: list[dict] = []

    with respx.mock(assert_all_called=False) as router:
        router.get("https://10.0.0.8/api/auth/me").mock(return_value=httpx.Response(200, json={"ok": True}))
        router.get("https://10.0.0.8/healthz").mock(return_value=httpx.Response(200, json={"status": "ok", "service": "tlmc-autoresolver-dashboard-server", "timestamp_utc": "2026-12-25T10:00:00Z"}))
        router.get("https://10.0.0.8/api/v1/status").mock(return_value=httpx.Response(200, json={"effective_pause": "none", "config_pause": "none", "redis_pause": "none", "dry_run": True, "problems": {}, "tasks": {}, "running": []}))
        router.get("https://10.0.0.8/api/v1/quota").mock(return_value=httpx.Response(200, json={"mode": "single_account", "roles": {}}))
        router.get("https://10.0.0.8/api/v1/events").mock(return_value=httpx.Response(200, json={"items": [], "next_after_id": 0}))

        router.get("https://10.0.0.8/api/v1/config").mock(
            return_value=httpx.Response(
                200,
                json={"max_parallel": 4, "adaptive_concurrency": True, "pause": "none", "dry_run": True, "isolation": {"enabled": True}, "triage": {"enabled": True, "batch_size": 10, "fallbacks": []}, "prover": {"model": "glm-5", "fallbacks": []}, "reviewer": {"model": "gemini", "fallbacks": []}, "review": {"mode": "layered_with_prior", "max_rounds": 4}, "quota": {"weekly_min": 0.1, "five_hour_min": 0.1}, "submit": {"mode": "manual", "max_prs_per_hour": 2}, "pr_tracker": {"poll_minutes": 10}, "resumer": {"interval_seconds": 60}},
            )
        )
        router.get("https://10.0.0.8/api/v1/config/schema").mock(
            return_value=httpx.Response(200, json={"editable": ["max_parallel"], "protected": ["dry_run"], "settings_schema": {}})
        )
        router.get("https://10.0.0.8/api/v1/config/revisions").mock(
            return_value=httpx.Response(200, json={"items": [{"id": 7, "ts": "2026-12-25T09:00:00Z", "actor": "session-1", "diff": {"max_parallel": [2, 4]}}]})
        )

        def handle_put_config(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content.decode("utf-8"))
            put_payloads.append(body)
            return httpx.Response(200, json={"ok": True})

        router.put("https://10.0.0.8/api/v1/config").mock(side_effect=handle_put_config)

        async with app.run_test(size=(130, 42)) as pilot:
            await pilot.pause()
            await pilot.press("0")
            await pilot.pause()

            # Modify only max_parallel -> minimal patch {"max_parallel": 6}
            mp_input = app.screen.query_one("#cfg-input-max_parallel")
            mp_input.value = "6"
            await pilot.pause()
            await pilot.click("#cfg-save-editable-btn")
            await pilot.pause()
            assert put_payloads[0] == {"patch": {"max_parallel": 6}}

            # Unlock protected settings, toggle dry_run -> false with audit reason & confirm
            await pilot.click("#cfg-unlock-protected-btn")
            await pilot.pause()
            await pilot.click("#cfg-switch-dry_run")
            app.screen.query_one("#cfg-protected-reason-input").value = "Enable live PR submission for finals"
            await pilot.click("#cfg-protected-confirm-checkbox")
            await pilot.click("#cfg-save-protected-btn")
            await pilot.pause()
            assert put_payloads[1] == {
                "patch": {"dry_run": False},
                "confirm": True,
                "reason": "Enable live PR submission for finals",
            }
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest tests/test_tui_config.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'tlmc_terminal.ui.views.config_fields'`

- [ ] **Step 3: Implement `config_fields.py`, `FallbackChainModal`, `StringListModal`, `ConfigView`, and harden `.github/workflows/build.yml` + `README.md`**

Implement `src/tlmc_terminal/ui/views/config_fields.py`, `src/tlmc_terminal/ui/modals/fallback_chain.py`, `src/tlmc_terminal/ui/modals/string_list.py`, and `src/tlmc_terminal/ui/views/config.py` per Spec §5.13. Update `.github/workflows/build.yml` PyInstaller step:
```yaml
      - name: Build standalone executable with PyInstaller
        shell: python
        env:
          BINARY_NAME: ${{ matrix.binary_name }}
        run: |
          import subprocess
          import sys

          cmd = [
              sys.executable, "-m", "PyInstaller",
              "--onefile", "--clean", "--noconfirm",
              "--name", "${{ matrix.binary_name }}",
              "--paths", "src",
              "--collect-submodules", "rich._unicode_data",
              "--collect-submodules", "textual.widgets",
          ]
          if sys.platform == "darwin":
              cmd += ["--hidden-import", "keyring.backends.macOS"]
          elif sys.platform == "win32":
              cmd += ["--hidden-import", "keyring.backends.Windows", "--hidden-import", "win32ctypes.core"]
          else:
              cmd += [
                  "--hidden-import", "keyring.backends.SecretService",
                  "--hidden-import", "secretstorage",
                  "--hidden-import", "jeepney",
              ]
          cmd.append("entrypoint.py")
          subprocess.run(cmd, check=True)
```
Document CLI options, keyboard shortcuts, and OS credential vault behavior in `README.md`.

- [ ] **Step 4: Run full unit/TUI test suite & local PyInstaller smoke build, then commit**

Run:
```bash
.venv/bin/pytest -v
.venv/bin/pyinstaller --onefile --clean --noconfirm --name tlmc-terminal-local --paths src \
  --collect-submodules rich._unicode_data --collect-submodules textual.widgets \
  --hidden-import keyring.backends.macOS entrypoint.py
./dist/tlmc-terminal-local --version && ./dist/tlmc-terminal-local --info && ./dist/tlmc-terminal-local --help
```
Expected: All tests PASS and standalone binary exits `0` on `--version`, `--info`, and `--help`.

```bash
git add src/tlmc_terminal/ui/modals/fallback_chain.py src/tlmc_terminal/ui/modals/string_list.py src/tlmc_terminal/ui/views/config_fields.py src/tlmc_terminal/ui/views/config.py src/tlmc_terminal/ui/shell.py .github/workflows/build.yml README.md tests/test_tui_config.py
git commit -m "feat(ui,build): add 60+ field Config editor and harden cross-platform PyInstaller builds"
```
