from __future__ import annotations

import copy
import hashlib
import json
import math
import re
import shlex
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Dict, List, NamedTuple, Optional, Set, Tuple

from nsit import expiry, render, scope, stale, store

RETIRE_AFTER = 5
FRESH_DAYS = 2
MAX_LINES = 200
SUBJECT_SAME = 0.5
RETRACT = re.compile(r"(?i)\bnot\b|n't\b|\bno (?:longer|need)\b|\bnever\b|\bstop\b")
AFFIRM = re.compile(r"(?i)\b(?:use|run|prefer|instead|always|must|should|keep)\b")
LESSON = re.compile(r"Use `(.+)`, not `(.+)`$")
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

    def where(self) -> str:
        return f"{self.rel}:{self.number}" if self.number else self.rel


def _usage_path(root: Path) -> Path:
    return store.nsit_dir(root) / "usage.json"


def load_usage(root: Path) -> dict:
    return store.read_json(_usage_path(root), {"sessions": 0, "seen": {}})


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
    return " ".join(render.bare(text).lower().split()).rstrip(". ")


def _item_proposals(root: Path, active: List[dict]) -> List[Proposal]:
    found = []
    for item in active:
        path = root / item["file"] if item.get("file") and item.get("line") else None
        if path is not None and item["line"] not in render.read_lines(path):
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


def _rot_proposals(root: Path, everything: List[dict], active: List[dict]) -> List[Proposal]:
    found = []
    for item in active:
        until = item.get("until") or {}
        met = expiry.condition_met(root, copy.deepcopy(until), {}, item.get("when") or "") if until.get("type") else ""
        if met:
            found.append(Proposal("met", f"rule {item['id']} is still active but its condition is met ({met}): {item['text']}",
                                  f"nsit expire {item['id']}"))
    for lesson in active:
        words = LESSON.match(lesson["text"]) if lesson.get("kind") == "lesson" else None
        if words is None:
            continue
        good, bad = words.groups()
        scripts = [word for word in good.split() if "/" in word and re.search(r"\.(?:sh|py|[cm]?js|ts|rb)$", word) and not (root / word).exists()]
        dead = stale.command_problem(stale.Ref("", 0, good, root, True), root) if stale._command(good) else None
        if dead or scripts:
            found.append(Proposal("dead", f"lesson {lesson['id']} says use `{good}` but {dead or scripts[0] + ' is missing'}",
                                  f"nsit forget {lesson['id']}"))
        for item in active:
            regexes = [m["match"] for m in scope.guards(item) if m["tool"] == "Bash"]
            if any(scope.regex_hit(regex, part) for regex in regexes for part in scope.subcommands(good)):
                relearn = f"nsit forget {item['id']}, then nsit learn --bad {shlex.quote(bad)} --good {shlex.quote(good)}"
                narrow = f"narrow the guard: nsit enforce --item {item['id']} --tool Bash --regex '<regex that skips {good}>'"
                found.append(Proposal("guard", f"rule {item['id']} guards against the working command `{good}`: {item['text']}",
                                      relearn if item is lesson else narrow))
    by_id = {item["id"]: item for item in active}
    for old in everything:
        new = by_id.get(old.get("superseded_by") or "")
        if new is None or not RETRACT.search(new["text"]) or AFFIRM.search(new["text"]) or RETRACT.search(old["text"]):
            continue
        subjects = _subject(old["text"]), _subject(new["text"])
        if len(subjects[0] & subjects[1]) * 2 >= min(map(len, subjects)):
            found.append(Proposal("leftover", f"rule {new['id']} only takes back the rule it replaced ({old['text']}): "
                                  f"{new['text']}", f"nsit forget {new['id']}"))
    return found


def _bullets(root: Path) -> List[Line]:
    found = []
    for path in [root / "CLAUDE.md", *sorted((root / ".claude" / "rules").glob("*.md"))]:
        lines = render.read_lines(path)
        start = lines.index("---", 1) + 1 if lines[:1] == ["---"] and "---" in lines[1:] else 0
        rel = str(path.relative_to(root))
        for number, line in enumerate(lines[start:], start + 1):
            if render.BULLET.match(line):
                found.append(Line(rel, number, line, render.bare(line)))
    return found


def _subject(text: str) -> set:
    return store.tokens(store.NEGATION.sub(" ", text))


def _drop(line: Line, managed: Dict[tuple, str]) -> str:
    item_id = managed.get((line.rel, line.raw))
    return f"nsit forget {item_id}" if item_id else f"delete line {line.number} in {line.rel}"


def _jaccard(first: set, second: set) -> float:
    return len(first & second) / max(len(first | second), 1)


