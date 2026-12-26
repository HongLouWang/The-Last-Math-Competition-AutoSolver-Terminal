"""Dual-mode [Rendered Rich+Unicode Math | Raw Markdown] viewer widget."""

from __future__ import annotations

from rich.markdown import Markdown
from rich.syntax import Syntax
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Static

from tlmc_terminal.utils.math_markdown import transcribe_latex_math_in_markdown


class MarkdownMathView(Vertical):
    """Renders conjecture statements and reports with Unicode math or raw Markdown source."""

    def __init__(self, *, title: str = "", id: str | None = None) -> None:
        super().__init__(id=id, classes="card")
        self._title = title
        self._content = ""
        self._mode = "rendered"

    def compose(self) -> ComposeResult:
        tr = getattr(self.app, "translator", None)
        rendered_lbl = tr.t("problemDetail.rendered") if tr is not None else "Rendered"
        raw_lbl = tr.t("problemDetail.rawMarkdown") if tr is not None else "Raw Markdown"
        copy_lbl = tr.t("common.copy") if tr is not None else "Copy"
        with Horizontal(classes="row gap-1"):
            yield Static(self._title, id="md-view-title", classes="section-title")
            yield Button(rendered_lbl, id="md-mode-rendered", classes="pill-btn active-pill")
            yield Button(raw_lbl, id="md-mode-raw", classes="pill-btn")
            yield Button(copy_lbl, id="md-copy-btn", classes="pill-btn")
        yield Static("", id="md-view-body")

    def set_content(self, content: str, *, title: str | None = None) -> None:
        self._content = content
        if title is not None:
            self._title = title
            self.query_one("#md-view-title", Static).update(title)
        self._render_body()

    def _render_body(self) -> None:
        body = self.query_one("#md-view-body", Static)
        rendered_btn = self.query_one("#md-mode-rendered", Button)
        raw_btn = self.query_one("#md-mode-raw", Button)
        if self._mode == "rendered":
            rendered_btn.add_class("active-pill")
            raw_btn.remove_class("active-pill")
            body.update(Markdown(transcribe_latex_math_in_markdown(self._content or "")))
        else:
            raw_btn.add_class("active-pill")
            rendered_btn.remove_class("active-pill")
            body.update(Syntax(self._content or "", "markdown", line_numbers=True, word_wrap=True))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "md-mode-rendered":
            event.stop()
            self._mode = "rendered"
            self._render_body()
        elif event.button.id == "md-mode-raw":
            event.stop()
            self._mode = "raw"
            self._render_body()
        elif event.button.id == "md-copy-btn":
            event.stop()
            if hasattr(self.app, "copy_text"):
                self.app.copy_text(self._content)  # type: ignore[attr-defined]
