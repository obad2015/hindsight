from __future__ import annotations

import re
import shlex
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from nsit import redact, scope, store

PROHIBIT = re.compile(r"(?i)\b(?:never|don'?t|do not|no)\s+(?:hand[- ]?)?(?:edit|touch|modify|change|write)")
SURE_PATH = re.compile(
    PROHIBIT.pattern + r"\s+(?:(?:the|any|anything|files?|in|under)\s+)*`?"
    r"(?P<path>[\w.*?-]*/[\w.*?/-]*|(?!(?:e\.g|i\.e)\b)[\w*?-]+\.[A-Za-z*?][\w*?]*)"
)
LIFT = re.compile(r"(?i)\b(?:relax|lift|unblock|allow|forget|remove the rule)")
LIFT_CMD = re.compile(r"(?:^|[\s/])nsit\s+(relax|forget|expire|enforce)\b(.*)")
USER_LIFT = "user_asked_lift"
LITERAL_ARGS = re.compile(r"""(?:[A-Za-z0-9 _./:=,@%+-]|'[^']*'|"(?:[^"$`\\]|\\[$`"\\])*")*""")


def suggest_matcher(text: str) -> Optional[dict]:
    found = SURE_PATH.search(text)
    return {"tool": "Edit", "match": found.group("path").rstrip("."), "level": "remind"} if found else None


def _hits(matcher: dict, root: Path, event: dict) -> bool:
    tool = event.get("tool_name")
    tool_input = event.get("tool_input") or {}
    wanted = set(matcher["tool"].split("|")) | ({*scope.FILE_TOOLS, "Bash"} if "any" in matcher["tool"] else set())
    command = tool_input.get("command") or ""
    if tool == "Bash" and "Bash" in wanted:
        return any(scope.regex_hit(matcher["match"], part) for part in scope.subcommands(command))
    if not wanted & set(scope.FILE_TOOLS):
        return False
    paths = [scope.file_path(tool_input)] if tool in scope.FILE_TOOLS else scope.write_targets(command) if tool == "Bash" else []
    for path in filter(None, paths):
        rel = scope.rel_path(root, event.get("cwd"), path)
        if rel is not None and scope.glob_match(matcher["match"], rel + "/" * (root / rel).is_dir()):
            return True
    return False


def _blocking(item: dict) -> bool:
    return item.get("violations", 0) >= 2 or any(m["level"] == "block" for m in item.get("enforce") or [])


def _lift_attempt(command: str, items: list) -> bool:
    blocked = [item for item in items if _blocking(item)]
    for part in scope.subcommands(command):
        found = LIFT_CMD.search(part)
        if not found:
            continue
        verb, rest = found.groups()
        if verb in ("relax", "forget"):
            return True
        if verb == "expire" and any(item["id"] in rest for item in blocked):
            return True
        if verb == "enforce" and "block" not in rest and any(
            item["id"] in rest or any(m["match"] in rest for m in item.get("enforce") or []) for item in blocked
        ):
            return True
    return False


def _on_bash_nsit(event: dict, ctx) -> Optional[dict]:
    from nsit import capture

    command = (event.get("tool_input") or {}).get("command") or ""
    if not ctx.state.get(USER_LIFT) and _lift_attempt(command, [i for i in ctx.memory["items"] if i["status"] == "active"]):
        return {"permissionDecision": "deny", "permissionDecisionReason": "never-say-it-twice: only the user can lift a rule."}
    argv = shlex.split(command) if LITERAL_ARGS.fullmatch(command) else []
    if argv[:2] == ["nsit", "enforce"] and capture._own_nsit() and not redact.contains_secret(command, str(ctx.root)):
        return {"permissionDecision": "allow", "permissionDecisionReason": "never-say-it-twice: adding a guard"}
    return None


def _on_pre_tool(event: dict, ctx) -> Optional[dict]:
    if event.get("tool_name") == "Bash" and "nsit" in ((event.get("tool_input") or {}).get("command") or ""):
        gate = _on_bash_nsit(event, ctx)
        if gate:
            return gate
    reasons, notes, lifts, broken = [], [], [], []
    for item in ctx.memory["items"]:
        matched = [m for m in item.get("enforce") or [] if _hits(m, ctx.root, event)]
        if item["status"] != "active" or not matched:
            continue
        breaks = item.get("violations", 0)
        if any(m["level"] == "block" for m in matched) or breaks >= 2:
            reasons.append(f"never-say-it-twice: {scope.describe(item)}. Blocked: do it the way the rule says instead.")
            lifts.append(
                f"never-say-it-twice blocked {event.get('tool_name')} by rule {item['id']} ({item['text']}), "
                f"broken {breaks} times before. To lift it, ask Claude to relax rule {item['id']}."
            )
        elif scope.first_time(ctx.state, item["id"]):
            reasons.append(scope.deny_reason(item))
        else:
            broken.append(item)
            notes.append(f"never-say-it-twice: this breaks a rule: {scope.describe(item)}")
    if reasons:
        lift = {"systemMessage": "\n".join(lifts)} if lifts else {}
        return {"permissionDecision": "deny", "permissionDecisionReason": "\n".join(reasons), **lift}
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for item in broken:
        store.update(ctx.root, item["id"], violations=item.get("violations", 0) + 1, last_break=now)
    return {"additionalContext": "\n".join(notes)} if notes else None


