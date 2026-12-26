"""Stage 4 (P3) tests: Lean 4 syntax lexer + sorry/admit highlighting, 1:1 EN/ZH i18n parity & placeholder validation, and Chinese UI rendering."""

from __future__ import annotations

import pathlib
import re
import string
from pathlib import Path

import httpx
import pytest
import respx
from textual.app import App, ComposeResult
from textual.widgets import Button, Static

from tests.test_tui_overview_and_prs import _seed_authed_app
from tests.test_tui_routing_and_github import _mock_base_shell
from tlmc_terminal.i18n.en import EN_MESSAGES
from tlmc_terminal.i18n.translator import Translator
from tlmc_terminal.i18n.zh import ZH_MESSAGES
from tlmc_terminal.ui.widgets.code_viewer import CodeViewer
from tlmc_terminal.ui.widgets.markdown_math import MarkdownMathView
from tlmc_terminal.ui.widgets.pager import DataTablePager


def _extract_placeholders(template: str) -> set[str]:
    return {
        field_name
        for _, field_name, _, _ in string.Formatter().parse(template)
        if field_name is not None
    }


def test_stage4_i18n_en_zh_strict_parity_and_placeholders() -> None:
    assert set(EN_MESSAGES) == set(ZH_MESSAGES)

    for key in EN_MESSAGES:
        en_ph = _extract_placeholders(EN_MESSAGES[key])
        zh_ph = _extract_placeholders(ZH_MESSAGES[key])
        assert en_ph == zh_ph, f"Placeholder mismatch for {key}: EN={en_ph} ZH={zh_ph}"

    src_root = pathlib.Path(__file__).resolve().parents[1] / "src" / "tlmc_terminal"
    missing: list[tuple[str, str]] = []
    for py_file in src_root.rglob("*.py"):
        text = py_file.read_text(encoding="utf-8")
        for m in re.finditer(r"(?:\.t|_t|_tr)\(\s*['\"]([a-zA-Z0-9_.-]+)['\"]", text):
            k = m.group(1)
            if k not in EN_MESSAGES or k not in ZH_MESSAGES:
                missing.append((k, str(py_file.name)))
    assert missing == [], f"Missing i18n keys: {missing}"


class _WidgetHarnessApp(App[None]):
    def __init__(self, locale: str = "zh") -> None:
        super().__init__()
        self.translator = Translator(locale=locale)

    def compose(self) -> ComposeResult:
        yield CodeViewer(id="cv")
        yield MarkdownMathView(title="Proof", id="mmv")
        yield DataTablePager(limit=25, id="pg")


@pytest.mark.asyncio
async def test_stage4_lean4_lexer_sorry_admit_highlighting_and_zh_widgets() -> None:
    app = _WidgetHarnessApp(locale="zh")
    async with app.run_test(size=(120, 40)) as pilot:
        await pilot.pause(0.05)
        cv = app.query_one("#cv", CodeViewer)
        lean_src = (
            "theorem demo (sorry_helper admitted : Prop) : True := by\n"
            "  sorry\n"
            "  admit\n"
        )
        cv.set_code(lean_src, language="lean", title="Proof.lean", size_bytes=len(lean_src), truncated=True)
        await pilot.pause(0.05)

        assert cv.last_syntax is not None
        assert cv.last_syntax.lexer is not None
        assert "lean" in cv.last_syntax.lexer.name.lower()
        assert "haskell" not in cv.last_syntax.lexer.name.lower()
        assert cv.last_sorry_count == 2
        assert len(cv.last_syntax._stylized_ranges) == 2

        header = str(cv.query_one("#code-viewer-header", Static).render())
        assert "2" in header
        assert "sorry/admit" in header
        assert "已截断" in header
        assert str(cv.query_one("#code-viewer-copy", Button).label) == "复制"

        assert str(app.query_one("#md-mode-rendered", Button).label) == "渲染视图"
        assert str(app.query_one("#md-mode-raw", Button).label) == "原始 Markdown"
        assert str(app.query_one("#pager-prev", Button).label) == "◀ 上一页"
        assert str(app.query_one("#pager-next", Button).label) == "下一页 ▶"


@pytest.mark.asyncio
async def test_stage4_zh_locale_shell_and_help_modal(tmp_path: Path) -> None:
    app = _seed_authed_app(tmp_path)
    app.translator = Translator(locale="zh")

    with respx.mock(assert_all_called=False) as router:
        _mock_base_shell(router)
        router.get("https://10.0.0.8/api/v1/events").mock(return_value=httpx.Response(200, json={"items": []}))

        async with app.run_test(size=(150, 50)) as pilot:
            await pilot.pause(0.2)
            # Open HelpSheetModal with '?'
            await pilot.press("?")
            await pilot.pause(0.1)
            assert str(app.screen.query_one("#help-close-btn", Button).label) == "关闭"
            await pilot.click("#help-close-btn")
            await pilot.pause(0.05)
