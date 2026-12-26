from __future__ import annotations

import json
import sys
from pathlib import Path

from tlmc_terminal.config.settings import LocalConfigStore, ServerProfile
from tlmc_terminal.types import format_nullable_rate, format_rate_cell, parse_nullable_rate


def test_config_store_roundtrip_and_posix_0600_permissions(tmp_path: Path) -> None:
    store = LocalConfigStore(config_dir=tmp_path / "cfg")
    settings = store.load_settings()
    assert settings.theme == "dark"
    assert settings.auto_poll is True

    prof = ServerProfile.create(
        raw_input="10.0.0.8",
        base_url="https://10.0.0.8",
        remember_key=True,
        tls_mode="pinned_sha256",
        tls_pin_sha256="ab" * 32,
    )
    saved = store.upsert_profile(prof)
    settings.active_profile_id = saved.id
    settings.locale = "zh"
    store.save_settings(settings)

    reloaded = store.load_settings()
    assert reloaded.locale == "zh"
    assert reloaded.active_profile_id == saved.id
    assert store.get_profile(saved.id) == saved
    assert store.get_profile("https://10.0.0.8") == saved

    raw_profiles_text = (tmp_path / "cfg" / "profiles.json").read_text(encoding="utf-8")
    parsed = json.loads(raw_profiles_text)
    for entry in parsed["profiles"]:
        assert "token" not in entry
        assert "access_key" not in entry

    if sys.platform != "win32":
        mode = (tmp_path / "cfg" / "profiles.json").stat().st_mode & 0o777
        assert mode == 0o600


def test_upsert_profile_deduplicates_by_canonical_base_url(tmp_path: Path) -> None:
    store = LocalConfigStore(config_dir=tmp_path)
    p1 = store.upsert_profile(ServerProfile.create(raw_input="10.0.0.8", base_url="https://10.0.0.8"))
    p2 = store.upsert_profile(
        ServerProfile.create(raw_input="10.0.0.8:443", base_url="https://10.0.0.8", remember_key=True)
    )
    assert p1.id == p2.id
    assert len(store.list_profiles()) == 1
    assert store.list_profiles()[0].remember_key is True


def test_parse_and_format_nullable_rate_preserves_zero_vs_none() -> None:
    assert parse_nullable_rate("") is None
    assert parse_nullable_rate("   ") is None
    assert parse_nullable_rate("0") == 0.0
    assert parse_nullable_rate("0.0") == 0.0
    assert parse_nullable_rate("0.55") == 0.55

    assert format_nullable_rate(None) == ""
    assert format_nullable_rate(0.0) == "0"
    assert format_nullable_rate(0.55) == "0.55"

    assert format_rate_cell(None) == "Fallback"
    assert format_rate_cell(0.0) == "$0 (Free)"
    assert format_rate_cell(1.25) == "$1.25"
