"""Cross-platform external browser URL and local PDF viewer launcher."""

from __future__ import annotations

import os
import subprocess
import sys
import webbrowser
from pathlib import Path


def _is_headless_linux() -> bool:
    return sys.platform.startswith("linux") and not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY")


def open_external_url(url: str) -> bool:
    """Open an HTTP(S) URL in the default OS browser; return False on headless systems."""
    if _is_headless_linux():
        return False
    try:
        return bool(webbrowser.open(url, new=2))
    except Exception:
        return False


def open_local_file(path: Path) -> bool:
    """Open a local file (such as report.pdf) in the default OS viewer."""
    if not path.exists() or _is_headless_linux():
        return False
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        if sys.platform == "win32":
            os.startfile(str(path))  # type: ignore[attr-defined]
            return True
        subprocess.Popen(["xdg-open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False
