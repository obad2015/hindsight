from __future__ import annotations

import json
from pathlib import Path
from typing import List, NamedTuple, Optional

from nsit import render, scope, store

ALLOW = "[nsit-allow]"
HOOK_NAME = "commit-msg"


class Command(NamedTuple):
    where: str
    text: str


def _changes(root: Path, message_file: Optional[str]) -> tuple:
    staged = (store.git(root, "-c", "core.quotepath=off", "diff", "--cached", "--name-only", timeout=10) or "").splitlines()
    if message_file:
        lines = Path(message_file).read_text().splitlines()
        return staged, "\n".join(line for line in lines if not line.startswith("#"))
    if staged:
        return staged, ""
    head = store.git(root, "-c", "core.quotepath=off", "diff-tree", "--no-commit-id", "--name-only", "-r", "--root", "HEAD", timeout=10) or ""
    return head.splitlines(), store.git(root, "log", "-1", "--format=%B", timeout=10) or ""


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
    items = [item for item in store.active(root) if scope.guards(item)]
    in_git = store.git(root, "rev-parse", "--git-dir", timeout=10) is not None
    files, message = _changes(root, message_file) if in_git else ([], "")
    allowed = ALLOW in message
    commands = _commands(root)
    found = []
    for item in items:
        rule = f"rule {item['id']}: {render.describe(item)}"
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
    hooks = store.git(root, "rev-parse", "--git-path", "hooks", timeout=10)
    if hooks is None:
        print("nsit check: not a git repository, no hook installed")
        return 1
    path = root / hooks.strip() / HOOK_NAME
    if path.exists():
        print(f"nsit check: {path} already exists, left alone; add this line to it: nsit check --message-file \"$1\"")
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('#!/bin/sh\ncommand -v nsit >/dev/null 2>&1 || exit 0\nexec nsit check --message-file "$1"\n')
    path.chmod(0o755)
    print(f"nsit check: installed {path}; every commit runs nsit check, {ALLOW} in the message overrides a path guard")
    return 0
