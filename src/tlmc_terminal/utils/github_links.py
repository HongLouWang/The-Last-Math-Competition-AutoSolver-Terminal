"""Build GitHub proof artifact links matching Frontend src/utils/githubLinks.ts."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import quote

_REPO_SLUG_RE = re.compile(r"^[^/\s]+/[^/\s]+$")
_PR_URL_RE = re.compile(r"^https?://github\.com/([^/\s]+/[^/\s]+)/pull/\d+", re.IGNORECASE)


@dataclass(frozen=True)
class GithubProofLinks:
    main_lean_url: str
    report_tex_url: str
    report_pdf_url: str
    commit_url: str | None
    repo_slug: str = ""
    ref: str = ""


def _normalize_repo(repo: str | None) -> str | None:
    if not repo:
        return None
    cleaned = repo.strip()
    cleaned = re.sub(r"^https?://github\.com/", "", cleaned, flags=re.IGNORECASE)
    cleaned = cleaned.strip("/")
    cleaned = re.sub(r"\.git$", "", cleaned, flags=re.IGNORECASE)
    cleaned = cleaned.strip("/")
    if not cleaned or "your-github-id" in cleaned.lower():
        return None
    return cleaned if _REPO_SLUG_RE.match(cleaned) else None


def _extract_repo_from_pr_url(pr_url: str | None) -> str | None:
    if not pr_url:
        return None
    m = _PR_URL_RE.match(pr_url.strip())
    return _normalize_repo(m.group(1)) if m else None


def _last_segment_marker_index(raw: str, markers: tuple[str, ...]) -> int:
    best = -1
    for marker in markers:
        pos = raw.rfind(marker)
        while pos != -1:
            if pos == 0 or raw[pos - 1] == "/":
                if pos > best:
                    best = pos
                break
            pos = raw.rfind(marker, 0, pos) if pos > 0 else -1
    return best


def _normalize_sub_dir(submission_dir: str | None, problem_id: str | None) -> str | None:
    raw = (submission_dir or "").strip().strip("/")
    if raw:
        idx = _last_segment_marker_index(raw, ("solutions/", "submissions/"))
        if idx != -1:
            return raw[idx:]
        if not raw.startswith("var/"):
            return raw
    pid = (problem_id or "").strip().strip("/")
    if pid:
        return f"submissions/{pid}"
    return None


def build_github_proof_links(
    *,
    fork_repo: str | None,
    upstream_repo: str | None,
    pr_url: str | None,
    branch: str | None,
    commit_sha: str | None,
    submission_dir: str | None,
    problem_id: str | None,
) -> GithubProofLinks | None:
    repo = _normalize_repo(fork_repo) or _normalize_repo(upstream_repo) or _extract_repo_from_pr_url(pr_url)
    sha = (commit_sha or "").strip()
    ref = (sha or branch or "").strip()
    sub_dir = _normalize_sub_dir(submission_dir, problem_id)
    if not repo or not ref or not sub_dir:
        return None

    enc_ref = quote(ref, safe="")
    enc_sub_dir = "/".join(quote(part, safe="") for part in sub_dir.split("/"))
    base = f"https://github.com/{repo}/blob/{enc_ref}/{enc_sub_dir}"
    commit_url = f"https://github.com/{repo}/commit/{quote(sha, safe='')}" if sha else None
    return GithubProofLinks(
        main_lean_url=f"{base}/lean/Main.lean",
        report_tex_url=f"{base}/report.tex",
        report_pdf_url=f"{base}/report.pdf",
        commit_url=commit_url,
        repo_slug=repo,
        ref=ref,
    )
