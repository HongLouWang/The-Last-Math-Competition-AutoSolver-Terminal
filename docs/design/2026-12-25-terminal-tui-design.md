# TLMC AutoSolver Terminal (`tlmc-terminal`) — TUI Architecture & Design Specification

[中文版](./2026-12-25-terminal-tui-design.zh-CN.md)

> **Evolution Note:** The endpoint discovery, TOFU TLS pinning, OS keyring vault, and Textual shell architecture
> defined here remain active. The `Accounts` and `Config` views were subsequently evolved into the 4-tab
> `AI & Routing` workbench (`[7]`), dedicated `GitHub` view (`[g]`), and slimmed `Config` view (`[0]`) in the
> parent repo's `docs/design/2026-12-26-unified-ai-routing-and-account-design.md`.

- **Status**: Approved design specification (2026-12-25)
- **Scope**: Cross-platform Python Rich + Textual TUI client (`tlmc-terminal`), smart `IP:Port` (`80`/`443` & `HTTP`/`HTTPS`) endpoint discovery, TOFU SHA-256 TLS certificate pinning, native OS credential storage (macOS Keychain, Windows Credential Manager, Ubuntu GNOME Keyring / SecretService), 100% functional parity with `tlmc-autosolver-dashboard-frontend`, and standalone PyInstaller packaging
- **Backend Impact**: **Zero** — consumes existing `/healthz`, `/api/auth/*`, and `/api/v1/*` HTTP endpoints exposed by `The-Last-Math-Competition-AutoSolver-Dashboard-Server` without any backend or Redis control-protocol modifications

---

## 1. Goals and Non-Goals

### 1.1 Goals

1. **100% Functional Parity with the Web Dashboard Frontend**: Deliver every monitoring view, detail inspector, slide-over drawer, configuration editor, and guarded operator control available in `The-Last-Math-Competition-AutoSolver-Dashboard-Server-Frontend` inside an interactive Rich + Textual terminal user interface (10 primary navigation views, 2 deep entity detail screens, 3 right-docked inspector drawers, and all guarded operational modals).
2. **Smart `IP:Port` & `HTTP`/`HTTPS` (`80`/`443`) Endpoint Discovery**: Allow operators to log in with bare IPv4/IPv6 addresses, domain names, `IP:Port` strings, or full `http(s)://...` URLs. Automatically probe candidate schemes (`https` and `http`) and default ports (`443` and `80`) against unauthenticated `GET /healthz` without ever transmitting the secret `Access Key` during protocol discovery.
3. **TOFU (Trust-On-First-Use) TLS Security for Bare-IP & Self-Signed Deployments**: Enforce strict CA verification by default while intercepting `SSLCertVerificationError` on self-signed or bare-IP HTTPS servers (`https://<ip>:443`) with an interactive certificate fingerprint confirmation dialog that pins the leaf certificate's SHA-256 digest per server profile (or accepts a custom CA bundle) rather than silently downgrading to plaintext HTTP.
4. **Native OS Credential Vault Integration with Safe Headless Fallback**: Persist session tokens (and, only when explicitly opted in, the `Access Key`) using deterministic native OS credential backends:
   - **macOS**: macOS Keychain (`keyring.backends.macOS.Keyring`)
   - **Windows**: Windows Credential Manager (`keyring.backends.Windows.WinVaultKeyring`)
   - **Ubuntu / Linux**: GNOME Keyring / Freedesktop Secret Service (`keyring.backends.SecretService.Keyring`), degrading safely to an ephemeral in-memory store (zero plaintext secrets on disk) with clear UI notice and environment-variable support on headless SSH sessions.
5. **Precision Scientific Console Ergonomics**: Match the Web Dashboard's high-contrast Dark Carbon and Light Academic Paper palettes, tabular monospace alignment, bilingual `en` / `zh-CN` switching (defaulting to OS locale on first launch), responsive 3-tier terminal column adaptation (`>= 120`, `90–119`, `< 90` columns), mouse + keyboard + Command Palette (`Ctrl+P`) navigation, dual-channel clipboard copy (system clipboard + OSC 52 for SSH), and seamless OS browser / PDF viewer handoff.
6. **Zero-Regression Standalone Executables**: Bundle cleanly into single-file executables (`tlmc-terminal-macos`, `tlmc-terminal-windows.exe`, `tlmc-terminal-ubuntu`) via PyInstaller on GitHub Actions while preserving existing `--version` and `--info` CLI contracts.

### 1.2 Non-Goals

- Modifying `The-Last-Math-Competition-AutoSolver-Dashboard-Server` routes, authentication middleware, or Redis Streams RPC handlers in `The-Last-Math-Competition-AutoSolver`.
- Direct connections from `tlmc-terminal` to PostgreSQL or Redis (all traffic flows exclusively over the Dashboard Server HTTP/HTTPS API).
- Plaintext persistence of `Access Key` or Bearer `Session Token` on the local filesystem under any operating system or fallback mode.
- Building an embedded pixel-raster PDF renderer inside the terminal (PDF reports are streamed to disk and/or opened via the host OS default PDF viewer).

---

## 2. Endpoint Discovery, TLS Pinning, and Credential Storage Architecture

### 2.1 Flexible Endpoint Input Grammar & Candidate Probing

Operators may enter a server target in any of the following forms (with optional base subpath such as `/tlmc` preserved across all generated candidates):

| User Input Shape | Example | Ordered Pre-Flight Probe Candidates (`GET <candidate>/healthz`) |
|---|---|---|
| Explicit scheme + explicit port | `http://10.0.0.8:8080` or `https://[2001:db8::1]:8443` | `1. <scheme>://<host>:<port>[<path>]` |
| Explicit `https://`, no port | `https://tlmc.example.com` | `1. https://tlmc.example.com` (port `443`) |
| Explicit `http://`, no port | `http://10.0.0.8` | `1. http://10.0.0.8` (port `80`) |
| No scheme, port `443` | `10.0.0.8:443` | `1. https://10.0.0.8` (`:443`) → `2. http://10.0.0.8:443` |
| No scheme, port `80` | `10.0.0.8:80` | `1. http://10.0.0.8` (`:80`) → `2. https://10.0.0.8:80` |
| No scheme, custom port | `10.0.0.8:8080` or `[::1]:8011` | `1. https://<host>:<port>` → `2. http://<host>:<port>` |
| Bare IPv4 / IPv6 / Hostname (no scheme, no port) | `10.0.0.8`, `[2001:db8::1]`, `tlmc.example.com` | `1. https://<host>` (`:443`) → `2. http://<host>` (`:80`) → `3. https://<host>:80` → `4. http://<host>:443` |

#### Pre-Flight `/healthz` Verification Rules

```mermaid
flowchart TD
    Input["User enters Host / IP:Port / URL"] --> Parse["Parse host, optional scheme, optional port, optional path"]
    Parse --> Candidates["Generate ordered candidate base URLs"]
    Candidates --> Next["Probe next candidate: GET <base>/healthz (3.0s timeout, NO credentials)"]
    Next --> Result{"Response Outcome"}
    Result -->|"HTTP 200/503 + JSON service == 'tlmc-autosolver-dashboard-server'"| Lock["Lock canonical base_url"]
    Result -->|"SSLCertVerificationError"| TlsModal["Pause probing & open TlsTrustModal (show Subject, Validity, SHA-256 Fingerprint)"]
    TlsModal -->|"User pins SHA-256 or sets CA bundle"| RetryPinned["Re-verify GET <base>/healthz with pinned SHA-256 / custom CA"]
    RetryPinned --> Lock
    TlsModal -->|"User chooses 'Try HTTP instead'"| Next
    TlsModal -->|"User cancels"| Abort["Return to AuthGate without sending Access Key"]
    Result -->|"Connect timeout / ConnectionRefused / Non-TLMC HTTP response"| More{"More candidates?"}
    More -->|"Yes"| Next
    More -->|"No"| Err["Display structured connection diagnostic listing probed endpoints"]
    Lock --> Login["POST <base_url>/api/auth/login { key }"]
```

1. **Zero Secret Leakage During Discovery**: Candidate probing issues only unauthenticated `GET <candidate>/healthz` requests (`Accept: application/json`, `3.0s` connect/read timeout). The `Access Key` is never transmitted until a candidate is verified as a genuine TLMC Dashboard Server (or TLS trust is explicitly confirmed).
2. **Service Signature Validation**: A candidate succeeds only if the response parses as a JSON object containing `"service": "tlmc-autosolver-dashboard-server"` (matching `dashboard/views.py` on both HTTP `200` healthy and HTTP `503` degraded responses). Unrelated web servers or captive portals on port `80` are rejected cleanly.
3. **Canonical URL Normalization**: Standard default ports (`:443` for `https`, `:80` for `http`) and trailing slashes are stripped when forming `canonical_base_url` (e.g., `https://10.0.0.8:443/` normalizes to `https://10.0.0.8`) so keyring entries and server profiles never duplicate.

