"""Build GitHub proof artifact links matching Frontend src/utils/githubLinks.ts."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import quote


@dataclass(frozen=True)
class GithubProofLinks:
    main_lean_url: str
    report_tex_url: str
    report_pdf_url: str
    commit_url: str | None


def _normalize_repo(repo: str | None) -> str | None:
    if not repo:
        return None
    s = repo.strip()
    m = re.match(r"^https?://github\.com/([^/]+/[^/]+?)(?:\.git)?/?$", s)
    if m:
        return m.group(1)
    if "/" in s and " " not in s:
        return s.strip("/")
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
    repo = _normalize_repo(fork_repo) or _normalize_repo(upstream_repo)
    if not repo and pr_url:
        m = re.match(r"^https?://github\.com/([^/]+/[^/]+)/pull/\d+", pr_url.strip())
        if m:
            repo = m.group(1)
    ref = (commit_sha or branch or "").strip()
    if not repo or not ref:
        return None
    sub_dir = (submission_dir or "").strip().strip("/")
    if not sub_dir:
        if not problem_id:
            return None
        owner = repo.split("/", 1)[0]
        sub_dir = f"submissions/{problem_id}/{owner}"
    enc_ref = quote(ref, safe="")
    base = f"https://github.com/{repo}/blob/{enc_ref}/{sub_dir}"
    commit_url = f"https://github.com/{repo}/commit/{quote(commit_sha.strip(), safe='')}" if commit_sha else None
    return GithubProofLinks(
        main_lean_url=f"{base}/lean/Main.lean",
        report_tex_url=f"{base}/report.tex",
        report_pdf_url=f"{base}/report.pdf",
        commit_url=commit_url,
    )
