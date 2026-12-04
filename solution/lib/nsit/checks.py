from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import List, NamedTuple, Optional

from nsit import scope, store

ALLOW = "[nsit-allow]"
HOOK_NAME = "commit-msg"
NSIT_BIN = Path(__file__).resolve().parents[2] / "bin" / "nsit"


class Command(NamedTuple):
    where: str
    text: str


def _git(root: Path, *args: str) -> Optional[str]:
    try:
        done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def _changes(root: Path, message_file: Optional[str]) -> tuple:
    staged = (_git(root, "diff", "--cached", "--name-only") or "").splitlines()
    if message_file:
        lines = Path(message_file).read_text().splitlines()
        return staged, "\n".join(line for line in lines if not line.startswith("#"))
    if staged:
        return staged, ""
    head = _git(root, "diff-tree", "--no-commit-id", "--name-only", "-r", "--root", "HEAD") or ""
    return head.splitlines(), _git(root, "log", "-1", "--format=%B") or ""


def _commands(root: Path) -> List[Command]:
    found = []
    try:
        package = json.loads((root / "package.json").read_text())
    except (OSError, ValueError):
        package = {}
    scripts = package.get("scripts") if isinstance(package, dict) else None
    if isinstance(scripts, dict):
        found += [Command(f"package.json scripts.{name}", text) for name, text in scripts.items() if isinstance(text, str)]
    makefile = root / "Makefile"
    lines = makefile.read_text().splitlines() if makefile.is_file() else []
    found += [Command(f"Makefile:{number}", line.strip().lstrip("@-+")) for number, line in enumerate(lines, 1) if line.startswith("\t")]
    return found


def violations(root: Path, message_file: Optional[str]) -> List[str]:
    items = [item for item in store.list(root) if scope.guards(item)]
    in_git = _git(root, "rev-parse", "--git-dir") is not None
    files, message = _changes(root, message_file) if in_git else ([], "")
    allowed = ALLOW in message
    commands = _commands(root)
    found = []
    for item in items:
        rule = f"rule {item['id']}: {scope.describe(item)}"
        for matcher in scope.guards(item):
            if "Bash" in matcher["tool"]:
                found += [
                    f"{command.where} runs `{command.text}`, against {rule}"
                    for command in commands
                    if any(scope.regex_hit(matcher["match"], part) for part in scope.subcommands(command.text))
                ]
            elif not allowed:
                found += [f"{path} touches {matcher['match']}, against {rule}" for path in files if scope.glob_match(matcher["match"], path)]
    return found


def run(root: Path, message_file: Optional[str]) -> int:
    found = violations(root, message_file)
    for line in found:
        print(f"nsit check: {line}")
    if found:
        print(f"nsit check: {len(found)} violations; put {ALLOW} in the commit message to override a path guard")
        return 1
    print("nsit check: no violations")
    return 0


def install_hook(root: Path) -> int:
    hooks = _git(root, "rev-parse", "--git-path", "hooks")
    if hooks is None:
        print("nsit check: not a git repository, no hook installed")
        return 1
    path = root / hooks.strip() / HOOK_NAME
    if path.exists():
        print(f"nsit check: {path} already exists, left alone; add this line to it: \"{NSIT_BIN}\" check --message-file \"$1\"")
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'#!/bin/sh\nexec "{NSIT_BIN}" check --message-file "$1"\n')
    path.chmod(0o755)
    print(f"nsit check: installed {path}; every commit runs nsit check, {ALLOW} in the message overrides a path guard")
    return 0
