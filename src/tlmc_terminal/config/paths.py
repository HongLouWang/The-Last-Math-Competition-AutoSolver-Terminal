"""Cross-platform config/download directories and 0600 atomic JSON writes."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

from platformdirs import user_config_dir, user_downloads_dir

APP_NAME = "tlmc-terminal"


def get_config_dir(override: Path | None = None) -> Path:
    """Return the user config directory, creating it with mode 0700 on POSIX."""
    path = Path(override) if override is not None else Path(user_config_dir(APP_NAME))
    path.mkdir(parents=True, exist_ok=True)
    if sys.platform != "win32":
        try:
            os.chmod(path, 0o700)
        except OSError:
            pass
    return path


def get_downloads_dir() -> Path:
    """Return the user's Downloads directory (falling back to home)."""
    try:
        dl = Path(user_downloads_dir())
        if dl.exists():
            return dl
    except Exception:
        pass
    return Path.home()


def atomic_write_json(path: Path, data: dict[str, Any]) -> None:
    """Atomically write JSON with restrictive 0600 permissions on POSIX."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform != "win32":
        try:
            os.chmod(path.parent, 0o700)
        except OSError:
            pass

    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        if sys.platform != "win32":
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
        if sys.platform != "win32":
            os.chmod(path, 0o600)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
