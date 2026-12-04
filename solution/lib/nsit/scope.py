from __future__ import annotations

import os
import re
import shlex
from pathlib import Path
from typing import List, Optional

from nsit import render, store

FILE_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
SHOWN = "rules_shown"
SEPARATORS = set(";|&()")


def glob_match(pattern: str, rel: str) -> bool:
    pattern = pattern.strip().removeprefix("./")
    if pattern.endswith("/"):
        pattern += "**"
    if not re.search(r"[*?]", pattern):
        return rel == pattern or rel.startswith(pattern + "/")
    if "/" not in pattern:
        rel = rel.rsplit("/", 1)[-1]
    parts = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
    regex = "".join(parts.get(part, re.escape(part)) for part in re.split(r"(\*\*/?|\*|\?)", pattern))
    return re.fullmatch(regex, rel) is not None


def regex_hit(pattern: str, text: str) -> bool:
    try:
        return re.search(pattern, text) is not None
    except re.error:
        return False


def rel_path(root: Path, cwd: Optional[str], path: str) -> Optional[str]:
    try:
        return Path(cwd or root, path).expanduser().resolve().relative_to(root).as_posix()
    except (ValueError, OSError, RuntimeError):
        return None


def _words(command: str) -> List[str]:
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    return list(lexer)


def subcommands(command: str) -> List[str]:
    try:
        words = _words(command)
    except ValueError:
        return [part.strip() for part in re.split(r"&&|\|\||[;|&()`]|\$\(", command) if part.strip()]
    parts: List[List[str]] = [[]]
    for word in words:
        if set(word) <= SEPARATORS:
            parts.append([])
        elif word != "$":
            parts[-1].append(word)
    return [" ".join(part) for part in parts if part]


def file_path(tool_input: dict) -> str:
    return tool_input.get("file_path") or tool_input.get("notebook_path") or ""


def describe(item: dict) -> str:
    why = f", why: {item['why']}" if item.get("why") else ""
    return f"{item['text']} ({item['who']}, {item['when']}{why})"


def deny_reason(item: dict) -> str:
    return f"never-say-it-twice: {describe(item)}. Re-run if it still applies."


def first_time(state: dict, item_id: str) -> bool:
    shown = state.setdefault(SHOWN, [])
    if item_id in shown:
        return False
    shown.append(item_id)
    return True


def _active(ctx) -> List[dict]:
    return [item for item in ctx.memory["items"] if item["status"] == "active"]


def _on_prompt(event: dict, ctx) -> Optional[dict]:
    prompt = event.get("prompt") or ""
    hits = []
    for item in _active(ctx):
        keywords = item["scope"].get("task", [])
        if any(re.search(rf"(?i)\b{re.escape(word)}\b", prompt) for word in keywords) and first_time(ctx.state, item["id"]):
            hits.append(item)
    if not hits:
        return None
    return {"additionalContext": "never-say-it-twice, applies to this task:\n" + "\n".join(f"- {describe(i)}" for i in hits)}


def _touched_paths(event: dict, root: Path) -> List[str]:
    tool_input = event.get("tool_input") or {}
    if event.get("tool_name") == "Bash":
        try:
            words = _words(tool_input.get("command") or "")
        except ValueError:
            words = (tool_input.get("command") or "").split()
    else:
        words = [file_path(tool_input)] if file_path(tool_input) else []
    return [rel for rel in (rel_path(root, event.get("cwd"), word) for word in words) if rel]


def _on_pre_tool(event: dict, ctx) -> Optional[dict]:
    tool = event.get("tool_name")
    if tool not in (*FILE_TOOLS, "Read", "Bash"):
        return None
    tool_input = event.get("tool_input") or {}
    command = tool_input.get("command") or ""
    new_file = tool == "Write" and not Path(event.get("cwd") or ctx.root, file_path(tool_input)).exists()
    lands_late = tool == "Bash" or new_file
    paths = _touched_paths(event, ctx.root)
    hits = []
    for item in _active(ctx):
        scope = item["scope"]
        if (item.get("enforce") and tool != "Read") or (item.get("target") == "rule_file" and not lands_late):
            continue
        by_command = tool == "Bash" and any(regex_hit(pattern, command) for pattern in scope.get("commands", []))
        by_path = any(glob_match(glob, rel) for glob in scope.get("paths", []) for rel in paths)
        if (by_command or by_path) and first_time(ctx.state, item["id"]):
            hits.append(item)
    if not hits:
        return None
    if lands_late:
        return {"permissionDecision": "deny", "permissionDecisionReason": "\n".join(deny_reason(i) for i in hits)}
    return {"additionalContext": "never-say-it-twice, applies here:\n" + "\n".join(f"- {describe(i)}" for i in hits)}


def _rule_globs(text: str) -> List[str]:
    if not text.startswith("---") or text.count("---") < 2:
        return []
    front = text.split("---", 2)[1]
    found = re.search(r"^paths:[ \t]*(.*)$((?:\n[ \t]+-.*)*)", front, re.M)
    if not found:
        return []
    raw = re.split(r"[,\n]", found.group(1).strip("[] ") + found.group(2))
    return [glob.strip(" \t-\"'") for glob in raw if glob.strip(" \t-\"'")]


def why(root: Path, path: str) -> int:
    rel = rel_path(root, os.getcwd(), path)
    if rel is None:
        print(f"nsit: {path} is outside {root}")
        return 1
    out = []
    rules_dir = root / ".claude" / "rules"
    for rule_file in sorted(rules_dir.rglob("*.md")) if rules_dir.is_dir() else ():
        text = rule_file.read_text()
        globs = _rule_globs(text)
        if globs and not any(glob_match(glob, rel) for glob in globs):
            continue
        body = text.split("---", 2)[2] if globs else text
        out.append(f"{rule_file.relative_to(root)} ({'paths: ' + ', '.join(globs) if globs else 'always loaded'})")
        out += [f"  {line}" for line in body.splitlines() if line.strip()][:8]
    claude_md = root / "CLAUDE.md"
    lines = claude_md.read_text().splitlines() if claude_md.exists() else []
    if render.START in lines and render.END in lines:
        out.append("CLAUDE.md (global, managed by nsit)")
        out += [f"  {line}" for line in lines[lines.index(render.START) + 1 : lines.index(render.END)]]
    for item in store.list(root):
        matcher = next((m for m in item.get("enforce") or [] if "Bash" not in m["tool"] and glob_match(m["match"], rel)), None)
        enforced = matcher is not None
        scoped = item["target"] == "store_only" and any(glob_match(glob, rel) for glob in item["scope"]["paths"])
        if enforced or scoped:
            guard = f", {matcher['level']} on {matcher['match']}, {item['violations']} violations" if enforced else ""
            out.append(f"store {item['id']} [{item['source']}{guard}]: {describe(item)}")
    print("\n".join(out) if out else f"no rules apply to {rel}")
    return 0


HANDLERS = {"UserPromptSubmit": _on_prompt, "PreToolUse": _on_pre_tool}
