from __future__ import annotations

import os
import re
import shlex
from typing import List, Optional

from nsit import cli, redact, store

REMEMBER = (
    'nsit remember --text "<rule>" --why "<their reason>" [--scope-paths "<glob>"] '
    "[--until-type date|branch_merged|path_exists|path_absent|manual --until-arg \"<value>\"] "
    '[--replace "<exact conflicting line>"]'
)
STANDING = f"""never-say-it-twice keeps this project's decisions as memory through the `nsit` CLI (on PATH, pre-approved).
- When the user states a decision, convention, preference, a "from now on" rule or the reason behind a habit, it is recorded once with: {REMEMBER}
- A rule for one folder or file type takes --scope-paths and lands in .claude/rules/, not root CLAUDE.md. A temporary rule takes --until-type.
- When a CLAUDE.md line already says something this contradicts or updates, that exact line goes to --replace, so no contradiction is appended.
- Secret values never go into memory: only the variable name or where it lives.
- `nsit list` shows kept items; `nsit expire <id>` ends one whose condition is met."""
MAX_BRIEF_ITEMS = 8
SECRET_REASON = "this would store a secret in project memory; record only the variable name/location"
GUARDED_NAMES = ("CLAUDE.md", "CLAUDE.local.md")
GUARDED_DIRS = ("/.claude/rules/", "/.claude/nsit/")
WRITE_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
UNSAFE_SHELL = set(";&|<>\n")

CHITCHAT = re.compile(r"\b(?:never ?mind|don['’]?t worry|no worries|don['’]?t bother)\b", re.I)
CORRECTION = re.compile(r"\b(?:again|I told you|I said|we said|stop doing|how many times|keeps)\b", re.I)
DONE = re.compile(
    r"\b(?:merged|landed|shipped|is over|done with|no longer|finished|freeze (?:is |has been |was )?lifted)\b", re.I
)
DECISION = re.compile(
    r"\b(?:always|never|don['’]?t|do not|from now on|we use|instead of|prefer|prefers|switched to|moved to|"
    r"any ?more|only|because|the reason|remember|keep in mind|heads up|until|leave (?:\S+ ){1,4}?alone)\b",
    re.I,
)
BECAUSE = re.compile(r"\b(?:because|since|the reason (?:is|being))\b\s*(.+)", re.I)


def nsit_argv(command: str) -> Optional[List[str]]:
    quote = ""
    index = 0
    while index < len(command):
        char = command[index]
        if char == "\\" and quote != "'":
            index += 2
            continue
        if quote:
            if char == quote:
                quote = ""
            elif quote == '"' and (char == "`" or command.startswith("$(", index)):
                return None
        elif char in "'\"":
            quote = char
        elif char in UNSAFE_SHELL or char == "`" or command.startswith("$(", index):
            return None
        index += 1
    try:
        argv = shlex.split(command)
    except ValueError:
        return None
    return argv if len(argv) >= 2 and argv[0] == "nsit" else None


def _has_secret(text: str, ctx) -> bool:
    return redact.scrub(text, str(ctx.root)) != text


def _store_items(ctx) -> List[dict]:
    return [i for i in ctx.memory["items"] if i["status"] == "active" and i.get("target") == "store_only"]


def _item_line(item: dict) -> str:
    why = f": {item['why']}" if item.get("why") else ""
    until = item.get("until") or {}
    condition = f"; until {until['type']} {until.get('arg', '')}".rstrip() if until.get("type") else ""
    task = f"; task {', '.join(item['scope']['task'])}" if item["scope"].get("task") else ""
    pending = " (auto-captured, unconfirmed: nsit remember it or nsit forget it)" if item.get("kind") == "pending" else ""
    return f"- [{item['id']}] {item['text']}{why} ({item['who']}, {item['when']}{condition}{task}){pending}"


def _session_start(event: dict, ctx) -> dict:
    items = _store_items(ctx)
    if not items:
        return {"additionalContext": f"{STANDING}\nNo temporary or task-scoped rules are active."}
    lines = [_item_line(item) for item in items[:MAX_BRIEF_ITEMS]]
    more = [f"- ...{len(items) - MAX_BRIEF_ITEMS} more in `nsit list`"] if len(items) > MAX_BRIEF_ITEMS else []
    return {"additionalContext": "\n".join([STANDING, "Active temporary or task-scoped rules:", *lines, *more])}