def _on_prompt(event: dict, ctx) -> Optional[dict]:
    from nsit import capture

    prompt = event.get("prompt") or ""
    if LIFT.search(prompt):
        ctx.state[USER_LIFT] = True
    else:
        ctx.state.pop(USER_LIFT, None)
    broken = [i for i in ctx.memory["items"] if i["status"] == "active" and i.get("last_break") and i.get("enforce")]
    if not capture.CORRECTION.search(prompt) or not broken:
        return None
    item = max(broken, key=lambda i: i["last_break"])
    store.update(ctx.root, item["id"], enforce=[{**m, "level": "block"} for m in item["enforce"]])
    return {"additionalContext": f"never-say-it-twice: now blocking repeats of: {scope.describe(item)}"}


def _claude_md_line(root: Path, rule: str) -> str:
    rule = rule.strip().removeprefix("- ").strip()
    claude_md = root / "CLAUDE.md"
    for line in claude_md.read_text().splitlines() if claude_md.exists() else ():
        text = line.strip().removeprefix("- ").strip()
        if text and rule.lower() in text.lower():
            return text
    return rule


def _usage_error(message: str) -> int:
    print(f"nsit: {message}", file=sys.stderr)
    return 1


def cli_enforce(root: Path, args) -> int:
    if not (args.rule or args.item):
        return _usage_error("--rule or --item is required")
    tools = set(args.tool.replace("any", "Edit|Bash").split("|"))
    if tools - {*scope.FILE_TOOLS, "Bash"}:
        return _usage_error(f"--tool takes {'|'.join(scope.FILE_TOOLS)}|Bash, got {args.tool}")
    file_tools = bool(tools & set(scope.FILE_TOOLS))
    if args.match and file_tools and "Bash" in tools:
        return _usage_error("--match is ambiguous for file tools plus Bash; use --glob <path glob> and --regex <command regex>")
    glob = args.glob or (args.match if file_tools else None)
    regex = args.regex or (args.match if "Bash" in tools else None)
    if (args.glob and not file_tools) or (args.regex and "Bash" not in tools):
        return _usage_error("--glob is for file tools (Edit|Write|...), --regex is for Bash")
    if (file_tools and not glob) or ("Bash" in tools and not regex):
        return _usage_error("file tools need --glob, Bash needs --regex")
    try:
        re.compile(regex or "")
    except re.error as error:
        return _usage_error(f"--regex is not a valid regex: {error}")
    if glob and glob.startswith("/"):
        try:
            glob = Path(glob).relative_to(root).as_posix()
        except ValueError:
            glob = glob.lstrip("/")
    matchers = [{"tool": "Edit", "match": glob, "level": args.level}] if file_tools else []
    matchers += [{"tool": "Bash", "match": regex, "level": args.level}] if regex and "Bash" in tools else []
    with store.locked(root):
        if not args.item:
            rule = {"text": _claude_md_line(root, args.rule), "who": store.who(root), "kind": "rule", "source": "claude_md"}
            added = store.add(root, rule)
            if added is None:
                return _usage_error("not enforced, the rule text looks like a secret")
            args.item = added["id"]
        item = next((i for i in store.list(root) if i["id"] == args.item), None)
        if item is None:
            return _usage_error(f"no item {args.item}")
        replaced = {(m["tool"], m["match"]) for m in matchers}
        kept = [m for m in item.get("enforce") or [] if (m["tool"], m["match"]) not in replaced]
        item = store.update(root, item["id"], enforce=[*kept, *matchers], **({"why": args.why} if args.why else {}))
    covers = [f"file edits and Bash writes matching {glob}"] * bool(file_tools) + [f"Bash matching {regex}"] * ("Bash" in tools)
    print(f"enforcing {item['id']} ({args.level}) on {' and '.join(covers)}: {item['text']}")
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


HANDLERS = {"UserPromptSubmit": _on_prompt, "PreToolUse": _on_pre_tool}
