"""Line-numbered Rich Syntax code viewer widget with Lean 4 support and sorry/admit warnings."""

from __future__ import annotations

import re

from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound
from rich.syntax import Syntax
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Static

_SORRY_ADMIT_RE = re.compile(r"\b(?:sorry|admit)\b")
_SORRY_ADMIT_STYLE = "bold #fbbf24 on #451a03"


def _resolve_lean_lexer() -> str:
    try:
        get_lexer_by_name("lean4")
        return "lean4"
    except ClassNotFound:
        return "lean"


_LEXER_MAP = {
    "lean": _resolve_lean_lexer(),
    "latex": "latex",
    "json": "json",
    "markdown": "markdown",
    "text": "text",
}


class CodeViewer(Vertical):
    """Syntax-highlighted code/log panel with Copy button, Lean 4 sorry/admit highlighting, and truncation notice."""

    def __init__(self, *, id: str | None = None) -> None:
        super().__init__(id=id, classes="card")
        self._raw_content = ""
        self.last_syntax: Syntax | None = None
        self.last_sorry_count: int = 0

    def _tr(self, key: str, fallback: str, **kwargs: object) -> str:
        tr = getattr(self.app, "translator", None)
        if tr is not None:
            return str(tr.t(key, **kwargs))
        return fallback.format(**kwargs) if kwargs else fallback

    def compose(self) -> ComposeResult:
        with Horizontal(classes="row gap-1"):
            yield Static("", id="code-viewer-header")
            yield Button(self._tr("common.copy", "Copy"), id="code-viewer-copy", variant="default")
        yield Static("", id="code-viewer-body")

    def set_code(
        self,
        content: str,
        *,
        language: str = "text",
        title: str = "",
        size_bytes: int | None = None,
        truncated: bool = False,
    ) -> None:
        self._raw_content = content
        lexer = _LEXER_MAP.get(language, "text")
        syntax = Syntax(content or "", lexer, line_numbers=True, word_wrap=True)

        sorry_count = 0
        if language == "lean" and content:
            for line_no, line in enumerate(content.splitlines(), start=1):
                for m in _SORRY_ADMIT_RE.finditer(line):
                    syntax.stylize_range(_SORRY_ADMIT_STYLE, (line_no, m.start()), (line_no, m.end()))
                    sorry_count += 1

        self.last_syntax = syntax
        self.last_sorry_count = sorry_count

        meta = title
        if size_bytes is not None:
            meta = f"{meta} ({size_bytes:,} B)" if meta else f"{size_bytes:,} B"
        if sorry_count > 0:
            warn_tag = self._tr("codeViewer.sorryWarning", "[⚠ {count} sorry/admit]", count=sorry_count)
            meta = f"{meta} {warn_tag}" if meta else warn_tag
        if truncated:
            trunc_tag = self._tr("problemDetail.truncated", "TRUNCATED")
            meta = f"{meta} [{trunc_tag}]" if meta else f"[{trunc_tag}]"
        self.query_one("#code-viewer-header", Static).update(meta)
        self.query_one("#code-viewer-body", Static).update(syntax)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "code-viewer-copy":
            event.stop()
            if hasattr(self.app, "copy_text"):
                self.app.copy_text(self._raw_content)  # type: ignore[attr-defined]
