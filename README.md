# The-Last-Math-Competition-AutoSolver-Terminal

[中文版](./README.zh-CN.md) | [Architecture Wiki](https://honglouwang.github.io/The-Last-Math-Competition-AutoSolver/terminal/) ([GitHub Markdown](https://github.com/HongLouWang/The-Last-Math-Competition-AutoSolver/blob/main/docs/wiki/terminal/index.md)) | [Full-Stack Wiki](https://honglouwang.github.io/The-Last-Math-Competition-AutoSolver/fullstack/)

Cross-platform Python **Rich + Textual** TUI client for **[TLMC AutoSolver](https://github.com/HongLouWang/The-Last-Math-Competition-AutoSolver)** (an unofficial pipeline for [The Last Math Competition](https://github.com/RSI-Labs/The-Last-Math-Competition)), delivering 100% functional parity with `The-Last-Math-Competition-AutoSolver-Dashboard-Server-Frontend` and packaged as standalone single-file executables for macOS, Windows, and Ubuntu via PyInstaller.

> **Disclaimer:** This project is not affiliated with, endorsed by, or maintained by RSI-Labs. Please respect the competition rules and the terms of service of any third-party AI provider or platform you connect.

## Key Features

- **Smart `IP:Port` (`80`/`443` & `HTTP`/`HTTPS`) Discovery**: Accepts bare IPv4/IPv6, domains, `IP:Port`, or explicit `http(s)://` URLs. Probes unauthenticated `GET /healthz` before transmitting any credentials, with **TOFU SHA-256 certificate fingerprint pinning** and custom CA bundle support for self-signed or bare-IP HTTPS servers.
- **Native OS Credential Storage**:
  - **macOS**: macOS Keychain (`keyring.backends.macOS.Keyring`)
  - **Windows**: Windows Credential Manager (`keyring.backends.Windows.WinVaultKeyring`)
  - **Ubuntu / Linux**: GNOME Keyring / SecretService (`keyring.backends.SecretService.Keyring`), degrading safely to an ephemeral in-memory session on headless SSH servers without ever writing plaintext secrets to disk.
- **Full Web Dashboard Parity (All 78 Endpoints — 69 Facade Routes + 9 Auth/Audit/PDF/Health Routes)**:
  - Monitor: `Overview` (KPIs, Unicode lifecycle funnel, active tasks, unified managed inference quota/USD spend pool), `Problems` & `ProblemDetail` (Rich Markdown + Unicode math transcription / raw LaTeX toggle, `UNPROVABLE.md`), `Tasks` & 4-tab `TaskDetail` (Pipeline, Artifacts with `report.pdf` download & OS viewer open, Agent Trace with 6-bucket cache tokens & `$cost_usd`, Events, and `Pin / Unpin` debug modal), `Pull Requests` + shared `PrDetailDrawer`, `Context` full-text search with Trace deep-linking, `Activity` live-tail events & Audit Logs.
  - Control: 4-tab `AI & Routing` workbench (`Providers & Models` with 6-rate USD pricing & `/models` discovery, `Accounts` + `AccountDetailDrawer` with Braille quota history chart & limits/budget editor, `Profiles`, and `Role Routing` with redacted topology import/export), dedicated `GitHub` credential pool (`GitHubModal` + PAT probe), `Rework` policy center, `System` daemons/watermarks/sync runs/session revocation, and slimmed `Config` center (static system/safety knobs, `StringListModal`, protected audit guard, revision diffs).
- **Terminal Ergonomics**: `EN / 中文` bilingual toggle, `Dark / Light / System` themes, responsive 3-tier terminal width layout (`>=120`, `90–119`, `<90` cols), `Ctrl+P` Command Palette, `1–0` & `g` hotkeys (`7` = `AI & Routing`, `g` = `GitHub`), dual-channel copy (native clipboard + OSC 52 for SSH), and system browser/PDF handoff.

## CLI Usage

```bash
tlmc-terminal                                # Launch TUI & auto-reconnect to last active server
tlmc-terminal --server 10.0.0.8              # Connect to IP (auto-probes HTTPS:443 / HTTP:80)
tlmc-terminal --server 10.0.0.8:8080         # Connect to custom port (probes HTTPS / HTTP)
tlmc-terminal --profile prod                 # Activate a saved server profile by ID or label
tlmc-terminal --ca-bundle /path/to/ca.pem    # Use custom PEM CA bundle for TLS verification
tlmc-terminal --lang zh --theme dark         # Override UI language and color theme
tlmc-terminal --logout                       # Purge stored token/key for active server
tlmc-terminal --logout --all                 # Purge stored credentials for all saved profiles
tlmc-terminal --version                      # Print version
tlmc-terminal --info                         # Print OS, Python, and active keyring backend
```

Supported environment variables: `TLMC_SERVER`, `TLMC_CA_BUNDLE`, `TLMC_ACCESS_KEY`, `TLMC_TOKEN`.

## Local Development & Testing

```bash
python3.12 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/pytest -v
```

## GitHub Actions Workflows

1. **`.github/workflows/ci.yml` (`CI`)** — Runs on `pull_request` and `push` to `main`: executes Gitleaks secret scanning, Python bytecode compilation, and headless `pytest -v` on Ubuntu.
2. **`.github/workflows/build.yml` (`Build Executables`)** — Runs on `push` to `main`, `v*` version tags, or `workflow_dispatch`: runs `pytest -v`, builds standalone single-file executables on `macos-latest`, `windows-latest`, and `ubuntu-latest`, smoke-tests `--version` / `--info` / `--help`, and uploads artifacts.
3. **`.github/workflows/package-bundle.yml` (`Package Release Bundle`)** — Aggregates all three platform binaries with `SHA256SUMS.txt` and `manifest.json` into `tlmc-terminal-bundle`.

## License

This project is licensed under the [GNU General Public License v3.0 (GPL-3.0)](./LICENSE).