### 2.2 TOFU SHA-256 Certificate Fingerprint Pinning & Custom CA Support

Each saved `ServerProfile` carries a TLS verification policy (`tls_mode`):

- `"strict"` (default): Standard `ssl.create_default_context()` verification using the OS / `certifi` trust store.
- `"custom_ca"`: Standard hostname/chain verification anchored to a user-specified PEM bundle path (`ca_bundle_path`, or `TLMC_CA_BUNDLE` environment variable), supporting private enterprise root CAs.
- `"pinned_sha256"`: Used when the operator explicitly approves an untrusted self-signed or bare-IP certificate in `TlsTrustModal`.
  - During the initial probe failure, `tlmc-terminal` fetches the peer's DER-encoded leaf certificate (`ssl.get_server_certificate` / `SSLSocket.getpeercert(binary_form=True)`), parses X.509 metadata (`subject`, `issuer`, `not_before`, `not_after`, `SANs`), and computes `sha256_hex = hashlib.sha256(der_bytes).hexdigest()`.
  - Once approved, `tls_pin_sha256` is saved in `profiles.json` for that profile.
  - On every subsequent HTTPS request for that profile, a custom `httpcore.AsyncNetworkBackend` wrapper inside `httpx.AsyncHTTPTransport` completes `start_tls(...)` using an isolated `ssl.SSLContext` (`check_hostname = False`, `verify_mode = ssl.CERT_NONE`), extracts `ssl_object.getpeercert(binary_form=True)` from the `extra_info["ssl_object"]` handle **before returning the stream to `httpcore` (i.e., before a single HTTP header or credential byte is transmitted)**, and verifies `hmac.compare_digest(actual_sha256, expected_sha256)` (closing the stream and raising `TlsPinMismatchError` on mismatch).
  - If the server certificate rotates or is intercepted (fingerprint mismatch), the request is aborted before payload transmission and `TlsTrustModal` opens with a prominent **Certificate Fingerprint Changed** warning comparing the previously pinned fingerprint against the newly observed fingerprint.

### 2.3 Cross-Platform Native Credential Vaults & Headless Fallback

#### Deterministic OS Keyring Mapping

Rather than relying on implicit runtime entry-point discovery (which can break inside frozen binaries or pick third-party plaintext keyring plugins), `tlmc-terminal` explicitly instantiates the native platform backend based on `sys.platform`:

| Platform | `sys.platform` | Explicit `keyring` Backend Class | Underlying Native OS Facility | Headless / Fallback Behavior |
|---|---|---|---|---|
| **macOS** | `darwin` | `keyring.backends.macOS.Keyring` | **macOS Keychain** (`Security.framework`) | If Keychain is locked/denied, falls back to `EphemeralMemoryBackend` with UI banner |
| **Windows** | `win32` | `keyring.backends.Windows.WinVaultKeyring` | **Windows Credential Manager** (Windows Vault `CredWriteW` / `CredReadW`) | If Vault session unavailable, falls back to `EphemeralMemoryBackend` with UI banner |
| **Ubuntu / Linux** | `linux` | `keyring.backends.SecretService.Keyring` | **GNOME Keyring / Freedesktop Secret Service** (`org.freedesktop.secrets` over pure-Python `jeepney` D-Bus + `cryptography`) | On headless SSH (no `$DBUS_SESSION_BUS_ADDRESS` or locked keyring), automatically degrades to `EphemeralMemoryBackend` + env var support |

#### Separation of Non-Secret Config vs. Vault Secrets

1. **Local Non-Secret Configuration (`platformdirs.user_config_dir("tlmc-terminal")`)**:
   - Written atomically via temp-file rename with mode `0600` (directory mode `0700`) on POSIX systems.
   - `settings.json`:
     ```json
     {
       "version": 1,
       "locale": "zh",
       "theme": "dark",
       "sidebar_collapsed": false,
       "auto_poll": true,
       "active_profile_id": "prof_9f3a2c1b",
       "pdf_download_dir": null
     }
     ```
   - `profiles.json`:
     ```json
     {
       "version": 1,
       "profiles": [
         {
           "id": "prof_9f3a2c1b",
           "label": "10.0.0.8",
           "raw_input": "10.0.0.8",
           "base_url": "https://10.0.0.8",
           "remember_key": false,
           "tls_mode": "pinned_sha256",
           "tls_pin_sha256": "a3f1...9c02",
           "ca_bundle_path": null,
           "last_connected_at": "2026-12-25T10:30:00Z"
         }
       ]
     }
     ```
   - **Invariant**: Neither `settings.json` nor `profiles.json` ever contains a `token` or `access_key`.

2. **OS Keyring Entries (`service_name = "tlmc-autosolver-terminal"`)**:
   - `username = "session::<canonical_base_url>"` → JSON string `{"token": "<raw_token>", "expires_at": "<iso8601>"}`. Always saved upon successful login so restarting `tlmc-terminal` resumes the 30-day rolling session seamlessly, while revoking the session from `System → Active Sessions` immediately invalidates the client.
   - `username = "access_key::<canonical_base_url>"` → Raw `Access Key` string. Written **only** when the user explicitly checks `Remember Access Key` (`记住 Access Key`). Unchecking the box, clicking `Log out` (with key-forget option), or running `tlmc-terminal --logout` immediately deletes both keyring entries.

3. **Startup Reconnect & Single-Flight `401` Auto-Relogin**:
   - On launch without `--logout`:
     1. Resolve target server from `--server` / `TLMC_SERVER` → `--profile` → `settings.active_profile_id`.
     2. If a stored `session` token (or `TLMC_TOKEN`) exists, call `GET /api/auth/me`. If `200 OK`, enter `AppShellScreen` (`OverviewView`) immediately.
     3. If `GET /api/auth/me` returns `401` (or no session token exists) **and** a stored `access_key` (or `TLMC_ACCESS_KEY`) is available, execute `POST /api/auth/login` once, persist the newly minted `session` token, and enter `AppShellScreen`.
     4. Otherwise, open `AuthGateScreen` pre-populated with the active profile's server address.
   - During active TUI operation, if any `/api/*` call returns `401`:
     - An `asyncio.Lock` guards a single-flight renewal check: if `remember_key` has a stored `access_key` in the OS keyring, `TlmcApiClient` attempts one silent `POST /api/auth/login` and transparently retries the failed request; if no `access_key` is stored (default web-parity security mode) or renewal returns `401`/`429`/`503`, the stored `session` token is cleared and the app transitions cleanly to `AuthGateScreen` with `"Session expired. Please enter the access key again."`.

---

## 3. Visual Design System, Localization (`i18n`), and Responsive Ergonomics

### 3.1 Three-State Theme System (`dark` | `light` | `system`)

`tlmc-terminal` mirrors the Web Dashboard's semantic palette using Textual TCSS design tokens and Rich `Style` mappings:

| Semantic Token | Dark Console (`dark`, default fallback) | Light Academic Paper (`light`) | TUI Usage |
|---|---|---|---|
| `$bg-canvas` | `#09090b` | `#fafafa` | Root screen & workspace background |
| `$bg-sidebar` | `#0c0c0f` | `#f4f4f5` | Left collapsible navigation rail & table headers |
| `$bg-surface` | `#121215` | `#ffffff` | Cards, panels, inputs, drawers, modal dialogs |
| `$bg-elevated` | `#18181b` | `#e4e4e7` | Focused/selected rows, active nav item, log wells |
| `$border-subtle` | `#27272a` | `#d4d4d8` | Thin box borders (`tall` / `round` / `solid`), dividers |
| `$border-strong` | `#3f3f46` | `#a1a1aa` | Active focus ring, drawer edge, modal border |
| `$fg-primary` | `#fafafa` | `#09090b` | Primary text, KPI values, active identifiers |
| `$fg-secondary` | `#a1a1aa` | `#52525b` | Secondary metadata, timestamps, prose |
| `$fg-muted` | `#71717a` | `#71717a` | Placeholders, disabled controls, subtle hints |
| `$accent-primary` | `#10b981` | `#059669` | Primary affirmative buttons (`Approve`, `Save`), alive pulse |
| `$accent-info` | `#0ea5e9` | `#0284c7` | Entity links, selected round/tab highlight, info badges |
| `$status-ok` | `#34d399` | `#065f46` | `merged`, `ok`, `none`, `SUBMITTED`, `available`, `active` |
| `$status-info` | `#38bdf8` | `#075985` | `PROVING`, `CHECKING`, `REVIEWING`, `QUEUED`, `in_progress`, `open` |
| `$status-ready` | `#6ee7b7` | `#047857` | `READY_TO_SUBMIT`, `ready_to_submit` (pinned actionable highlight) |
| `$status-warn` | `#fbbf24` | `#92400e` | `DRY RUN`, `drain`, `PAUSED_*`, `reworking`, `pending`, dirty config border |
| `$status-err` | `#f87171` | `#991b1b` | `stop`, `CRASHED`, `FAILED_*`, `ABORTED`, `exhausted`, `closed`, `BLOCKER` |
| `$status-muted` | `#a1a1aa` | `#52525b` | `UNPROVABLE`, `unprovable`, `solved_upstream`, `superseded` |

