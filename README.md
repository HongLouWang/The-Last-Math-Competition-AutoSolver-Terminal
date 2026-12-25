# The-Last-Math-Competition-AutoResolver-Terminal

Cross-platform terminal client for The Last Math Competition AutoResolver, packaged as standalone executables for macOS, Windows, and Ubuntu using Python + PyInstaller on GitHub-hosted runners.

## GitHub Actions Workflows

1. **`.github/workflows/build.yml` (`Build Executables`)**
   - Triggered automatically on every `push` (and manually via `workflow_dispatch`).
   - Builds standalone single-file executables on GitHub-hosted runners:
     - `macos-latest` -> `tlmc-terminal-macos`
     - `windows-latest` -> `tlmc-terminal-windows.exe`
     - `ubuntu-latest` -> `tlmc-terminal-ubuntu`
   - Runs a `--version` / `--info` smoke test on each platform and uploads platform artifacts.

2. **`.github/workflows/package-bundle.yml` (`Package Release Bundle`)**
   - Triggered automatically via `workflow_run` when `Build Executables` completes **successfully**.
   - Downloads all three platform artifacts, verifies integrity, generates `SHA256SUMS.txt` and `manifest.json`, and uploads a single unified artifact `tlmc-terminal-bundle`.

## Downloading Compiled Executables Locally

After pushing commits, run:

```bash
./scripts/download-artifacts.sh
```

The script waits for both workflows to succeed, downloads `tlmc-terminal-bundle` into local `dist/` (which is git-ignored), restores execute permissions on macOS/Ubuntu binaries, and verifies all SHA256 checksums.
