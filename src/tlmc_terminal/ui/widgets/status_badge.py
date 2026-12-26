"""Semantic StatusBadge helper matching Web Dashboard color taxonomy."""

from __future__ import annotations

from rich.text import Text
from textual.widgets import Static

from tlmc_terminal.i18n.translator import Translator

_OK_VALUES = frozenset({"merged", "ok", "none", "SUBMITTED", "available", "active", "ACCEPTED", "proven", "APPROVED", "easy"})
_READY_VALUES = frozenset({"READY_TO_SUBMIT", "ready_to_submit"})
_INFO_VALUES = frozenset({"PROVING", "CHECKING", "REVIEWING", "QUEUED", "in_progress", "open", "RUNNING", "COMMENTED", "medium"})
_WARN_VALUES = frozenset(
    {"drain", "PAUSED_QUOTA", "PAUSED_MANUAL", "reworking", "pending", "cooldown", "MAJOR", "pr_closed", "CHANGES_REQUESTED", "hard", "reason_unknown"}
)
_ERR_VALUES = frozenset(
    {
        "stop",
        "CRASHED",
        "FAILED_BUDGET",
        "FAILED_CRASH",
        "CHECK_FAILED",
        "ABORTED",
        "exhausted",
        "resubmit_exhausted",
        "closed",
        "disabled",
        "needs_reauth",
        "REJECTED",
        "FAILED",
        "BLOCKER",
        "disproven",
        "very_hard",
    }
)


def status_style(raw: str) -> str:
    if raw in _READY_VALUES:
        return "bold #6ee7b7"
    if raw in _OK_VALUES:
        return "bold #34d399"
    if raw in _INFO_VALUES:
        return "bold #38bdf8"
    if raw in _WARN_VALUES:
        return "bold #fbbf24"
    if raw in _ERR_VALUES:
        return "bold #f87171"
    return "#a1a1aa"


def status_text(raw: str, translator: Translator | None = None, *, show_raw_in_zh: bool = False) -> Text:
    label = translator.format_status(raw, show_raw_in_zh=show_raw_in_zh) if translator else raw
    return Text(f"[{label}]", style=status_style(raw))


class StatusBadge(Static):
    """Inline semantic badge widget."""

    def __init__(
        self,
        value: str,
        *,
        translator: Translator | None = None,
        show_raw_in_zh: bool = False,
        **kwargs,
    ) -> None:
        super().__init__(status_text(value, translator, show_raw_in_zh=show_raw_in_zh), **kwargs)
        self._value = value
        self._translator = translator
        self._show_raw = show_raw_in_zh

    def set_value(self, value: str, translator: Translator | None = None) -> None:
        self._value = value
        if translator is not None:
            self._translator = translator
        self.update(status_text(self._value, self._translator, show_raw_in_zh=self._show_raw))
