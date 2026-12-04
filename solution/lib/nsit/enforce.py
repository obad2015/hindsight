from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Optional

from nsit import scope, store

PROHIBIT = re.compile(r"(?i)\b(?:never|don'?t|do not|no)\s+(?:hand[- ]?)?(?:edit|touch|modify|change|write)")
PATHLIKE = r"[\w.*?-]*(?:/[\w.*?-]*)+|[\w*?-]+\.[\w*?]+"


def suggest_matcher(text: str) -> Optional[dict]:
    verb = PROHIBIT.search(text)
    if not verb:
        return None
    found = re.search(rf"`({PATHLIKE})`", text) or re.search(rf"({PATHLIKE})", text[verb.end() :])
    if not found:
        return None
    return {"tool": "Edit", "match": found.group(1).rstrip("."), "level": "remind"}


def _hits(matcher: dict, root: Path, event: dict) -> bool:
    tool = event.get("tool_name")
    tool_input = event.get("tool_input") or {}
    wanted = set(matcher["tool"].split("|")) | ({*scope.FILE_TOOLS, "Bash"} if "any" in matcher["tool"] else set())
    if tool == "Bash" and "Bash" in wanted:
        return any(scope.regex_hit(matcher["match"], part) for part in scope.subcommands(tool_input.get("command") or ""))
    if tool in scope.FILE_TOOLS and wanted & set(scope.FILE_TOOLS) and scope.file_path(tool_input):
        rel = scope.rel_path(root, event.get("cwd"), scope.file_path(tool_input))
        return rel is not None and scope.glob_match(matcher["match"], rel)
    return False


def _on_pre_tool(event: dict, ctx) -> Optional[dict]:
    reasons, notes = [], []
    for item in ctx.memory["items"]:
        matched = [m for m in item.get("enforce") or [] if _hits(m, ctx.root, event)]
        if item["status"] != "active" or not matched:
            continue
        prior = item.get("violations", 0)
        store.update(ctx.root, item["id"], violations=prior + 1)
        if any(m["level"] == "block" for m in matched) or prior >= 2:
            count = f"{prior + 1} violation{'s' * (prior != 0)}"
            reasons.append(
                f"never-say-it-twice: {scope.describe(item)}. Do it the way the rule says instead. "
                f"(blocked by never-say-it-twice after {count}; `nsit relax {item['id']}` to lift)"
            )
        elif scope.first_time(ctx.state, item["id"]):
            reasons.append(scope.deny_reason(item))
        else:
            notes.append(f"never-say-it-twice: this breaks a rule: {scope.describe(item)}")
    if reasons:
        return {"permissionDecision": "deny", "permissionDecisionReason": "\n".join(reasons)}
    return {"additionalContext": "\n".join(notes)} if notes else None


def _claude_md_line(root: Path, rule: str) -> str:
    rule = rule.strip().removeprefix("- ").strip()
    claude_md = root / "CLAUDE.md"
    for line in claude_md.read_text().splitlines() if claude_md.exists() else ():
        text = line.strip().removeprefix("- ").strip()
        if text and rule.lower() in text.lower():
            return text
    return rule


def cli_enforce(root: Path, args) -> int:
    if "Bash" in args.tool or "any" in args.tool:
        try:
            re.compile(args.match)
        except re.error as error:
            print(f"nsit: --match is not a valid regex: {error}", file=sys.stderr)
            return 1
    matcher = {"tool": args.tool, "match": args.match, "level": args.level}
    with store.locked(root):
        if not args.item:
            rule = {"text": _claude_md_line(root, args.rule), "who": store.who(root), "kind": "rule", "source": "claude_md"}
            args.item = store.add(root, rule)["id"]
        item = next((i for i in store.list(root) if i["id"] == args.item), None)
        if item is None:
            print(f"nsit: no item {args.item}", file=sys.stderr)
            return 1
        kept = [m for m in item.get("enforce") or [] if (m["tool"], m["match"]) != (args.tool, args.match)]
        item = store.update(root, item["id"], enforce=[*kept, matcher], **({"why": args.why} if args.why else {}))
    covers = "Edit, Write, MultiEdit, NotebookEdit" if args.tool in ("Edit", "Write") else args.tool
    print(f"enforcing {item['id']} ({args.level}) on {covers} matching {args.match}: {item['text']}")
    return 0


def relax(root: Path, item_id: str) -> int:
    item = store.update(root, item_id, violations=0)
    if item is None:
        print(f"nsit: no item {item_id}", file=sys.stderr)
        return 1
    if item.get("enforce"):
        store.update(root, item_id, enforce=[{**matcher, "level": "remind"} for matcher in item["enforce"]])
    print(f"relaxed {item_id}: back to remind, violations reset")
    return 0


HANDLERS = {"PreToolUse": _on_pre_tool}