When `theme == "system"`, `tlmc-terminal` detects terminal background luminance (via Textual ANSI background query / OS dark-mode hint) and falls back cleanly to `"dark"` when undetectable.

### 3.2 Bilingual Localization (`en` / `zh-CN`)

- **First-Launch Locale Detection**: When `settings.json` has no persisted `locale`, `tlmc-terminal` inspects `TLMC_LANG`, `LC_ALL`, `LC_MESSAGES`, `LANG`, and OS locale metadata. Environments starting with `zh` default to `"zh"`; all others default to `"en"`. Toggling `[EN | 中文]` in the sidebar footer, `AuthGateScreen`, or Command Palette updates all mounted widgets reactively and persists to `settings.json`.
- **Technical Term Fidelity Rule**:
  - In `"en"` mode: Concise English labels matching the Web Dashboard (`Problems`, `Pull Requests`, `Max Parallel Workers`, `READY_TO_SUBMIT`).
  - In `"zh"` mode: Chrome, headers, filter prompts, empty states, confirmation dialogs, and toast notifications render in Simplified Chinese (`题目与分诊`, `拉取请求`, `最大并发工作进程`), while preserving canonical technical identifiers:
    - Status badges pair localized labels with raw enums in detail headers and wide contexts (e.g., `待审批 · READY_TO_SUBMIT`) and concise localized badges in compact table columns.
    - Configuration fields always display both the localized title and the exact monospace dotted key (`最大并发工作进程  max_parallel`).

### 3.3 Responsive Terminal Breakpoints

| Terminal Width Tier | Columns | Sidebar Behavior | Detail & Split Views | Data Tables |
|---|---|---|---|---|
| **Wide Console** | `>= 120 cols` | Expanded `24-col` grouped sidebar (manual toggle `[` collapses to `6-col` rail) | `ProblemDetail` 65% / 35% side-by-side split; `TaskDetail` left round rail + dual-pane `Checks` / `Review` split; `68-col` right drawers | All standard columns visible |
| **Compact Split** | `90 – 119 cols` | Auto-collapsed `6-col` icon/hotkey rail (expandable via `[`) | `ProblemDetail` stacked (Statement & Tabs above Diagnostics & Ops); `TaskDetail` horizontal round bar + dual-pane split; `56-col` right drawers | Priority columns visible + horizontal scroll |
| **Narrow / SSH Split** | `< 90 cols` | Hidden permanent rail; `Ctrl+B` / `[` opens overlay navigation drawer | Single-column vertical stack across all detail panes; drawers expand to `92%` width modal sheets | Compact key columns + row-expand detail summary |

### 3.4 Unified Keyboard, Mouse, and Command Palette Ergonomics

Full mouse click/scroll support works everywhere alongside keyboard-first navigation:

- **Global View Jump**: `1` Overview, `2` Problems, `3` Tasks, `4` Pull Requests, `5` Context, `6` Activity, `7` Accounts, `8` Rework, `9` System, `0` Config.
- **Command Palette (`Ctrl+P`)**: Fuzzy-searchable Textual command provider for jumping to any view, switching server profiles, toggling `EN / 中文`, switching `Dark / Light / System` theme, setting global `Pause` (`none` / `drain` / `stop`), toggling auto-refresh, or logging out.
- **Universal List & Detail Shortcuts**:
  - `j` / `k` or `↑` / `↓`, `PgUp` / `PgDn`, `Home` (`g`) / `End` (`G`): Table & scroll navigation.
  - `Enter`: Drill into selected Problem / Task / PR drawer / Account drawer / Trace step.
  - `Esc` / `Backspace` (when not editing an input): Close active modal/drawer, or pop view history stack while **restoring exact prior filter pills, search query, and pagination offset**.
  - `/`: Focus search or primary filter control on the active view.
  - `r` / `F5`: Immediate manual refresh of global telemetry and active view resources.
  - `[` or `Ctrl+B`: Collapse/expand left navigation sidebar.
  - `y`: Copy primary identifier or focused code/log block via dual-channel clipboard (native OS clipboard via `pyperclip` + ANSI OSC 52 escape sequence `\x1b]52;c;<b64>\a` for remote SSH terminals).
  - `o`: Open associated external GitHub URL (or downloaded `report.pdf`) in the system default browser/viewer; if headless or unavailable, automatically copies the URL/path and emits an informational toast.
  - `?`: Toggle contextual keyboard shortcut cheat-sheet modal.

---

## 4. Internal Software Architecture, SWR Resource Store, and Fault Resilience

### 4.1 Layered Unidirectional Architecture

```mermaid
flowchart TD
    CLI["cli.py (argparse: --version, --info, --server, --profile, --logout)"] --> App["TlmcTerminalApp (Textual App)"]
    App --> ConfigStore["LocalConfigStore (settings.json, profiles.json — 0600)"]
    App --> Vault["CredentialStore (macOS Keychain / Win Credential Manager / Ubuntu SecretService / MemoryFallback)"]
    App --> ApiClient["TlmcApiClient (httpx.AsyncClient + EndpointResolver + TofuTlsTransport)"]
    ApiClient --> Store["ResourceManager & TelemetryStore (SWR polling, deduplication, 503/504 stale snapshots)"]
    Store --> Gate["AuthGateScreen (+ TlsTrustModal)"]
    Store --> Shell["AppShellScreen"]
    Shell --> TopBar["GlobalTelemetryBar + Conditional DegradedChannelBanner"]
    Shell --> Sidebar["CollapsibleSidebar (Monitor 1-6 | Control 7-0 | Footer Controls)"]
    Shell --> Stack["WorkspaceNavigator (Filter-Preserving View History Stack)"]
    Shell --> Modals["Shared Drawers & Guarded Modals (PrDetailDrawer, AccountDetailDrawer, AgentRunTraceDrawer, ConfirmModal)"]
```

### 4.2 Stale-While-Revalidate (`ResourceController[T]`) & Silent Polling

Modeled directly on the Web Dashboard's `useResource.ts` and `TelemetryContext.tsx`:

1. **Polling Cadence**:
   - Global `TelemetryStore`: `GET /api/v1/status` every `10s`, `GET /healthz` every `30s`.
   - `OverviewView`: `GET /api/v1/quota` every `30s`, `GET /api/v1/events?limit=8` on mount/refresh.
   - `TasksView` & `TaskDetailView`: `GET /api/v1/tasks...` / `GET /api/v1/tasks/:id` every `15s`.
   - `ActivityView` (`Events` tab, when `Live Tail` is active): `GET /api/v1/events?after_id=<cursor>&limit=100` every `8s`.
   - Pausing `Auto-Poll` in `GlobalTelemetryBar` halts all periodic timers globally while keeping manual `Refresh` (`r`) active.
2. **Zero-Disruption DOM/Widget Updates**:
   - Background revalidation updates rows in-place by row key (`id` / `name`) rather than clearing and remounting widgets.
   - **Invariant**: Active `DataTable` cursor row, vertical/horizontal scroll offset, expanded build-log collapsible blocks, active tab, and user-selected `Round #n` in `TaskDetailView` are preserved across every `10s` / `15s` background poll.
3. **Transient `503` / `504` Control-Channel Fault Resilience**:
   - When `status`, `healthz`, or an active view poll fails with `502`/`503`/`504` or a transient network timeout **after** a valid snapshot has already been loaded (`data is not None`), `ResourceController` retains the last-known-good `data` snapshot and sets `is_stale_error = True`.
   - `AppShellScreen` displays the amber `DegradedChannelBanner` directly below `GlobalTelemetryBar`:
     `⚠ Control channel temporarily unreachable (504 gateway_timeout) — showing snapshot from 22s ago  [Retry]`.
4. **Guarded Write Operations & Toast Feedback**:
   - High-impact mutations require explicit `ConfirmModal` confirmation before dispatching HTTP requests:
     - `POST /api/v1/pause {"level": "stop"}` (switching to `none` or `drain` executes immediately with optimistic busy indicator; `stop` requires modal confirmation).
     - `POST /api/v1/problems/:id/reset` (destructive confirmation).
     - `POST /api/v1/problems/:id/rework/unlock` (modal allowing optional explicit new submission limit or default `+1`).
     - `POST /api/v1/submissions/:task_id/approve` (displays problem ID, short task UUID, round number, and current `DRY RUN` vs `LIVE SUBMIT` mode).
     - `POST /api/v1/tasks/:id/resume` and `POST /api/v1/tasks/:id/rebind-account`.
     - `POST /api/v1/accounts/:name/disable` (with optional reason input) and `DELETE /api/v1/accounts/:name` (including two-stage `409 pinned_tasks` force-removal confirmation + `purge_sandbox` checkbox).
     - `POST /api/auth/sessions/:id/revoke` and `POST /api/auth/sessions/revoke-others`.
     - `PUT /api/v1/config` for protected keys (requires explicit unlock, non-empty audit `reason`, and confirmation checkbox).
   - Every mutation surfaces a non-blocking Textual toast notification (`severity="information"` or `"error"`) plus inline error alerts on active forms.

