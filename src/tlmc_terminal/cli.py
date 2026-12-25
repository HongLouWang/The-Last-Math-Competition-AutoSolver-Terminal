"""Command-line entry point for tlmc-terminal."""

from __future__ import annotations

import argparse
import platform
import sys

from tlmc_terminal import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tlmc-terminal",
        description="Cross-platform terminal client for TLMC AutoResolver.",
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
        help="Print runtime environment information.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.info:
        print(
            f"tlmc-terminal {__version__} | "
            f"os={platform.system()} arch={platform.machine()} "
            f"python={platform.python_version()}"
        )
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