def _first_hit(pattern: "re.Pattern[str]", sentences: List[str]) -> str:
    return next((sentence for sentence in sentences if pattern.search(sentence)), "")


def _user_prompt_submit(event: dict, ctx) -> Optional[dict]:
    variant = os.environ.get("NSIT_NUDGE", "v1")
    if variant == "v2":
        return None
    prompt = CHITCHAT.sub(" ", event.get("prompt") or "")
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", prompt) if s.strip() and not s.strip().endswith("?")]
    correction, done, decision = (_first_hit(p, sentences) for p in (CORRECTION, DONE, DECISION))
    nudges = []
    if correction:
        nudges.append(
            f'never-say-it-twice: the user is correcting a repeat ("{correction[:160]}"). The broken rule is a CLAUDE.md '
            "line or an `nsit list` item (if none exists, nsit remember it first); it gets enforced with: "
            "nsit enforce --rule \"<line>\" --tool Edit|Write|Bash --match '<glob or regex>' --level block"
        )
    elif decision:
        nudges.append(
            f'never-say-it-twice: the user said "{decision[:160]}". If that is a lasting decision, convention or '
            f"preference (not a one-off request), it is recorded before continuing with: {REMEMBER}"
        )
    if done:
        conditional = [_item_line(item) for item in _store_items(ctx)[:MAX_BRIEF_ITEMS]]
        listing = "\n".join(conditional) if conditional else "(no temporary rules are kept)"
        nudges.append(
            f'never-say-it-twice: the user said "{done[:160]}". If that meets the condition of a kept rule, it ends '
            f"with `nsit expire <id>`. Active temporary rules:\n{listing}"
        )
    if variant == "v3" and decision and not correction:
        because = BECAUSE.search(prompt)
        ctx.state["pending"] = {"text": decision[:160], "why": because.group(1)[:160] if because else ""}
    return {"additionalContext": "\n\n".join(nudges)} if nudges else None


def _pre_tool_use(event: dict, ctx) -> Optional[dict]:
    tool = event.get("tool_name")
    tool_input = event.get("tool_input") or {}
    deny = {"permissionDecision": "deny", "permissionDecisionReason": SECRET_REASON}
    if tool == "Bash":
        argv = nsit_argv(tool_input.get("command") or "")
        if argv is None:
            return None
        if argv[1] == "remember" and _has_secret(" ".join(argv), ctx):
            return deny
        return {"permissionDecision": "allow", "permissionDecisionReason": "never-say-it-twice memory CLI"}
    if tool not in WRITE_TOOLS:
        return None
    path = "/" + str(tool_input.get("file_path") or tool_input.get("notebook_path") or "").replace("\\", "/")
    if path.rsplit("/", 1)[-1] not in GUARDED_NAMES and not any(part in path for part in GUARDED_DIRS):
        return None
    edits = tool_input.get("edits") or [tool_input]
    content = "\n".join(str(edit.get(key) or "") for edit in edits for key in ("content", "new_string", "new_source"))
    return deny if _has_secret(content, ctx) else None


def _post_tool_use(event: dict, ctx) -> Optional[dict]:
    if event.get("tool_name") != "Bash":
        return None
    argv = nsit_argv((event.get("tool_input") or {}).get("command") or "")
    if argv is None:
        return None
    ctx.state.pop("pending", None)
    response = event.get("tool_response")
    stdout = response.get("stdout") or "" if isinstance(response, dict) else str(response or "")
    kept = re.search(r"remembered \w+ in (.+?)(?:: | \(store only\))", stdout)
    if argv[1] != "remember" or not kept:
        return None
    try:
        args = cli._parser().parse_args(argv[1:])
    except SystemExit:
        return None
    return {"systemMessage": f"never-say-it-twice kept: {args.text} -> {kept.group(1)}"}


def _stop(event: dict, ctx) -> None:
    pending = ctx.state.pop("pending", None)
    if pending:
        store.add(ctx.root, {**pending, "who": ctx.who, "kind": "pending", "source": "heuristic", "session": ctx.session_id})


HANDLERS = {
    "SessionStart": _session_start,
    "UserPromptSubmit": _user_prompt_submit,
    "PreToolUse": _pre_tool_use,
    "PostToolUse": _post_tool_use,
    "Stop": _stop,
}
