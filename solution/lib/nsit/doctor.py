from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional

from nsit import render, scope, store

RETIRE_AFTER = 5
FRESH_DAYS = 2
MAX_LINES = 200
SUBJECT_SAME = 0.5
NUDGE_KINDS = ("retire", "duplicate", "orphan")


class Proposal(NamedTuple):
    kind: str
    text: str
    command: str


class Line(NamedTuple):
    rel: str
    number: int
    raw: str
    text: str


def _usage_path(root: Path) -> Path:
    return store.nsit_dir(root) / "usage.json"


def load_usage(root: Path) -> dict:
    return store._read_json(_usage_path(root), {"sessions": 0, "seen": {}})


def _used(item: dict) -> bool:
    return any(item.get(key) for key in ("hits", "violations", "last_break", "last_attempt", "last_used"))


def _retirable(item: dict, idle: int) -> bool:
    try:
        fresh = (date.today() - date.fromisoformat(item.get("when") or "")).days < FRESH_DAYS
    except ValueError:
        fresh = False
    loaded = item.get("target") in ("claude_md", "rule_file") and not scope.guards(item)
    hand_written = item.get("source") == "claude_md"
    return idle >= RETIRE_AFTER and not (_used(item) or item.get("until") or fresh or loaded or hand_written)


def _norm(text: str) -> str:
    return " ".join(re.sub(r"\([^()]*, \d{4}-\d\d-\d\d\)", " ", text.lower()).split()).rstrip(". ")


def _item_proposals(root: Path, active: List[dict]) -> List[Proposal]:
    found = []
    for item in active:
        path = root / item["file"] if item.get("file") and item.get("line") else None
        if path is not None and item["line"] not in (path.read_text().splitlines() if path.is_file() else []):
            found.append(Proposal("orphan", f"rule {item['id']} is still active but its line is gone from {item['file']}: "
                                  f"{item['text']}", f"nsit forget {item['id']}"))
    for index, first in enumerate(active):
        for second in active[index + 1:]:
            texts = _norm(first["text"]), _norm(second["text"])
            if texts[0] == texts[1] or texts[0].startswith(texts[1] + ":") or texts[1].startswith(texts[0] + ":"):
                keep, drop = (second, first) if scope.guards(second) and not scope.guards(first) else (first, second)
                found.append(Proposal("duplicate", f"rule {drop['id']} duplicates {keep['id']}: {drop['text']}",
                                      f"nsit forget {drop['id']}"))
    return found


def _bullets(root: Path) -> List[Line]:
    found = []
    for path in [root / "CLAUDE.md", *sorted((root / ".claude" / "rules").glob("*.md"))]:
        lines = path.read_text().splitlines() if path.is_file() else []
        start = lines.index("---", 1) + 1 if lines[:1] == ["---"] and "---" in lines[1:] else 0
        rel = str(path.relative_to(root))
        for number, line in enumerate(lines[start:], start + 1):
            if render.BULLET.match(line):
                found.append(Line(rel, number, line, render.MANAGED_SUFFIX.sub("", render.BULLET.sub("", line).strip())))
    return found


def _subject(text: str) -> set:
    return store._tokens(store.NEGATION.sub(" ", text))


def _drop(line: Line, managed: Dict[tuple, str]) -> str:
    item_id = managed.get((line.rel, line.raw))
    return f"nsit forget {item_id}" if item_id else f"delete line {line.number} in {line.rel}"


def _line_proposals(root: Path, items: List[dict]) -> List[Proposal]:
    managed = {(item.get("file"), item.get("line")): item["id"] for item in items}
    lines = _bullets(root)
    found = []
    for index, first in enumerate(lines):
        for second in lines[index + 1:]:
            where = f"{first.rel}:{first.number} and {second.rel}:{second.number}"
            if store._polarity(first.text) == store._polarity(second.text):
                if store._similar(first.text, second.text):
                    found.append(Proposal("duplicate", f"near-duplicate lines {where}: {second.text}", _drop(second, managed)))
                continue
            subjects = _subject(first.text), _subject(second.text)
            if len(subjects[0] & subjects[1]) / max(len(subjects[0] | subjects[1]), 1) >= SUBJECT_SAME:
                found.append(Proposal(
                    "contradiction", f"contradicting lines {where}: '{first.text}' vs '{second.text}'",
                    f"keep one: {_drop(first, managed)} or {_drop(second, managed)}",
                ))
    return found


def proposals(root: Path, usage: dict) -> List[Proposal]:
    everything = store.list(root, None)
    active = [item for item in everything if item["status"] == "active"]
    found = []
    for item in active:
        seen = usage["seen"].get(item["id"])
        idle = usage["sessions"] - seen if seen is not None else 0
        if _retirable(item, idle):
            found.append(Proposal("retire", f"no use in {idle} sessions: {item['text']}", f"nsit forget {item['id']}"))
    for item in everything:
        path = root / item["file"] if item["status"] != "active" and item.get("file") else None
        lines = path.read_text().splitlines() if path is not None and path.is_file() else []
        if item.get("line") in lines:
            found.append(Proposal(
                "leftover", f"{item['status']} rule still in {item['file']}: {item['text']}",
                f"delete line {lines.index(item['line']) + 1} in {item['file']}",
            ))
    found += _item_proposals(root, active)
    found += _line_proposals(root, active)
    claude_md = root / "CLAUDE.md"
    size = len(claude_md.read_text().splitlines()) if claude_md.is_file() else 0
    if size > MAX_LINES:
        found.append(Proposal(
            "size", f"CLAUDE.md has {size} lines, over {MAX_LINES}",
            "move path-specific lines to .claude/rules/ and delete the rest you no longer need",
        ))
    return found


def run(root: Path) -> int:
    found = proposals(root, load_usage(root))
    if not found:
        print("nsit doctor: nothing to clean up")
        return 0
    for number, proposal in enumerate(found, 1):
        print(f"{number}. [{proposal.kind}] {proposal.text}\n   apply: {proposal.command}")
    print("nothing was changed; apply the ones you agree with")
    return 0


def _session_start(event: dict, ctx) -> Optional[dict]:
    with store.locked(ctx.root):
        usage = load_usage(ctx.root)
        if usage.get("last_session") != ctx.session_id:
            usage["sessions"] += 1
            usage["last_session"] = ctx.session_id
        active = [item["id"] for item in ctx.memory["items"] if item["status"] == "active"]
        usage["seen"] = {item_id: usage["seen"].get(item_id, usage["sessions"]) for item_id in active}
        count = sum(proposal.kind in NUDGE_KINDS for proposal in proposals(ctx.root, usage))
        today = date.today().isoformat()
        nudge = bool(count) and usage.get("nudged") != today
        if nudge:
            usage["nudged"] = today
        store._write_json(_usage_path(ctx.root), usage)
    return {"additionalContext": f"never-say-it-twice: {count} cleanup proposals, run `nsit doctor`"} if nudge else None


HANDLERS = {"SessionStart": _session_start}
