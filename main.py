#!/usr/bin/env python3
from __future__ import annotations

import sys
import os
from pathlib import Path
import subprocess

from _version import __version__
from provision import ProvisionError, run as provision_run


APP_ROOT = Path(__file__).resolve().parent
ANSI_GRAY = "\033[38;5;245m"
ANSI_RESET = "\033[0m"
INSTALL_SCRIPT = APP_ROOT / "install.sh"
HELP_TEXT = """genesys
install c3po, nebula, tesseract, r2d2, crusade, and skills

  genesys
    ask for the root GitHub token and the Nebula SSH token, then install
  genesys help
    show this help
  genesys version
    print the installed version
  genesys upgrade
    reinstall this genesys checkout
"""


def muted(text: str) -> str:
    if not sys.stdout.isatty() or "NO_COLOR" in os.environ:
        return text
    return f"{ANSI_GRAY}{text}{ANSI_RESET}"


def print_help() -> None:
    print(muted(HELP_TEXT.rstrip()))


def upgrade_app() -> int:
    if not INSTALL_SCRIPT.exists():
        print(f"install.sh is missing: {INSTALL_SCRIPT}", file=sys.stderr)
        return 1
    return subprocess.run(["bash", str(INSTALL_SCRIPT), "upgrade"], check=False).returncode


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args == ["help"]:
        print_help()
        return 0
    if args == ["version"]:
        print(__version__)
        return 0
    if args == ["upgrade"]:
        return upgrade_app()
    if not args or args == ["run"]:
        try:
            provision_run(Path.home())
        except ProvisionError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        return 0
    print("usage: genesys", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