---

## 5. Screen-by-Screen Functional & Widget Specification

### 5.1 `AuthGateScreen` & `TlsTrustModal`

```text
+----------------------------------------------------------------------------------+
|                                                      [EN | 中文]  [Theme: Dark]  |
|                +------------------------------------------------+                |
|                |  Σ  TLMC AutoSolver Terminal                 |                |
|                |  Precision Scientific Mission-Control TUI      |                |
|                |------------------------------------------------|                |
|                |  Saved Server   [10.0.0.8 (https)          v]  |                |
|                |  Server Address [10.0.0.8                   ]  |                |
|                |  Access Key     [••••••••••••••••••••] [Show]  |                |
|                |  [ ] Remember Access Key in OS Keychain        |                |
|                |                                                |                |
|                |  [               Unlock / Connect            ] |                |
|                |------------------------------------------------|                |
|                |  ● Backend & Redis OK (https://10.0.0.8)       |                |
|                |  🔒 Vault: macOS Keychain                      |                |
|                +------------------------------------------------+                |
+----------------------------------------------------------------------------------+
```

- **Controls**:
  - `Saved Server` selector (`Select`): Lists saved profiles from `profiles.json` plus `+ New Server Connection` and `Forget Selected Profile`. Selecting a profile pre-fills `Server Address` and `Remember Access Key`.
  - `Server Address` (`Input`): Accepts `IP`, `Domain`, `IP:Port`, `[IPv6]:Port`, or `http(s)://...`. Debounced background `/healthz` probe updates the footer reachability indicator (`● PG · Redis OK (<resolved_url>)` or degraded/unreachable status) without sending any credentials.
  - `Access Key` (`Input(password=True)`) + inline `Show / Hide` toggle button.
  - `Remember Access Key` (`Checkbox`): Unchecked by default (stores only the Bearer `Session Token`). When checked, persists the `Access Key` in the native OS vault for automatic `401` session renewal.
  - Vault backend indicator: Displays active credential backend (`macOS Keychain`, `Windows Credential Manager`, `GNOME Keyring / SecretService`, or amber `Memory-Only Session (Keyring Unavailable)`).
  - Structured error callout (`role="alert"` aesthetic) differentiating:
    - `401 invalid_key`: Invalid access key;
    - `429 rate_limited`: Displays `Retry-After` countdown timer (`60s`);
    - `503 not_configured`: Server access key hash is not configured;
    - Session expired banner after `401` eviction;
    - Detailed multi-candidate endpoint probe diagnostics when all `http`/`https` × `80`/`443` probes fail.

### 5.2 `OverviewView` (`1`) — Four-Tier Command Center

Consumes `TelemetryStore.status` (`10s`), `GET /api/v1/quota` (`30s`), and `GET /api/v1/events?limit=8`.

1. **Tier 1 — 4-Column KPI Strip & Interactive Unicode `LifecycleFunnelBar`**:
   - KPI Cards: `Problems Synced` (`sum(status.problems)`), `Active Tasks` (`len(status.running)`), `Ready to Approve` (`status.tasks.READY_TO_SUBMIT`, emerald highlighted border when `> 0`), and `Merged / Submitted` (`problems.merged / problems.submitted`).
   - `LifecycleFunnelBar`: Full-width proportional stacked horizontal bar rendered with Rich colored block characters (`█`) across lifecycle states (`available`, `in_progress`, `ready_to_submit`, `submitted`, `merged`, `resubmit_exhausted`, `unprovable`) plus interactive legend pills showing exact counts and percentages. Activating any segment navigates directly to `ProblemsView` pre-filtered by `local_status=<status>`.
2. **Tier 2 — Active & Unfinished Tasks Table (`status.running`)**:
   - Priority-sorted identically to Web: `READY_TO_SUBMIT` rows pinned at top, followed by dead/paused anomalies (`not alive` or `pause_reason is not None`), then active `PROVING` / `CHECKING` / `REVIEWING` / `QUEUED` workers.
   - Columns: `Task` (8-char UUID + `y` copy), `Problem` (11-digit ID), `State` (`StatusBadge`), `Round` (`#n`), `Alive` (`●` emerald / `○` warning), `Pause Reason`, and quick action (`Review & Approve →` for `READY_TO_SUBMIT`, jumping straight to `TaskDetailView`).
3. **Tier 3 — Adaptive `QuotaPanel`**:
   - **`mode == "single_account"`**: 3 role cards (`triage`, `prover`, `reviewer`) rendering `provider`, `ok` badge, `reason`/`error`, configured floors (`weekly_min`, `five_hour_min`), and Rich progress bars for every `readings[]` window (`window`, `% remaining`, formatted `reset_at` countdown).
   - **`mode == "managed"`**: Top **Available Healthy Slots Strip** (`triage`, `prover`, `reviewer`, `sync`, `submit` from `quota.slots`) + **Managed Account Matrix** (`name`, `provider`, `status` badge, `roles[]`, concurrency meter `active_leases / max_concurrent`, `day_tokens / daily_token_limit` & `week_tokens / weekly_token_limit` meters, and window `readings[]`). Pressing `Enter` on an account opens `AccountDetailDrawer`.
4. **Tier 4 — `RecentActivityCard`**:
   - Compact 8-item feed from `GET /api/v1/events?limit=8` with color-coded event category badges, problem/task jump triggers, and `View All Activity →` button navigating to `ActivityView`.

### 5.3 `ProblemsView` (`2`)

Consumes `GET /api/v1/problems` with stateful filter preservation across detail drill-downs.

- **Filter Bar**:
  - Quick `local_status` filter pills: `All`, `available`, `in_progress`, `ready_to_submit`, `submitted`, `merged`, `resubmit_exhausted`, `unprovable` synchronized with `Local status` `Select`.
  - `Upstream status` `Select`: `All`, `open`, `proven`, `disproven`.
  - `Min triage` numeric input (`0.00–1.00`).
  - `Search problems` (`/` shortcut) with **300ms async debounce**, clear button, and `Reset Filters` action.
- **Table Columns & Pagination**:
  - `ID` (11-digit monospace), `Local` (`StatusBadge`), `Upstream` (`StatusBadge` + `@first_solver` annotation when present), `Triage` (`0.85` + 8-cell Unicode meter `▰▰▰▰▰▰▱▱` + amber `⚠` when `triage_notes.likely_false == True`), `Difficulty` (`est_difficulty` chip), `Ext PRs` (amber `N ext PR` badge when `len(foreign_open_prs) > 0`), `Submissions` (`submissions / (rework_max_submissions or "def")`), `Synced` (relative age).
  - Standard `DataTablePager` (`limit=50`, `offset`, `Prev` / `Next`, `Showing X–Y of Total`).

### 5.4 `ProblemDetailView` (`/problems/:id`)

Consumes `GET /api/v1/problems/:id`, conditional `GET /api/v1/problems/:id/unprovable-report`, and mutations `PUT .../rework/limit`, `POST .../rework/unlock`, `POST .../reset`.

- **Left Main Column (`65%` width on `>= 120 cols`, top section on narrower terminals)**:
  1. **Conjecture Statement Reader**:
     - Toolbar: `TRUNCATED` warning pill when `statement_truncated == True`, `[Rendered | Raw Markdown]` segmented switch, and `Copy` button.
     - **`Rendered` Mode**: Safe Rich Markdown renderer enhanced with a deterministic **LaTeX-to-Unicode Mathematical Transcriber** for `$...$` and `$$...$$` spans (converting Greek letters `\alpha..\Omega`, operators `\forall \exists \in \notin \subseteq \cup \cap \leq \geq \neq \equiv \approx \to \mapsto \iff \sum \prod \int \infty \mathbb{N,Z,Q,R,C}`, superscripts/subscripts `x^2, a_n`, and rendering display `$$...$$` equations as centered indented math blocks, plus Rich `Syntax(..., "lean4")` highlighting for fenced Lean code blocks).
     - **`Raw Markdown` Mode**: Exact line-wrapped monospace source rendered with Rich `Syntax(..., "markdown")` for unambiguous LaTeX inspection.
  2. **Conditional Unprovable Report Card (`UNPROVABLE.md`)**:
     - Fetched automatically when `local_status == "unprovable"` or `unprovable_category` is non-null; displays file path, truncation badge, `Copy` button, and rendered math/Markdown content.
  3. **3-Tab Relational Inspector (`Tasks (N)` | `Submissions (N)` | `Rejections (N)`)**:
     - `Tasks`: `Task` (short UUID → jumps to `TaskDetailView`), `State`, `Round`, `Model`, `Outcome`, `Rework` (`of #id`), `Pause Reason`, `Created / Finished`.
     - `Submissions`: `Attempt` (`#attempt_no`), `PR` (`PR #n ↗` + `o` open browser), `State`, `Branch` (copyable), `Task` jump, timestamps, and `Details` action opening `PrDetailDrawer(s.id)`.
     - `Rejections`: `Status`, `Kind`, `Category`, `Summary`, structured bulleted `action_items[]`, and `Detected At`.
