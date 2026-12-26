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
from tlmc_terminal.utils.unicode_charts import render_braille_timeseries, render_funnel_segments


def test_en_and_zh_message_catalogs_have_identical_keys_and_locale_detection() -> None:
    assert set(EN_MESSAGES.keys()) == set(ZH_MESSAGES.keys())
    for required in (
        "nav.routing",
        "nav.github",
        "routing.priceCacheWrite30m",
        "routing.priceCacheWrite12h",
        "github.forkRequiredErr",
        "taskPin.pin",
    ):
        assert required in EN_MESSAGES
        assert required in ZH_MESSAGES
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

    segs = render_funnel_segments({"available": 80, "merged": 20}, width=20)
    assert sum(c for _, _, c, _ in segs) == 20

    chart = render_braille_timeseries(
        {"weekly": [0.95, 0.80, 0.60, 0.45], "five_hour": [0.5, 0.7, 0.9]}, width=24, height_rows=4
    )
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

    fallback_links = build_github_proof_links(
        fork_repo="your-github-id/The-Last-Math-Competition",
        upstream_repo="RSI-Labs/The-Last-Math-Competition",
        pr_url="https://github.com/RSI-Labs/The-Last-Math-Competition/pull/88",
        branch="submission-00000000012",
        commit_sha=None,
        submission_dir="var/runs/00000000012/task-1",
        problem_id="00000000012",
    )
    assert fallback_links is not None
    assert fallback_links.repo_slug == "RSI-Labs/The-Last-Math-Competition"
    assert fallback_links.main_lean_url == (
        "https://github.com/RSI-Labs/The-Last-Math-Competition/blob/submission-00000000012/submissions/00000000012/lean/Main.lean"
    )
    assert fallback_links.commit_url is None
    assert (
        build_github_proof_links(
            fork_repo="your-github-id/The-Last-Math-Competition",
            upstream_repo=None,
            pr_url="https://github.com/RSI-Labs/The-Last-Math-Competition/pull/88",
            branch="submission-00000000012",
            commit_sha=None,
            submission_dir=None,
            problem_id="00000000012",
        )
        is None
    )

    solutions_links = build_github_proof_links(
        fork_repo="https://github.com/Alice/TLMC-Fork.git",
        upstream_repo=None,
        pr_url=None,
        branch="submission-00000000015",
        commit_sha=None,
        submission_dir="var/mirror/solutions/00000000015/alice_submission_20261227000000",
        problem_id="00000000015",
    )
    assert solutions_links is not None
    assert solutions_links.main_lean_url == (
        "https://github.com/Alice/TLMC-Fork/blob/submission-00000000015/solutions/00000000015/alice_submission_20261227000000/lean/Main.lean"
    )
