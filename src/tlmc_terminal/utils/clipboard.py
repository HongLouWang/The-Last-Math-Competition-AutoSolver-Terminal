"""Dual-channel clipboard copy: native OS clipboard + ANSI OSC 52 escape sequence."""

from __future__ import annotations

import base64
import sys
from collections.abc import Callable


def build_osc52_sequence(text: str) -> str:
    """Build an ANSI OSC 52 clipboard sequence compatible with modern & SSH terminals."""
    encoded = base64.b64encode(text.encode("utf-8")).decode("ascii")
    return f"\x1b]52;c;{encoded}\x07"


def copy_to_clipboard(
    text: str,
    *,
    osc52_writer: Callable[[str], None] | None = None,
) -> bool:
    """Copy text to native clipboard (best-effort) and emit OSC 52 for SSH terminals."""
    native_ok = False
    try:
        import pyperclip

        pyperclip.copy(text)
        native_ok = True
    except Exception:
        native_ok = False

    seq = build_osc52_sequence(text)
    if osc52_writer is not None:
        try:
            osc52_writer(seq)
            return True
        except Exception:
            return native_ok

    try:
        if sys.stdout and sys.stdout.isatty():
            sys.stdout.write(seq)
            sys.stdout.flush()
            return True
    except Exception:
        pass
    return native_ok