- **Right Operational Column (`35%` width)**:
  1. **Status & Attribution Card**: `local_status`, `upstream_status`, `@first_solver`, `unprovable_category`, `last_synced_at`.
  2. **`TriageDiagnosticsCard`**: Visual score bar, `est_difficulty`, `well_defined` badge, `likely_false` alert badge, `small_counterexample_hint`, clickable `Triage Run #agent_run_id` (opens `AgentRunTraceDrawer` for single-run step inspection!), and collapsible `Raw JSON` view.
  3. **Foreign Open PRs Alert Card**: Displayed whenever `len(foreign_open_prs) > 0`, listing external PR numbers, titles, `@author`, and `o` open-in-browser triggers.
  4. **Operator Controls & Rework Policy Card**: Displays `effective_rework_limit`, override numeric input + `Save Limit` (`PUT problems/:id/rework/limit`, blank resets to `null` global default), `Unlock Rework` button (opens modal with optional custom limit input), and destructive `Reset Problem` button (opens `ConfirmModal`).

### 5.5 `TasksView` (`3`)

Consumes `GET /api/v1/tasks` (`15s` silent poll).

- **Filter Bar**: Quick pills (`All`, `READY_TO_SUBMIT`, `PROVING`, `REVIEWING`, `PAUSED_QUOTA`, `CRASHED`) synchronized with full 13-state `Task state` `Select` (`QUEUED`, `PROVING`, `CHECKING`, `REVIEWING`, `READY_TO_SUBMIT`, `SUBMITTED`, `PAUSED_QUOTA`, `PAUSED_MANUAL`, `CRASHED`, `UNPROVABLE`, `FAILED_CHECKS`, `FAILED_REVIEW`, `ABORTED`).
- **Columns**: `Task` (8-char UUID + copy), `Problem` (11-digit ID), `State` (`StatusBadge`), `Round` (`#n`), `Prover` (`provider / model`), `Rework` (`of #id`), `Crashes` (crimson badge when `crash_count > 0`), `Alive` (`●` / `○`), `Created / Duration` (relative timestamp + elapsed duration).

### 5.6 `TaskDetailView` (`/tasks/:id`) — 4-Tab Workspace & Pipeline Inspector

Consumes `GET /api/v1/tasks/:id` (`15s` silent poll), optional `GET /api/v1/config` (for GitHub proof link resolution), and mutations `POST /api/v1/submissions/:id/approve`, `POST /api/v1/tasks/:id/resume`, `POST /api/v1/tasks/:id/rebind-account`.

- **Header Actions & Conditional Banners**:
  - Action buttons:
    - `Resume Task` (shown when `not data.alive` and `state in {"PAUSED_QUOTA", "PAUSED_MANUAL", "CRASHED"}`) → opens `ConfirmModal` → `POST tasks/:id/resume`.
    - `Rebind Account` (shown when `not data.alive` and `finished_at is None`) → opens `RebindAccountModal` offering three radio choices matching the Web dialog: (1) `Auto-select on next run` (`{"auto": True}`), (2) listed prover accounts from `GET /api/v1/accounts?role=prover` (`{"account": "<selected>"}`), or (3) manual account name input (`{"account": "<manual>"}`) → `POST tasks/:id/rebind-account`.
    - `Refresh` button.
  - **Emerald `READY_TO_SUBMIT` Approval Banner**: Prominent callout with `Approve Submission` CTA opening `ConfirmModal` (summarizing `problem_id`, short `task_id`, `round`, and `DRY RUN` vs `LIVE SUBMIT` mode) → `POST submissions/:id/approve`.
  - **Metadata Strip**: `Problem` link, `Round`, `Outcome`, `Prover`, `Alive` pulse, `Crashes`, conditional `pause_reason`, `resume_stage · resume_after`, linked `PR #n` pill (opens `PrDetailDrawer`) + external GitHub proof shortcuts (`Main.lean ↗`, `report.tex ↗`, `report.pdf ↗`, `Commit ↗` built via `build_github_proof_links` matching `src/utils/githubLinks.ts`), and collapsible `Rework Context`.
- **4-Tab Inspector**:
  1. **`Pipeline` (`RoundPipelineInspector`)**:
     - Round selector list (`Round #n`, `StatusBadge`, `reviewer_model`, round duration). User's selected round is **never reset by 15s background polls**.
     - `[Structured | Raw JSON]` toggle.
     - **`ChecksMatrix` (`check_result`)**: Overall `6 / 6 Passed` or `Failed` badge + 6 check rows (`forbidden_tokens`, `lake_build`, `axioms`, `latex`, `layout`, `scripts`) with `✔` / `✖` icons. Short details render inline; multi-line build logs render in collapsible dark monospace panels (auto-expanded when `ok == False`) with `Copy Log` buttons.
     - **`ReviewVerdictPane` (`review_verdict`)**: 4 gate badges (`Pass`, `Compiled`, `Semantic Match`, `Format OK`), `summary` prose panel, and severity-sorted `ReviewIssue` cards (`BLOCKER` crimson, `MAJOR` amber, `MINOR` cyan/muted) with monospace `location` and `fix_hint` (gracefully falling back to formatted key-value JSON for legacy shapes).
  2. **`Artifacts` (`ArtifactExplorerPane`)**:
     - `Source` `Select` (`available_sources`, defaulting to `"workspace"`), querying `GET tasks/:id/artifacts?source=...`.
     - Split file browser (`path`, `kind` chip, `format_byte_size`) + content viewer:
       - `lean` / `latex` / `json` / `text`: Line-numbered Rich `Syntax` code viewer (`GET tasks/:id/artifacts/text`) with truncation badge and `Copy File` button.
       - `markdown`: Dual-mode `[Rendered | Raw Markdown]` math/Markdown viewer + `Copy File`.
       - `pdf` (`report.pdf`): Dedicated **PDF Artifact Action Panel** streaming `GET /api/v1/tasks/:id/artifacts/pdf?source=...` with progress indicator, displaying byte size and SHA-256 digest, and providing two primary actions:
         - **`Save PDF As…`** (defaults to `<Downloads>/tlmc-<problem_id>-<task_short>-report.pdf`, editable destination path input);
         - **`Open in System PDF Viewer`** (saves to destination/temp file and invokes `open` on macOS, `os.startfile` on Windows, `xdg-open` on Ubuntu Desktop, reporting clear saved file path toast on headless SSH).
  3. **`Trace` (`AgentTracePane`)**:
     - Left run list (`GET ctx/runs?task_id=:id&limit=50`): `#run.id`, `R<round_n>`, `agent · role`, `account_name`, `exit <code>` or `Unarchived` badge, token usage (`in / out`), `step_count`.
     - Right paginated steps viewer (`GET ctx/runs/:run_id/steps?kind=...&limit=100&offset=...`): kind filter pills (`All`, `thinking`, `text`, `tool_call`, `tool_result`), `#step_idx`, timestamp, `Copy` button, monospace step content, and automatic scroll-to-and-highlight when deep-linked from `ContextView` (`run_id` & `step_idx`).
  4. **`Events`**:
     - Timestamped task event timeline rendering `event.type` badge, inline `key=value` payload chips, and collapsible `Raw JSON` blocks for complex objects.

### 5.7 `PullRequestsView` (`4`) & Shared `PrDetailDrawer`

- **`PullRequestsView`**:
  - Status pills & `Select`: `All`, `open`, `merged`, `closed`, `superseded` + `DataTablePager`.
  - Columns: `PR` (`#pr_number ↗` or `sub-<id>`), `Problem`, `Attempt` (`#attempt_no`), `PR State` (`StatusBadge`), `Branch` (copyable), `Comments` (`comments_count`), `Rejection` (`StatusBadge(rejection.status)` + `category`), `Timestamps`, and `Details` trigger.
