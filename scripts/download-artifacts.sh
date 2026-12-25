#!/usr/bin/env bash
set -euo pipefail

# Download compiled macOS / Windows / Ubuntu executables from GitHub Actions
# into the local git-ignored dist/ directory after verifying build success.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
OUT_DIR="$REPO_ROOT/dist"
BRANCH=""
BUILD_RUN_ID=""
BUNDLE_RUN_ID=""
WAIT_MODE="1"
POLL_TIMEOUT=60

usage() {
  cat <<'EOF'
Usage: ./scripts/download-artifacts.sh [options]

Wait for the GitHub Actions build & package workflows to succeed, then download
macOS, Windows, and Ubuntu executables into local dist/ (git-ignored).

Options:
  --branch <name>        Git branch to query (default: current branch)
  --build-run-id <id>    Wait for / download from a specific Build Executables run ID
  --bundle-run-id <id>   Download directly from a specific Package Release Bundle run ID
  --out <dir>            Destination directory (default: ./dist)
  --no-wait              Do not wait for in-progress runs; use latest completed run
  -h, --help             Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --branch)
      BRANCH="${2:?Missing value for --branch}"
      shift 2
      ;;
    --build-run-id)
      BUILD_RUN_ID="${2:?Missing value for --build-run-id}"
      shift 2
      ;;
    --bundle-run-id)
      BUNDLE_RUN_ID="${2:?Missing value for --bundle-run-id}"
      shift 2
      ;;
    --out)
      OUT_DIR="${2:?Missing value for --out}"
      shift 2
      ;;
    --no-wait)
      WAIT_MODE="0"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if ! command -v gh >/dev/null 2>&1; then
  echo "Error: GitHub CLI (gh) is required. Install it from https://cli.github.com/" >&2
  exit 1
fi

if ! gh auth status >/dev/null 2>&1; then
  echo "Error: gh is not authenticated. Run 'gh auth login' first." >&2
  exit 1
fi

cd "$REPO_ROOT"

if [[ -z "$BRANCH" ]]; then
  BRANCH="$(git rev-parse --abbrev-ref HEAD)"
fi
HEAD_SHA="$(git rev-parse HEAD)"

# Determine repository slug from origin remote
REMOTE_URL="$(git remote get-url origin)"
REPO_SLUG="$(python3 -c '
import re, sys
url = sys.argv[1].strip()
m = re.search(r"github\.com[:/]([^/]+/[^/.]+?)(?:\.git)?$", url)
if not m:
    sys.exit(1)
print(m.group(1))
' "$REMOTE_URL")"

echo "Repository : $REPO_SLUG"
echo "Branch     : $BRANCH"
echo "Local HEAD : $HEAD_SHA"

wait_for_run_completion() {
  local run_id="$1"
  local label="$2"
  local status conclusion

  status="$(gh run view "$run_id" --repo "$REPO_SLUG" --json status --jq '.status')"
  if [[ "$status" != "completed" ]]; then
    if [[ "$WAIT_MODE" == "1" ]]; then
      echo "Waiting for $label run #$run_id to complete..."
      gh run watch "$run_id" --repo "$REPO_SLUG" --exit-status
    else
      echo "Error: $label run #$run_id is still '$status' (--no-wait set)." >&2
      exit 1
    fi
  fi

  conclusion="$(gh run view "$run_id" --repo "$REPO_SLUG" --json conclusion --jq '.conclusion')"
  if [[ "$conclusion" != "success" ]]; then
    echo "Error: $label run #$run_id finished with conclusion='$conclusion'." >&2
    echo "Inspect logs: gh run view $run_id --repo $REPO_SLUG --log-failed" >&2
    exit 1
  fi
}

find_latest_run_for_sha() {
  local workflow_file="$1"
  local target_sha="$2"
  gh run list \
    --repo "$REPO_SLUG" \
    --workflow "$workflow_file" \
    --branch "$BRANCH" \
    --limit 10 \
    --json databaseId,headSha,status,conclusion \
    --jq "[.[] | select(.headSha == \"$target_sha\")][0].databaseId // empty"
}

