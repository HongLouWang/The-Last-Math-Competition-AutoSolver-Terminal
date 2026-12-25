"""Command-line entry point for tlmc-terminal."""

from __future__ import annotations

import argparse
import os
import platform
import sys
from pathlib import Path

from tlmc_terminal import __version__
from tlmc_terminal.auth.keyring_store import CredentialStore
from tlmc_terminal.config.settings import LocalConfigStore


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tlmc-terminal",
        description="Cross-platform Rich + Textual TUI client for TLMC AutoResolver.",
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "--info",
        action="store_true",
        help="Print runtime environment and OS credential vault information.",
    )
    parser.add_argument(
        "--server",
        default=None,
        help="Target server address (IP, IP:Port, domain, or http(s):// URL). Overrides TLMC_SERVER.",
    )
    parser.add_argument(
        "--profile",
        default=None,
        help="Saved server profile ID or label to activate on startup.",
    )
    parser.add_argument(
        "--lang",
        choices=["en", "zh"],
        default=None,
        help="Override UI language (en or zh).",
    )
    parser.add_argument(
        "--theme",
        choices=["dark", "light", "system"],
        default=None,
        help="Override UI color theme (dark, light, or system).",
    )
    parser.add_argument(
        "--ca-bundle",
        default=None,
        help="Custom PEM CA bundle path for TLS verification (overrides TLMC_CA_BUNDLE).",
    )
    parser.add_argument(
        "--logout",
        action="store_true",
        help="Clear stored session token and access key from the OS credential vault and exit.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="When paired with --logout, clear stored credentials for all saved server profiles.",
    )
    return parser


def _handle_logout(args: argparse.Namespace, config_store: LocalConfigStore, vault: CredentialStore) -> int:
    if args.all:
        profiles = config_store.list_profiles()
        for prof in profiles:
            vault.purge_server(prof.base_url)
        print(f"Cleared stored credentials for {len(profiles)} saved server profile(s).")
        return 0

    target_url: str | None = None
    if args.server:
        target_url = args.server.strip().rstrip("/")
        prof = config_store.get_profile(target_url)
        if prof is not None:
            target_url = prof.base_url
    elif args.profile:
        prof = config_store.get_profile(args.profile)
        if prof is not None:
            target_url = prof.base_url
    else:
        settings = config_store.load_settings()
        if settings.active_profile_id:
            prof = config_store.get_profile(settings.active_profile_id)
            if prof is not None:
                target_url = prof.base_url

    if not target_url:
        print("No active server profile found to log out from.")
        return 0

    vault.purge_server(target_url)
    print(f"Cleared stored credentials for {target_url}.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.info:
        vault = CredentialStore.create_default()
        print(
            f"tlmc-terminal {__version__} | "
            f"os={platform.system()} arch={platform.machine()} "
            f"python={platform.python_version()} "
            f"keyring={vault.backend_label}"
        )
        return 0

    config_store = LocalConfigStore()
    vault = CredentialStore.create_default()

    if args.logout:
        return _handle_logout(args, config_store, vault)

    from tlmc_terminal.ui.app import TlmcTerminalApp

    server_override = args.server or os.environ.get("TLMC_SERVER") or None
    ca_bundle = args.ca_bundle or os.environ.get("TLMC_CA_BUNDLE") or None
    app = TlmcTerminalApp(
        config_store=config_store,
        credential_store=vault,
        server_override=server_override,
        profile_override=args.profile,
        lang_override=args.lang,
        theme_override=args.theme,
        ca_bundle_override=str(Path(ca_bundle).expanduser()) if ca_bundle else None,
        env_access_key=os.environ.get("TLMC_ACCESS_KEY") or None,
        env_token=os.environ.get("TLMC_TOKEN") or None,
    )
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