- **Shared Right-Docked `PrDetailDrawer` (`GET /api/v1/prs/:id`)**:
  - Reusable from `PullRequestsView`, `ProblemDetailView` (`Submissions` tab), `TaskDetailView` (submission pill), and `ReworkView`.
  - **4 Sections**:
    1. **Header & Git Metadata**: `PR #n`, `StatusBadge(pr_state)`, `Attempt #k`, `Problem` & `Task` jump buttons, `Open PR on GitHub ↗` + proof file links (`Main.lean`, `report.tex`, `report.pdf`, `Commit`), and copyable `branch`, `commit_sha`, `submission_dir`.
    2. **AI Rejection Diagnosis (`rejection`)**: `StatusBadge`, `kind`, `category`, `summary`, `action_items[]` checklist, and inline `Unlock Rework` button when `rejection.status == "exhausted"`.
    3. **Same-Problem Attempt History (`history[]`)**: Interactive timeline `#1 .. #k` showing `PR #n`, `pr_state`, `created_at`; selecting another attempt switches the drawer in-place to that submission ID.
    4. **GitHub Reviews & Comments (`pr_comments[]`)**: Chronological stream showing `@author`, review state badge (`CHANGES_REQUESTED`, `APPROVED`, `COMMENTED`), timestamp, and Rich Markdown body.

### 5.8 `ContextView` (`5`) — Full-Text Agent Step Search

Consumes `GET /api/v1/ctx/search`.

- Search form: Keyword input `q` + 4 optional filters (`Problem ID`, `Task UUID`, `Agent` `[All | zcode | agy | codex]`, `Step Kind` `[All | thinking | text | tool_call | tool_result]`).
- Result cards: Displays `#run_id`, `step <step_idx>`, `agent`, `role`, `kind` badge, `R<round_n>`, clickable `problem_id` jump, and **`Open in Trace →`** button (navigates directly to `TaskDetailView(hit.task_id, tab="trace", run_id=hit.run_id, step_idx=hit.step_idx)`).
- **Safe Highlight Rendering**: Splits FTS `<<...>>` markers into styled amber-highlighted `rich.text.Text` spans without interpreting any markup tags inside untrusted agent output.

### 5.9 `ActivityView` (`6`) — Live Events & Audit Logs

- **Tab 1 — `Events` (`GET /api/v1/events?after_id=<cursor>&limit=100`)**:
  - `Live Tail` toggle (`8s` incremental polling appending into a deduplicated 500-event descending ring buffer) + manual `Refresh`.
  - 6 client-side category filter pills matching Web (`All`, `Transitions`, `Accounts`, `PRs & Sync`, `Control Audit`, `Errors`) using identical `classify_event_category(ev.type)` rules + instant entity/payload substring search input.
  - Rows show `#id`, UTC timestamp, color-coded `type` badge, `problem_id` / `task_id` jump links, and `key=value` payload chips.
- **Tab 2 — `Audit Logs` (`GET /api/v1/audit-logs`)**:
  - Filters: `HTTP Method` (`All`, `GET`, `POST`, `PUT`, `DELETE`), `HTTP Status` numeric input, and `200ms` debounced `q` search + `DataTablePager` (`limit=50`).
  - Columns: `Timestamp`, `Session ID`, `Method`, `Path`, color-coded `Status` (`2xx` emerald / `>=400` crimson), and formatted JSON `Detail`.

### 5.10 `AccountsView` (`7`), `AccountDetailDrawer`, and `AccountLimitsModal`

- **`AccountsView` (`GET /api/v1/accounts`)**:
  - Filter `Select`s: `Provider` (`zcode`, `agy`, `codex`, `github`), `Role` (`triage`, `prover`, `reviewer`, `sync`, `submit`), `Status` (`active`, `cooldown`, `exhausted`, `disabled`, `needs_reauth`), plus `Reset Filters`.
  - When `mode == "single_account"`, renders an informational `Single-Account Mode` card explaining how `tlmc account` pooling works.
  - When `mode == "managed"`, renders the full account table (`Name` + role chips, `Provider`, `Subject`, `Status`, `Priority`, `Leases`, compact `Usage / Limit`, `Token Expiry`, `Cooldown`, `Details`).
- **`AccountDetailDrawer` (`GET /api/v1/accounts/:name`)**:
  - Action toolbar: `Enable` (`POST .../enable`), `Disable` (modal with optional reason → `POST .../disable`), `Force Refresh` (`POST .../refresh`), `Edit Limits` (opens `AccountLimitsModal`), and `Remove` (`DELETE /api/v1/accounts/:name`).
  - **Two-Stage `409 pinned_tasks` Removal Flow**: Initial remove modal includes `Purge account sandbox directory` checkbox (`force=False`). If server responds `409 pinned_tasks`, automatically transitions to the secondary **Force Remove** confirmation modal displaying `data.pinned_tasks` count before sending `DELETE` with `{"force": True, "purge_sandbox": ...}`.
  - **`AccountLimitsModal` (`PUT /api/v1/accounts/:name/limits`)**: Multi-checkbox `roles` (`triage`, `prover`, `reviewer`, `sync`, `submit`), integer inputs `priority` and `max_concurrent`, optional float floors `weekly_min` / `five_hour_min` (`0.00–1.00`), and optional integer caps `daily_token_limit`, `weekly_token_limit`, `daily_request_limit` (blank submits `null`).
  - **Unicode `QuotaSnapshotsChart` (`data.snapshots`)**: Groups historical `QuotaSnapshotItem` points by `window` (`five_hour`, `weekly`, etc.) and renders a multi-series Rich Braille (`⠀..⣿`) time-series percentage chart (`0%–100%`) with series color legend, latest remaining `%`, and reset timestamps.
  - **Recent Account Events**: Scrollable feed of `data.recent_events` with problem/task jump links.

### 5.11 `ReworkView` (`8`)

Consumes `GET /api/v1/rework/settings`, `GET /api/v1/prs?limit=50`, `PUT /api/v1/config`, and `POST /api/v1/problems/:id/rework/unlock`.

- **Rejection Status KPI Strip**: High-contrast counter cards for `rework.rejections` buckets (`pending`, `reworking`, `exhausted`, `reason_unknown`, etc.).
- **Service Policy Card**: Dirty-tracked form controls for `rework.enabled` (`Switch`), `rework.mode` (`Select`: inherit `null` / `auto` / `manual`), `rework.detect` (`closed` | `changes_requested` | `both`), `rework.resubmit_strategy` (`new_pr` | `update_or_new` | `reopen`), `rework.max_submissions_per_problem`, and `rework.poll_minutes` + `Save Rework Settings` button (`PUT /api/v1/config`).
- **Tracked Rejections Table**: Filters PRs with non-null `rejection`, displaying `Problem` jump, `PR #n` + `Details` (`PrDetailDrawer`), `Status`, `Category`, `Summary`, and inline `Unlock` button when `rejection.status == "exhausted"`.

### 5.12 `SystemView` (`9`)

Consumes `GET /api/v1/system/health`, `GET /api/v1/sync-runs?limit=20&offset=...`, `GET /api/auth/sessions`, `POST /api/auth/sessions/:id/revoke`, and `POST /api/auth/sessions/revoke-others`.

- **Supervisor Warning Strip**: Amber banner when `supervisor_available == False`.
- **Daemons Grid (`health.daemons`)**: Cards for `account-manager`, `scheduler`, `resumer`, `pr-tracker`, `archiver`, `control`, etc., showing `ALIVE` / `STALE` badge, `PID`, `Age (s)`, `Lock Held`, `Supervisor State`, and last `heartbeat_ts`.
- **Redis Watermarks Card (`health.redis`)**: `Pause` badge + 4 metric cards with Unicode progress bars (`lake_slots_used / lake_slots_total`, `pr_rate_last_hour / pr_rate_limit`, `effective_concurrency / max_parallel`, and `archive_queue_len`).
- **Sync Runs Table**: Paginated (`limit=20`) history of upstream sync runs (`#id`, `started_at`, 10-char `upstream_sha`, `new_problems`, `newly_solved`, `statement_changed`, `foreign_pr_problems`, `error`).
- **Active Auth Sessions Card**: Lists all web & terminal sessions (`#id`, `ip`, `created_at`, `last_seen_at`, `expires_at`, `Current` / `Active` / `Revoked` badges), per-row destructive `Revoke` button on non-current active sessions, and header `Revoke All Others` button (both guarded by `ConfirmModal`).

### 5.13 `ConfigView` (`0`) — Full 60+ Field Domain Editor & Visual Audit Trail

Consumes `GET /api/v1/config`, `GET /api/v1/config/schema`, `GET /api/v1/config/revisions`, and `PUT /api/v1/config`.

