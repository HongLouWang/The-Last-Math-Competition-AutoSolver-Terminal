"""Non-secret user settings and multi-server profile persistence."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from tlmc_terminal.config.paths import atomic_write_json, get_config_dir
from tlmc_terminal.types import LocaleCode, ThemeMode, TlsMode


def profile_id_for_url(base_url: str) -> str:
    """Derive a deterministic profile identifier from a canonical base URL."""
    digest = hashlib.sha256(base_url.strip().rstrip("/").encode("utf-8")).hexdigest()[:8]
    return f"prof_{digest}"


@dataclass
class ServerProfile:
    """Non-secret server connection profile stored in profiles.json."""

    id: str
    label: str
    raw_input: str
    base_url: str
    remember_key: bool = False
    tls_mode: TlsMode = "strict"
    tls_pin_sha256: str | None = None
    ca_bundle_path: str | None = None
    last_connected_at: str | None = None

    @classmethod
    def create(
        cls,
        raw_input: str,
        base_url: str,
        *,
        label: str | None = None,
        remember_key: bool = False,
        tls_mode: TlsMode = "strict",
        tls_pin_sha256: str | None = None,
        ca_bundle_path: str | None = None,
        last_connected_at: str | None = None,
    ) -> ServerProfile:
        clean_base = base_url.strip().rstrip("/")
        return cls(
            id=profile_id_for_url(clean_base),
            label=(label or raw_input or clean_base).strip(),
            raw_input=raw_input.strip(),
            base_url=clean_base,
            remember_key=bool(remember_key),
            tls_mode=tls_mode,
            tls_pin_sha256=tls_pin_sha256.lower() if tls_pin_sha256 else None,
            ca_bundle_path=ca_bundle_path or None,
            last_connected_at=last_connected_at or datetime.now(UTC).isoformat(),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "raw_input": self.raw_input,
            "base_url": self.base_url,
            "remember_key": self.remember_key,
            "tls_mode": self.tls_mode,
            "tls_pin_sha256": self.tls_pin_sha256,
            "ca_bundle_path": self.ca_bundle_path,
            "last_connected_at": self.last_connected_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ServerProfile:
        base_url = str(data.get("base_url") or "").strip().rstrip("/")
        raw_input = str(data.get("raw_input") or base_url).strip()
        tls_mode = str(data.get("tls_mode") or "strict")
        if tls_mode not in ("strict", "custom_ca", "pinned_sha256"):
            tls_mode = "strict"
        pin = data.get("tls_pin_sha256")
        return cls(
            id=str(data.get("id") or profile_id_for_url(base_url)),
            label=str(data.get("label") or raw_input or base_url),
            raw_input=raw_input,
            base_url=base_url,
            remember_key=bool(data.get("remember_key", False)),
            tls_mode=tls_mode,  # type: ignore[arg-type]
            tls_pin_sha256=str(pin).lower() if pin else None,
            ca_bundle_path=str(data["ca_bundle_path"]) if data.get("ca_bundle_path") else None,
            last_connected_at=str(data["last_connected_at"]) if data.get("last_connected_at") else None,
        )


@dataclass
class UserSettings:
    """Non-secret UI and connection preferences stored in settings.json."""

    locale: LocaleCode | None = None
    theme: ThemeMode = "dark"
    sidebar_collapsed: bool = False
    auto_poll: bool = True
    active_profile_id: str | None = None
    pdf_download_dir: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": 1,
            "locale": self.locale,
            "theme": self.theme,
            "sidebar_collapsed": self.sidebar_collapsed,
            "auto_poll": self.auto_poll,
            "active_profile_id": self.active_profile_id,
            "pdf_download_dir": self.pdf_download_dir,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> UserSettings:
        loc = data.get("locale")
        if loc not in ("en", "zh"):
            loc = None
        theme = data.get("theme")
        if theme not in ("dark", "light", "system"):
            theme = "dark"
        return cls(
            locale=loc,
            theme=theme,
            sidebar_collapsed=bool(data.get("sidebar_collapsed", False)),
            auto_poll=bool(data.get("auto_poll", True)),
            active_profile_id=str(data["active_profile_id"]) if data.get("active_profile_id") else None,
            pdf_download_dir=str(data["pdf_download_dir"]) if data.get("pdf_download_dir") else None,
        )


class LocalConfigStore:
    """Manages settings.json and profiles.json under the user's config directory."""

    def __init__(self, config_dir: Path | None = None) -> None:
        self._dir = get_config_dir(config_dir)
        self._settings_path = self._dir / "settings.json"
        self._profiles_path = self._dir / "profiles.json"

    @property
    def config_dir(self) -> Path:
        return self._dir

    def load_settings(self) -> UserSettings:
        if not self._settings_path.is_file():
            return UserSettings()
        try:
            raw = json.loads(self._settings_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return UserSettings.from_dict(raw)
        except (OSError, ValueError):
            pass
        return UserSettings()

    def save_settings(self, settings: UserSettings) -> None:
        atomic_write_json(self._settings_path, settings.to_dict())

    def list_profiles(self) -> list[ServerProfile]:
        if not self._profiles_path.is_file():
            return []
        try:
            raw = json.loads(self._profiles_path.read_text(encoding="utf-8"))
            items = raw.get("profiles", []) if isinstance(raw, dict) else []
            out = [ServerProfile.from_dict(item) for item in items if isinstance(item, dict) and item.get("base_url")]
            out.sort(key=lambda p: p.last_connected_at or "", reverse=True)
            return out
        except (OSError, ValueError):
            return []

    def _save_profiles(self, profiles: list[ServerProfile]) -> None:
        atomic_write_json(
            self._profiles_path,
            {"version": 1, "profiles": [p.to_dict() for p in profiles]},
        )

    def upsert_profile(self, profile: ServerProfile) -> ServerProfile:
        clean_base = profile.base_url.strip().rstrip("/")
        profile.base_url = clean_base
        profile.id = profile_id_for_url(clean_base)
        profiles = [p for p in self.list_profiles() if p.id != profile.id and p.base_url != clean_base]
        profiles.insert(0, profile)
        self._save_profiles(profiles)
        return profile

    def remove_profile(self, key: str) -> None:
        clean = key.strip().rstrip("/")
        profiles = [p for p in self.list_profiles() if p.id != clean and p.base_url != clean]
        self._save_profiles(profiles)

    def get_profile(self, key: str) -> ServerProfile | None:
        clean = key.strip().rstrip("/")
        for prof in self.list_profiles():
            if prof.id == clean or prof.base_url == clean or prof.label == clean:
                return prof
        return None
