from __future__ import annotations

import pytest
from keyring.backend import KeyringBackend
from keyring.errors import KeyringError

from tlmc_terminal.auth.keyring_store import CredentialStore, EphemeralMemoryBackend
from tlmc_terminal.cli import main as cli_main


class BrokenKeyringBackend(KeyringBackend):
    priority = 1

    def get_password(self, service: str, username: str) -> str | None:
        raise KeyringError("D-Bus session bus not available")

    def set_password(self, service: str, username: str, password: str) -> None:
        raise KeyringError("D-Bus session bus not available")

    def delete_password(self, service: str, username: str) -> None:
        raise KeyringError("D-Bus session bus not available")


def test_session_and_optional_key_isolation_across_servers() -> None:
    store = CredentialStore(backend=EphemeralMemoryBackend(), backend_label="TestMemory", is_persistent=False)
    store.save_session("https://10.0.0.8", "tok_a", "2027-01-24T00:00:00Z")
    store.save_session("http://127.0.0.1:8089", "tok_b", None)
    store.save_access_key("https://10.0.0.8", "secret_key_a")

    sess_a = store.load_session("https://10.0.0.8")
    sess_b = store.load_session("http://127.0.0.1:8089")
    assert sess_a is not None and sess_a.token == "tok_a"
    assert sess_b is not None and sess_b.token == "tok_b"
    assert store.load_access_key("https://10.0.0.8") == "secret_key_a"
    assert store.load_access_key("http://127.0.0.1:8089") is None

    store.purge_server("https://10.0.0.8")
    assert store.load_session("https://10.0.0.8") is None
    assert store.load_access_key("https://10.0.0.8") is None
    sess_b_after = store.load_session("http://127.0.0.1:8089")
    assert sess_b_after is not None and sess_b_after.token == "tok_b"


def test_broken_os_keyring_gracefully_degrades_to_ephemeral_memory() -> None:
    store = CredentialStore.from_backend_with_probe(BrokenKeyringBackend(), "GNOME Keyring / SecretService")
    assert store.is_persistent is False
    assert "Memory-Only" in store.backend_label
    store.save_session("https://10.0.0.8", "ephemeral_tok", None)
    sess = store.load_session("https://10.0.0.8")
    assert sess is not None and sess.token == "ephemeral_tok"


def test_cli_info_and_version_preserve_ci_smoke_contracts(capsys: pytest.CaptureFixture[str]) -> None:
    rc = cli_main(["--info"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "tlmc-terminal" in out
    assert "os=" in out and "python=" in out and "keyring=" in out