- **Header Mode Switch**: `[Basic | Advanced]` toggle + top `Save Changes` button.
- **5 Editable Domain Cards** (matching every single field in `src/features/config/configFields.ts`):
  1. `Concurrency & Pause`: `max_parallel`, `adaptive_concurrency`, `pause`.
  2. `Triage`: `triage.enabled`, `triage.batch_size` (+ Advanced: `triage.cli`, `triage.model`, `triage.reasoning_level`, `triage.effort`, `triage.selection_policy`, `triage.fallbacks`).
  3. `Models & Review Policy`: `prover.model`, `reviewer.model`, `review.mode`, `review.max_rounds` (+ Advanced: `prover.{cli,reasoning_level,effort,timeout_hours,session_db_per_task,selection_policy,fallbacks}`, `reviewer.{cli,reasoning_level,effort,timeout_hours,isolated_project,selection_policy,fallbacks}`, `review.require_distinct_provider`).
  4. `Quota Thresholds`: `quota.weekly_min`, `quota.five_hour_min` (+ Advanced: `quota.cache_seconds`, per-role `quota.{triage,prover,reviewer}.{weekly_min,five_hour_min}` nullable floats).
  5. `Submission, Resumer & Rework`: `submit.mode`, `submit.max_prs_per_hour`, `pr_tracker.poll_minutes`, `resumer.interval_seconds` (+ Advanced: `submit.recheck_upstream`, `resumer.{max_crash_retries,unknown_reset_probe_minutes}`, `rework.{enabled,mode,detect,resubmit_strategy,max_submissions_per_problem,poll_minutes}`).
- **Structured Nested Editors**:
  - **`FallbackChainModal` (`type == "fallbacks"`)**: Displays summary badge (`N fallback entries [Edit…]`) inline; opening the modal allows adding, editing, reordering (`Move Up` / `Move Down`), and deleting `{cli, model, reasoning_level, effort}` entries with validation (`cli in {"zcode", "agy", "codex"}`, non-empty `model`).
  - **`StringListModal` (`type == "string_list"`)**: Structured list editor for `isolation.blocked_urls` and `isolation.extra_blocked_paths` (add item, remove item, reorder).
- **Dirty-Field Tracking & `UnsavedChangesBar`**:
  - Modified fields show an amber left border, `was <original>` indicator, and single-field `↺ Revert` button.
  - Sticky bottom `UnsavedChangesBar` appears whenever `len(editable_patch) > 0`, displaying modified field count, `Discard`, and `Save Changes` (sending `PUT /api/v1/config` with `{"patch": editable_patch}`).
- **Protected Safety Settings Card** (`dry_run`, `isolation.enabled`, plus 22 advanced protected keys across `isolation.*`, `github_id`, `fork_repo`, `upstream_repo`, `lean.*`, `quota.glm_*`, `accounts.*`, `control.*`):
  - Locked read-only by default behind an amber warning border.
  - Clicking `Edit Protected…` unlocks controls and reveals the mandatory `Reason for protected change` input, confirmation checkbox, and `Save Protected Changes` button (`PUT /api/v1/config` with `{"patch": protected_patch, "confirm": True, "reason": reason}`).
- **Collapsible Schema Rules (`config/schema`)**: Two-column prefix badge summary (`Editable Prefixes` vs `Protected Prefixes`) + raw JSON disclosure.
- **Visual Revision History Table (`config/revisions`)**: Columns `#id`, `Time`, `Actor`, and `Changes` rendering each key in `r.diff` as `[old_value]` (crimson strikethrough) `→` `[new_value]` (emerald bold).

---

## 6. CLI Interface, Package Layout, PyInstaller Packaging, and Testing

### 6.1 CLI Flags & Environment Variables

`tlmc-terminal` preserves 100% backward compatibility with existing CI smoke tests while adding operational flags:

```text
usage: tlmc-terminal [-h] [-V] [--info] [--server SERVER] [--profile PROFILE]
                     [--lang {en,zh}] [--theme {dark,light,system}]
                     [--ca-bundle PATH] [--logout] [--all]
```

| Flag / Env Var | Behavior |
|---|---|
| `(no arguments)` | Launches full-screen Textual TUI and auto-connects to the last active server profile if valid credentials exist |
| `-V`, `--version` | Prints `tlmc-terminal <version>` and exits `0` (existing CI contract) |
| `--info` | Prints single-line runtime & keyring backend summary (`tlmc-terminal <ver> \| os=... arch=... python=... keyring=...`) and exits `0` (existing CI contract compatible) |
| `--server`, `TLMC_SERVER` | Target `IP`, `IP:Port`, hostname, or `http(s)://...` URL to connect to on startup |
| `--profile` | Profile ID or label from `profiles.json` to activate on startup |
| `TLMC_ACCESS_KEY` / `TLMC_TOKEN` | Ephemeral credential injection for headless SSH / automation (never written to disk) |
| `--ca-bundle`, `TLMC_CA_BUNDLE` | Custom PEM CA bundle path for TLS verification |
| `--lang {en,zh}`, `TLMC_LANG` | Override UI language for the session |
| `--theme {dark,light,system}` | Override TUI color theme for the session |
| `--logout [--server S \| --all]` | Purges stored `session` token and `access_key` from the OS credential vault for the target/active server (or all saved profiles when `--all` is passed) and exits `0` |

### 6.2 Python Package Layout (`The-Last-Math-Competition-AutoSolver-Terminal`)

```text
The-Last-Math-Competition-AutoSolver-Terminal/
  entrypoint.py                            # Existing PyInstaller entry point
  pyproject.toml                           # Python >=3.12 package metadata & dependencies
  requirements.txt                         # Pinned runtime dependencies
  requirements-build.txt                   # PyInstaller & test/dev dependencies
  src/tlmc_terminal/
    __init__.py                            # Package version
    cli.py                                 # CLI parser, --version/--info/--logout, App launcher
    types.py                               # Typed dataclasses / TypedDicts matching backend JSON 1:1
    config/
      paths.py                             # platformdirs config/download paths & 0600 atomic writer
      settings.py                          # UserSettings & ServerProfile models + persistence
    auth/
      keyring_store.py                     # Explicit macOS/Windows/SecretService binding + MemoryFallback
    api/
      discovery.py                         # IP:Port / 80 / 443 candidate generator & /healthz verifier
      tls.py                               # Peer cert SHA-256 extractor & TOFU pinning httpx transport
      client.py                            # Async TlmcApiClient, 401 single-flight auto-relogin, PDF streaming
    state/
      resource.py                          # Generic async SWR ResourceController[T] & 503/504 stale retention
      telemetry.py                         # Shared status (10s) & healthz (30s) store + global Pause actions
    i18n/
      en.py                                # Canonical English message dictionary
      zh.py                                # Simplified Chinese message dictionary
      translator.py                        # OS locale detector, I18nManager, bilingual enum formatter
    utils/
      clipboard.py                         # Dual-channel clipboard (pyperclip + OSC 52 escape sequence)
      external.py                          # Cross-platform browser URL & PDF viewer launcher
      github_links.py                      # Proof artifact & commit GitHub URL builder
      math_markdown.py                     # Safe Rich Markdown + LaTeX-to-Unicode math transcriber
      unicode_charts.py                    # Proportional funnel bar & Braille time-series chart renderers
    ui/
      theme.py                             # Dark Carbon & Light Academic Paper Textual Themes & TCSS
      app.py                               # TlmcTerminalApp, global bindings, CommandPalette provider
      shell.py                             # AppShellScreen, GlobalTelemetryBar, Sidebar, ViewHistoryStack
      widgets/
        status_badge.py                    # Semantic StatusBadge widget
        pager.py                           # DataTablePager widget
        markdown_math.py                   # Dual-mode [Rendered | Raw] Markdown/Math viewer widget
        code_viewer.py                     # Line-numbered Rich Syntax viewer widget
      modals/
        confirm.py                         # Guarded ConfirmModal (with optional child inputs/checkboxes)
        tls_trust.py                       # TlsTrustModal (X.509 details + SHA-256 TOFU pin / CA bundle)
        account_limits.py                  # AccountLimitsModal
        rebind_account.py                  # RebindAccountModal
        fallback_chain.py                  # FallbackChainModal (add/edit/reorder/delete fallback specs)
        string_list.py                     # StringListModal
        help_sheet.py                      # Keyboard shortcut cheat-sheet modal
      drawers/
        pr_detail.py                       # Shared 4-section PrDetailDrawer
        account_detail.py                  # AccountDetailDrawer + QuotaSnapshotsChart
        agent_trace.py                     # Shared AgentTracePane & single-run AgentRunTraceDrawer
      views/
        auth_gate.py                       # AuthGateScreen
        overview.py                        # OverviewView
        problems.py                        # ProblemsView
        problem_detail.py                  # ProblemDetailView
        tasks.py                           # TasksView
        task_detail.py                     # TaskDetailView + RoundPipelineInspector + ArtifactExplorerPane
        prs.py                             # PullRequestsView
        context.py                         # ContextView
        activity.py                        # ActivityView (Events live-tail + Audit Logs)
        accounts.py                        # AccountsView
        rework.py                          # ReworkView
        system.py                          # SystemView
        config_fields.py                   # Complete 60+ editable & protected field registry
        config.py                          # ConfigView + UnsavedChangesBar + RevisionDiffTable
  tests/
    test_cli.py                            # --version, --info, --logout CLI contract tests
    test_discovery_and_tls.py              # IP:Port 80/443 matrix, /healthz signature, TOFU SHA-256 pin & mismatch
    test_keyring_store.py                  # macOS/Windows/SecretService selection, headless memory fallback, isolation
    test_api_client_and_swr.py             # Bearer auth, 401 single-flight relogin, 503/504 stale retention, PDF stream
    test_i18n_and_utils.py                 # Locale detection, LaTeX-to-Unicode math, OSC 52, Braille charts, GitHub links
    test_tui_auth_and_shell.py             # Textual Pilot headless tests for AuthGate, sidebar, telemetry, pause guard
    test_tui_monitor_views.py              # Textual Pilot tests for Overview, Problems/Detail, Tasks/Detail, PRs, Context, Activity
    test_tui_control_views.py              # Textual Pilot tests for Accounts/409 remove, Rework, System/sessions, Config/Fallbacks
```

