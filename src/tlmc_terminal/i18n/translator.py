"""OS locale detection, bilingual translator, and protocol enum formatter."""

from __future__ import annotations

import locale as py_locale
import os
from collections.abc import Mapping
from typing import Any

from tlmc_terminal.i18n.en import EN_MESSAGES
from tlmc_terminal.i18n.zh import ZH_MESSAGES
from tlmc_terminal.types import LocaleCode

_ZH_ENUM_LABELS: dict[str, str] = {
    "available": "可认领",
    "in_progress": "进行中",
    "ready_to_submit": "待审批",
    "submitted": "已提交",
    "merged": "已合并",
    "pr_closed": "PR 已关闭",
    "resubmit_exhausted": "返工耗尽",
    "unprovable": "不可证",
    "solved_upstream": "上游已解",
    "open": "开放",
    "proven": "已证",
    "disproven": "已证伪",
    "closed": "已关闭",
    "superseded": "已替代",
    "QUEUED": "排队中",
    "PROVING": "证明中",
    "CHECKING": "检查中",
    "REVIEWING": "审阅中",
    "READY_TO_SUBMIT": "待审批",
    "SUBMITTED": "已提交",
    "PAUSED_QUOTA": "配额暂停",
    "PAUSED_MANUAL": "手动暂停",
    "CRASHED": "崩溃",
    "UNPROVABLE": "不可证",
    "FAILED_BUDGET": "预算耗尽",
    "FAILED_CRASH": "崩溃失败",
    "ABORTED": "已中止",
    "ACCEPTED": "已通过",
    "REJECTED": "已驳回",
    "CHECK_FAILED": "检查未过",
    "RUNNING": "运行中",
    "FAILED": "失败",
    "active": "活跃",
    "cooldown": "冷却中",
    "exhausted": "配额耗尽",
    "disabled": "已禁用",
    "needs_reauth": "需重授权",
    "pending": "待处理",
    "reworking": "返工中",
    "reason_unknown": "原因未知",
    "ok": "正常",
    "none": "无",
    "drain": "排空中",
    "stop": "已急停",
    "easy": "简单",
    "medium": "中等",
    "hard": "困难",
    "very_hard": "极难",
    "APPROVED": "已批准",
    "CHANGES_REQUESTED": "请求修改",
    "COMMENTED": "已评论",
}


def detect_default_locale(env: Mapping[str, str] | None = None) -> LocaleCode:
    """Detect initial UI locale: 'zh' if OS locale starts with zh, else 'en'."""
    source = env if env is not None else os.environ
    for var in ("TLMC_LANG", "LC_ALL", "LC_MESSAGES", "LANG"):
        val = (source.get(var) or "").strip().lower()
        if val:
            return "zh" if val.startswith("zh") else "en"
    if env is None:
        try:
            sys_loc, _ = py_locale.getlocale()
            if sys_loc and sys_loc.lower().startswith("zh"):
                return "zh"
        except Exception:
            pass
    return "en"


class Translator:
    """Type-safe bilingual message resolver preserving protocol enum fidelity."""

    def __init__(self, locale: LocaleCode = "en") -> None:
        self.locale: LocaleCode = locale

    def t(self, key: str, **kwargs: Any) -> str:
        catalog = ZH_MESSAGES if self.locale == "zh" else EN_MESSAGES
        template = catalog.get(key) or EN_MESSAGES.get(key) or key
        if kwargs:
            try:
                return template.format(**kwargs)
            except Exception:
                return template
        return template

    def format_status(self, raw: str, *, show_raw_in_zh: bool = False) -> str:
        if self.locale != "zh":
            return raw
        zh = _ZH_ENUM_LABELS.get(raw)
        if not zh:
            return raw
        return f"{zh} · {raw}" if show_raw_in_zh else zh
