from __future__ import annotations

import re
import subprocess
import time
from datetime import date
from pathlib import Path
from typing import List, Optional

from nsit import render, store

GIT_CACHE_S = 60
FILLER = {"branch", "merged", "merge", "landed", "lands", "done", "the", "until", "when", "after", "has", "been", "gets"}
NO_GIT = "git unavailable: end it with `nsit expire <id>`"


def date_warning(arg: str) -> Optional[str]:
    try:
        until = date.fromisoformat(arg.strip())
    except ValueError:
        return f"until date {arg!r} is not YYYY-MM-DD, so it never expires"
    return f"until date {arg} is already past, so it expires at the next session start" if until <= date.today() else None


def _git(root: Path, *args: str) -> Optional[str]:
    try:
        done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=2)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def _default_branch(root: Path) -> Optional[str]:
    head = (_git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD") or "").strip()
    if head:
        return head.split("/", 1)[-1]
    return next((name for name in ("main", "master") if _git(root, "rev-parse", "--verify", "-q", f"refs/heads/{name}")), None)


def _resolve_branch(branches: List[str], wanted: str) -> Optional[str]:
    if wanted in branches:
        return wanted
    words = [word for word in re.findall(r"[a-z0-9]+", wanted.lower()) if len(word) >= 3 and word not in FILLER]
    found = [name for name in branches if words and set(words) <= set(re.split(r"[^a-z0-9]+", name.lower()))]
    return found[0] if len(found) == 1 else None


def branch_status(root: Path, wanted: str, branch_only: bool, since: str) -> Optional[dict]:
    if _git(root, "rev-parse", "--git-dir") is None:
        return None
    default = _default_branch(root)
    if not default:
        return {}
    branches = (_git(root, "branch", "--format=%(refname:short)") or "").split()
    branch = _resolve_branch(branches, wanted)
    if branch and branch != default:
        merged = (_git(root, "branch", "--merged", default, "--format=%(refname:short)") or "").split()
        tip = (_git(root, "rev-parse", f"refs/heads/{branch}") or "").strip()
        mainline = (_git(root, "rev-list", "--first-parent", "-n", "2000", default) or "").split()
        return {"name": f"branch {branch}", "default": default, "tip": tip, "merged": branch in merged,
                "via_merge": tip not in mainline}
    words = [word for word in re.findall(r"[a-z0-9]+", wanted.lower()) if word not in FILLER]
    if branch is None and not branch_only and len(words) >= 2:
        found = (_git(root, "log", default, "-F", f"--grep={wanted}", f"--since={since}", "--oneline", "-n", "1") or "").strip()
        return {"name": wanted, "default": default, "tip": "", "merged": bool(found), "via_merge": True}
    return {}


def _cached_branch(root: Path, state: dict, wanted: str, since: str, branch_only: bool) -> Optional[dict]:
    cache = state.setdefault("git_cache", {})
    key = f"v2:{branch_only}:{wanted}"
    hit = cache.get(key)
    if hit and time.time() - hit[0] < GIT_CACHE_S:
        return hit[1]
    result = branch_status(root, wanted, branch_only, since)
    cache[key] = [time.time(), result]
    return result


def _branch_met(until: dict, status: Optional[dict]) -> Optional[str]:
    if status is None:
        return None
    if not status:
        return ""
    seen = until.setdefault("seen", {"tip": status["tip"], "open": not status["merged"]})
    moved = seen["open"] or status["via_merge"] or status["tip"] != seen["tip"]
    return f"{status['name']} merged into {status['default']}" if status["merged"] and moved else ""


def condition_met(root: Path, until: dict, state: dict, since: str = "") -> Optional[str]:
    kind, arg = until.get("type"), (until.get("arg") or "").strip()
    if kind == "date":
        try:
            return f"date {arg} reached" if date.today() >= date.fromisoformat(arg) else ""
        except ValueError:
            return ""
    if kind == "path_exists":
        return f"{arg} exists" if arg and (root / arg).exists() else ""
    if kind == "path_absent":
        return f"{arg} is gone" if arg and not (root / arg).exists() else ""
    if kind == "branch_merged":
        return _branch_met(until, _cached_branch(root, state, arg, since, False))
    return _branch_met(until, _cached_branch(root, state, arg, since, True)) or "" if kind == "manual" and arg else ""


def check(root: Path, items: List[dict], state: dict) -> List[str]:
    lines = []
    for item in items:
        until = item.get("until") or {}
        if item["status"] != "active" or not until.get("type"):
            continue
        before = dict(until)
        met = condition_met(root, until, state, item.get("when") or "")
        if met is None:
            until["note"] = NO_GIT
        if until != before:
            store.update(root, item["id"], until=until)
        if not met:
            continue
        item["status"] = "expired"
        store.update(root, item["id"], status="expired")
        render.remove(root, item)
        lines.append(f"never-say-it-twice expired: {item['text']} ({met})")
    return lines


def _on_session_start(event: dict, ctx) -> Optional[dict]:
    lines = check(ctx.root, ctx.memory["items"], ctx.state)
    return {"additionalContext": "\n".join(lines), "systemMessage": "\n".join(lines)} if lines else None


def _on_pre_tool(event: dict, ctx) -> Optional[dict]:
    lines = check(ctx.root, ctx.memory["items"], ctx.state)
    return {"additionalContext": "\n".join(lines)} if lines else None


HANDLERS = {"SessionStart": _on_session_start, "PreToolUse": _on_pre_tool}