### 6.3 Curated Dependencies & PyInstaller Cross-Platform Compatibility

- **Runtime Dependencies**:
  - `textual>=1.0.0` and `rich>=13.9.0` (TUI engine, syntax highlighting, tables, markdown)
  - `httpx>=0.28.0` and `certifi>=2024.8.30` (async HTTP/HTTPS client & CA bundle)
  - `keyring>=25.5.0` (with `pywin32-ctypes` on `sys_platform == 'win32'`, and `SecretStorage>=3.3.3`, `jeepney>=0.8.0`, `cryptography>=43.0.0` on `sys_platform == 'linux'`)
  - `platformdirs>=4.3.0` (OS-native user config & Downloads directories)
  - `pyperclip>=1.9.0` (OS clipboard bridge complementing built-in OSC 52 output)
- **PyInstaller `--onefile` Freeze Rules (`.github/workflows/build.yml`)**:
  - Keep all TCSS stylesheets embedded as Python string constants inside `src/tlmc_terminal/ui/theme.py` so zero external `.tcss` file path resolution issues can occur inside `sys._MEIPASS`.
  - Pass `--collect-submodules rich._unicode_data` and `--collect-submodules textual.widgets` so dynamically loaded Rich Unicode width tables and Textual widgets are always bundled.
  - Pass explicit `--hidden-import keyring.backends.macOS` (on macOS), `--hidden-import keyring.backends.Windows` (on Windows), and `--hidden-import keyring.backends.SecretService` (on Ubuntu) so frozen binaries resolve native vaults deterministically without `importlib.metadata` failures.
  - Extend the CI smoke-test step to run `--version`, `--info`, and a headless non-interactive `--help` check on all three OS runners.

---

## 7. Complete API-to-TUI Parity Matrix (All 45 Endpoints)

| HTTP Method & Endpoint | Polling / Trigger | Target TUI Screen / Widget |
|---|---|---|
| `GET /healthz` | Pre-flight discovery + `30s` silent poll | `EndpointResolver`, `AuthGateScreen` footer, `GlobalTelemetryBar` |
| `POST /api/auth/login` | Unlock submit / single-flight `401` auto-relogin | `AuthGateScreen`, `TlmcApiClient` |
| `GET /api/auth/me` | Startup session check | `TlmcTerminalApp` boot flow |
| `POST /api/auth/logout` | Sidebar `Log out` / `--logout` CLI | `AppShellScreen`, `cli.py` |
| `GET /api/auth/sessions` | View mount / refresh | `SystemView` (Active Auth Sessions table) |
| `POST /api/auth/sessions/:id/revoke` | Guarded row action | `SystemView` → `ConfirmModal` |
| `POST /api/auth/sessions/revoke-others` | Guarded header action | `SystemView` → `ConfirmModal` |
| `GET /api/v1/audit-logs` | Tab active / filter / page (`200ms` debounce) | `ActivityView` (`Audit Logs` tab) |
| `GET /api/v1/status` | `10s` shared silent poll | `GlobalTelemetryBar`, `OverviewView` (`KPIs`, `LifecycleFunnelBar`, `ActiveTasksTable`) |
| `POST /api/v1/pause` | Topbar `none`/`drain` click; `stop` guarded | `GlobalTelemetryBar` (+ `ConfirmModal` for `stop`) |
| `GET /api/v1/quota` | `30s` silent poll on `Overview` | `OverviewView` (`QuotaPanel`: single & managed modes) |
| `GET /api/v1/events` | `Overview` mount (`limit=8`); `Activity` `8s` tail (`after_id`) | `OverviewView` (`RecentActivityCard`), `ActivityView` (`Events` tab) |
| `GET /api/v1/problems` | Filter / `300ms` debounced search / page | `ProblemsView` |
| `GET /api/v1/problems/:id` | Drill-down mount / refresh | `ProblemDetailView`, `TriageDiagnosticsCard` |
| `GET /api/v1/problems/:id/unprovable-report` | Conditional mount when unprovable | `ProblemDetailView` (`UNPROVABLE.md` card) |
| `POST /api/v1/problems/:id/reset` | Destructive guarded action | `ProblemDetailView` → `ConfirmModal` |
| `POST /api/v1/problems/:id/rework/unlock` | Guarded unlock modal (optional limit) | `ProblemDetailView`, `PrDetailDrawer`, `ReworkView` |
| `PUT /api/v1/problems/:id/rework/limit` | Save per-problem rework limit | `ProblemDetailView` |
| `GET /api/v1/tasks` | `15s` silent poll + state filter / page | `TasksView` |
| `GET /api/v1/tasks/:id` | `15s` silent poll on detail screen | `TaskDetailView`, `RoundPipelineInspector`, `ChecksMatrix`, `ReviewVerdictPane` |
| `POST /api/v1/submissions/:task_id/approve` | Guarded approval modal on `READY_TO_SUBMIT` | `TaskDetailView` → `ConfirmModal` |
| `POST /api/v1/tasks/:id/resume` | Guarded resume on dead paused/crashed task | `TaskDetailView` → `ConfirmModal` |
| `POST /api/v1/tasks/:id/rebind-account` | Account selection modal on inactive unfinished task | `TaskDetailView` → `RebindAccountModal` |
| `GET /api/v1/tasks/:id/artifacts` | `Artifacts` tab / source switch | `ArtifactExplorerPane` |
| `GET /api/v1/tasks/:id/artifacts/text` | Non-PDF artifact selection | `ArtifactExplorerPane` (`CodeViewer` / `MarkdownMathView`) |
| `GET /api/v1/tasks/:id/artifacts/pdf` | `Save PDF As…` / `Open in System PDF Viewer` | `ArtifactExplorerPane` (PDF Artifact Action Panel) |
| `GET /api/v1/prs` | Filter / page (`PullRequestsView`, `ReworkView`) | `PullRequestsView`, `ReworkView` |
| `GET /api/v1/prs/:id` | Drawer open | `PrDetailDrawer` (shared across 4 views) |
| `GET /api/v1/ctx/runs` | `TaskDetailView` `Trace` tab | `AgentTracePane` |
| `GET /api/v1/ctx/runs/:id/steps` | Run selection / kind filter / page / single-run inspect | `AgentTracePane`, `AgentRunTraceDrawer` |
| `GET /api/v1/ctx/search` | Search form submit | `ContextView` |
| `GET /api/v1/accounts` | Filter change / `RebindAccountModal` open | `AccountsView`, `RebindAccountModal` |
| `GET /api/v1/accounts/:name` | Drawer open | `AccountDetailDrawer`, `QuotaSnapshotsChart` |
| `POST /api/v1/accounts/:name/enable` | Action button | `AccountDetailDrawer` |
| `POST /api/v1/accounts/:name/disable` | Guarded modal with optional reason | `AccountDetailDrawer` → `ConfirmModal` |
| `POST /api/v1/accounts/:name/refresh` | Action button | `AccountDetailDrawer` |
| `PUT /api/v1/accounts/:name/limits` | Limits editor submit | `AccountLimitsModal` |
| `DELETE /api/v1/accounts/:name` | 2-step `409 pinned_tasks` guarded modal | `AccountDetailDrawer` → `ConfirmModal` |
| `GET /api/v1/rework/settings` | View mount / refresh | `ReworkView` |
| `GET /api/v1/system/health` | View mount / refresh | `SystemView` (Daemons Grid & Redis Watermarks) |
| `GET /api/v1/sync-runs` | View mount / page | `SystemView` (Sync Runs table) |
| `GET /api/v1/config` | `ConfigView` mount / `TaskDetail` proof link resolution | `ConfigView`, `TaskDetailView`, `PrDetailDrawer` |
| `GET /api/v1/config/schema` | `ConfigView` mount | `ConfigView` (Collapsible Schema Rules) |
| `GET /api/v1/config/revisions` | `ConfigView` mount / after save | `ConfigView` (`RevisionDiffTable`) |
| `PUT /api/v1/config` | Editable save / Protected guarded save / Rework save | `ConfigView`, `ReworkView` |
