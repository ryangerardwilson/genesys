"""Ask for the two tokens, then install the OpenSource tools.

Each tool's own installer puts its binary on the machine. Nebula, tesseract,
and the others read their state from Nebula after that. Genesys does not copy
that state itself.
"""

from __future__ import annotations

import getpass
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = "https://github.com/ryangerardwilson"
# nebula first, so later installers can reach it. skills has no binary.
REPOS = (
    ("nebula", True),
    ("c3po", True),
    ("l337", True),
    ("tesseract", True),
    ("r2d2", True),
    ("crusade", True),
    ("skills", False),
)
SSH_KEY = Path(".ssh/keys/vultr-del-vc2")
SSH_PROXY = Path(".ssh/del-vc2-proxy")


class ProvisionError(RuntimeError):
    """Raised when a token or an install step fails."""


def _run(command: list[str], env: dict[str, str], cwd: Path | None = None) -> None:
    result = subprocess.run(command, cwd=cwd, env=env, check=False)
    if result.returncode != 0:
        raise ProvisionError(f"command failed ({result.returncode}): {' '.join(command)}")


def _child_env() -> dict[str, str]:
    env = os.environ.copy()
    env.pop("GH_TOKEN", None)
    env.pop("GITHUB_TOKEN", None)
    env["GIT_TERMINAL_PROMPT"] = "0"
    return env


def login_github(token: str, env: dict[str, str]) -> None:
    if shutil.which("gh", path=env.get("PATH")) is None:
        raise ProvisionError("gh is not installed.")
    result = subprocess.run(
        ["gh", "auth", "login", "--with-token"],
        input=token,
        text=True,
        capture_output=True,
        env=env,
        check=False,
    )
    if result.returncode != 0:
        raise ProvisionError("GitHub rejected the root token.")
    setup = subprocess.run(
        ["gh", "auth", "setup-git"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    if setup.returncode != 0:
        raise ProvisionError("gh auth setup-git failed.")


def proxy_script(token: str, wstunnel: str) -> str:
    return (
        "#!/bin/sh\n"
        "exec env -u NO_COLOR "
        f"{shlex.quote(wstunnel)} client --log-lvl=off --tls-verify-certificate "
        "--connection-retry-max-backoff 15s -L stdio://127.0.0.1:22 "
        f"-P {shlex.quote(token)} wss://ssh.ryangerardwilson.com\n"
    )


def write_ssh(home: Path, token: str) -> None:
    wstunnel = shutil.which("wstunnel") or str(home / ".local/bin/wstunnel")
    proxy = home / SSH_PROXY
    proxy.parent.mkdir(parents=True, exist_ok=True)
    proxy.write_text(proxy_script(token, wstunnel), encoding="utf-8")
    proxy.chmod(0o700)
    if not (home / SSH_KEY).is_file():
        print(f"Nebula still needs the SSH key at {home / SSH_KEY}.")


def sync_checkout(home: Path, name: str, env: dict[str, str]) -> Path:
    dest = home / "OpenSource" / name
    url = f"{ROOT}/{name}.git"
    if (dest / ".git").exists():
        print(f"{name}: update")
        _run(["git", "-C", str(dest), "pull", "--ff-only"], env)
    else:
        print(f"{name}: clone")
        dest.parent.mkdir(parents=True, exist_ok=True)
        _run(["git", "clone", "--branch", "main", url, str(dest)], env)
    return dest


def install_checkout(name: str, dest: Path, env: dict[str, str]) -> None:
    script = dest / "install.sh"
    if not script.is_file():
        print(f"{name}: checkout")
        return
    print(f"{name}: install")
    _run(["bash", str(script), "from", str(dest)], env, cwd=dest)


def ask(prompt: str, reader=None) -> str:
    if reader is None:
        if not sys.stdin.isatty():
            raise ProvisionError("Run genesys in a terminal.")
        reader = getpass.getpass
    value = reader(prompt)
    if not value or not value.strip():
        raise ProvisionError(f"{prompt.strip()} is required.")
    return value.strip()


def run(home: Path, github_token: str | None = None, ssh_token: str | None = None, reader=None) -> None:
    github = github_token if github_token is not None else ask("Root GitHub token: ", reader)
    ssh = ssh_token if ssh_token is not None else ask("Nebula SSH token: ", reader)
    if not github.strip() or not ssh.strip():
        raise ProvisionError("Both tokens are required.")
    env = _child_env()
    login_github(github.strip(), env)
    write_ssh(home, ssh.strip())
    for name, _install in REPOS:
        dest = sync_checkout(home, name, env)
        install_checkout(name, dest, env)