def _pairs(sets: List[set], threshold: float) -> Set[Tuple[int, int]]:
    count = Counter(token for tokens in sets for token in tokens)
    index: Dict[str, List[int]] = {}
    pairs = set()
    for number, tokens in enumerate(sets):
        rare = sorted(tokens, key=lambda token: (count[token], token))
        for token in rare[: len(rare) - math.ceil(threshold * len(rare)) + 1]:
            pairs.update((other, number) for other in index.get(token, []))
            index.setdefault(token, []).append(number)
    return pairs


def _lines(root: Path, items: List[dict]) -> List[Line]:
    stored = [Line(f"store item {item['id']}", 0, item["text"], item["text"]) for item in items if item.get("target") == "store_only"]
    return _bullets(root) + stored


def _line_proposals(root: Path, items: List[dict]) -> List[Proposal]:
    lines = _lines(root, items)
    managed = {(item.get("file"), item.get("line")): item["id"] for item in items}
    managed.update({(line.rel, line.raw): line.rel.rsplit(" ", 1)[-1] for line in lines if not line.number})
    words = [store.tokens(line.text) for line in lines]
    subjects = [_subject(line.text) for line in lines]
    polarities = [store.polarity(line.text) for line in lines]
    found = []
    for a, b in sorted(_pairs(words, store.JACCARD_SAME) | _pairs(subjects, SUBJECT_SAME)):
        first, second = lines[a], lines[b]
        if polarities[a] == polarities[b]:
            if _jaccard(words[a], words[b]) >= store.JACCARD_SAME:
                found.append(Proposal("duplicate", f"near-duplicate lines {first.where()} and {second.where()}: {second.text}",
                                      _drop(second, managed)))
        elif _jaccard(subjects[a], subjects[b]) >= SUBJECT_SAME:
            found.append(Proposal(
                "contradiction", f"contradicting lines {first.where()} and {second.where()}: '{first.text}' vs '{second.text}'",
                f"keep one: {_drop(first, managed)} or {_drop(second, managed)}",
            ))
    return found


def proposals(root: Path, usage: dict, pairwise: bool = True) -> List[Proposal]:
    everything = store.load(root)["items"]
    active = [item for item in everything if item["status"] == "active"]
    found = []
    for item in active:
        seen = usage["seen"].get(item["id"])
        idle = usage["sessions"] - seen if seen is not None else 0
        if _retirable(item, idle):
            found.append(Proposal("retire", f"no use in {idle} sessions: {item['text']}", f"nsit forget {item['id']}"))
    for item in everything:
        path = root / item["file"] if item["status"] != "active" and item.get("file") else None
        lines = render.read_lines(path) if path is not None else []
        if item.get("line") in lines:
            found.append(Proposal(
                "leftover", f"{item['status']} rule still in {item['file']}: {item['text']}",
                f"delete line {lines.index(item['line']) + 1} in {item['file']}",
            ))
    found += _item_proposals(root, active)
    found += _line_proposals(root, active) if pairwise else []
    found += _rot_proposals(root, everything, active)
    size = len(render.read_lines(root / "CLAUDE.md"))
    if size > MAX_LINES:
        found.append(Proposal(
            "size", f"CLAUDE.md has {size} lines, over {MAX_LINES}",
            "move path-specific lines to .claude/rules/ and delete the rest you no longer need",
        ))
    return found


def run(root: Path) -> int:
    found = proposals(root, load_usage(root))
    found += [Proposal("stale", line, "fix the line in place") for line in stale.scan(root, [], save=False)]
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
        live = [item for item in ctx.memory["items"] if item["status"] == "active"]
        usage["seen"] = {item["id"]: usage["seen"].get(item["id"], usage["sessions"]) for item in live}
        digest = hashlib.sha256(json.dumps(_lines(ctx.root, live)).encode()).hexdigest()
        if usage.get("lines_hash") != digest:
            found = _line_proposals(ctx.root, live)
            usage["lines_hash"], usage["line_nudges"] = digest, sum(proposal.kind in NUDGE_KINDS for proposal in found)
        count = sum(proposal.kind in NUDGE_KINDS for proposal in proposals(ctx.root, usage, pairwise=False)) + usage["line_nudges"]
        today = date.today().isoformat()
        nudge = bool(count) and usage.get("nudged") != today
        if nudge:
            usage["nudged"] = today
        store.write_json(_usage_path(ctx.root), usage)
    return {"additionalContext": f"never-say-it-twice: {count} cleanup proposals, run `nsit doctor`"} if nudge else None


HANDLERS = {"SessionStart": _session_start}