if [[ -z "$BUNDLE_RUN_ID" ]]; then
  # Step 1: Locate and verify Build Executables run
  if [[ -z "$BUILD_RUN_ID" ]]; then
    deadline=$((SECONDS + POLL_TIMEOUT))
    while true; do
      BUILD_RUN_ID="$(find_latest_run_for_sha "build.yml" "$HEAD_SHA")"
      if [[ -n "$BUILD_RUN_ID" ]]; then
        break
      fi
      if [[ "$WAIT_MODE" != "1" ]] || (( SECONDS >= deadline )); then
        # Fallback to latest run on the branch if local HEAD has not been pushed
        BUILD_RUN_ID="$(gh run list --repo "$REPO_SLUG" --workflow "build.yml" --branch "$BRANCH" --limit 1 --json databaseId --jq '.[0].databaseId // empty')"
        break
      fi
      echo "Waiting for Build Executables run to appear for $HEAD_SHA..."
      sleep 3
    done
  fi

  if [[ -z "$BUILD_RUN_ID" ]]; then
    echo "Error: No 'Build Executables' workflow run found on branch '$BRANCH'." >&2
    exit 1
  fi

  wait_for_run_completion "$BUILD_RUN_ID" "Build Executables"
  BUILD_HEAD_SHA="$(gh run view "$BUILD_RUN_ID" --repo "$REPO_SLUG" --json headSha --jq '.headSha')"
  echo "Build Executables run #$BUILD_RUN_ID succeeded (commit $BUILD_HEAD_SHA)."

  # Step 2: Locate and verify triggered Package Release Bundle run
  deadline=$((SECONDS + POLL_TIMEOUT))
  while true; do
    BUNDLE_RUN_ID="$(find_latest_run_for_sha "package-bundle.yml" "$BUILD_HEAD_SHA")"
    if [[ -n "$BUNDLE_RUN_ID" ]]; then
      break
    fi
    if [[ "$WAIT_MODE" != "1" ]] || (( SECONDS >= deadline )); then
      break
    fi
    echo "Waiting for Package Release Bundle run to appear for $BUILD_HEAD_SHA..."
    sleep 3
  done

  if [[ -z "$BUNDLE_RUN_ID" ]]; then
    echo "Error: No 'Package Release Bundle' run found for commit $BUILD_HEAD_SHA." >&2
    exit 1
  fi
fi

wait_for_run_completion "$BUNDLE_RUN_ID" "Package Release Bundle"
echo "Package Release Bundle run #$BUNDLE_RUN_ID succeeded."

# Step 3: Download unified bundle into local git-ignored dist/
rm -rf "$OUT_DIR"
mkdir -p "$OUT_DIR"

echo "Downloading tlmc-terminal-bundle into $OUT_DIR ..."
gh run download "$BUNDLE_RUN_ID" \
  --repo "$REPO_SLUG" \
  -n tlmc-terminal-bundle \
  -D "$OUT_DIR"

# Restore executable bit on Unix binaries
chmod +x "$OUT_DIR/macos/tlmc-terminal-macos" "$OUT_DIR/ubuntu/tlmc-terminal-ubuntu"

# Verify SHA256 checksums
python3 - "$OUT_DIR" <<'PY'
import hashlib
import pathlib
import sys

out_dir = pathlib.Path(sys.argv[1])
sums_file = out_dir / "SHA256SUMS.txt"
assert sums_file.is_file(), f"Missing checksum file: {sums_file}"

for line in sums_file.read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if not line:
        continue
    expected_hash, rel_path = line.split(None, 1)
    target = out_dir / rel_path
    assert target.is_file(), f"Missing downloaded file: {target}"
    actual_hash = hashlib.sha256(target.read_bytes()).hexdigest()
    assert actual_hash == expected_hash, (
        f"Checksum mismatch for {rel_path}: expected {expected_hash}, got {actual_hash}"
    )
    print(f"OK  {rel_path} ({target.stat().st_size} bytes)")
PY

echo "All cross-platform executables downloaded and verified in: $OUT_DIR"
