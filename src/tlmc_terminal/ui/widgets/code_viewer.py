"""Line-numbered Rich Syntax code viewer widget."""

from __future__ import annotations

from rich.syntax import Syntax
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Static

_LEXER_MAP = {
    "lean": "haskell",
    "latex": "latex",
    "json": "json",
    "markdown": "markdown",
    "text": "text",
}


class CodeViewer(Vertical):
    """Syntax-highlighted code/log panel with Copy button and truncation notice."""

    def __init__(self, *, id: str | None = None) -> None:
        super().__init__(id=id, classes="card")
        self._raw_content = ""

    def compose(self) -> ComposeResult:
        with Horizontal(classes="row gap-1"):
            yield Static("", id="code-viewer-header")
            yield Button("Copy", id="code-viewer-copy", variant="default")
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
        meta = title
        if size_bytes is not None:
            meta = f"{meta} ({size_bytes:,} B)" if meta else f"{size_bytes:,} B"
        if truncated:
            meta = f"{meta} [TRUNCATED]"
        self.query_one("#code-viewer-header", Static).update(meta)
        lexer = _LEXER_MAP.get(language, "text")
        syntax = Syntax(content or "", lexer, line_numbers=True, word_wrap=True)
        self.query_one("#code-viewer-body", Static).update(syntax)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "code-viewer-copy":
            event.stop()
            if hasattr(self.app, "copy_text"):
                self.app.copy_text(self._raw_content)  # type: ignore[attr-defined]
