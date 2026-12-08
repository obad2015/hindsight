from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
from pathlib import Path
from typing import List, Optional

from nsit import capture, cli, failures, grammar

PROTOCOL = """never-say-it-twice keeps this project's decisions. It reads marker lines in your replies (own line, at line start, outside code fences) and stores them at the end of the turn; no command or tool call is involved, and the user sees what was kept.
- A decision, convention, preference, "from now on" rule, temporary hold, ownership or the reason behind a habit that the user states, also in passing mid-task, gets one line in the reply:
  Memory: <rule> | why: <their reason> | who: <name> | where: <path glob, or task:<word>> | until: <type> <arg> | replaces: <exact CLAUDE.md line>
  Only the rule is required; fields that do not apply are left out. `who` only when the user credits a named person (else the git user is the author).
  `where` scopes it to a folder or file type. `until` types: date YYYY-MM-DD, branch_merged <branch>, path_exists <path>, path_absent <path>, tag_exists <tag>, manual <condition>.
  `replaces` names the existing CLAUDE.md line it updates or contradicts, so nothing contradictory is appended.
- A command that failed, then a working one: `Lesson: use <working command>, not <failed command> | why: <cause>`.
- A correction of a repeated mistake: `Guard: <path glob or ^command regex> | rule: <the rule line>` blocks repeats.
- A kept temporary rule whose condition the user says is met: `Done: <id>`.
- Secrets: the setting name and what it is for, never its value.
- Questions, chit-chat and details of the current task only get no marker.
- `nsit list` and `nsit why <path>` show kept rules."""
MARKER = re.compile(r"^\s*(?:[-*>]\s+)?`?\**(Memory|Lesson|Guard|Done)\**:\**\s*(.+?)`?\s*$")
FIELD = re.compile(r"\s+\|\s+(?=(?:why|who|where|until|replaces|rule):)")
LESSON = re.compile(r"(?i)^use\s+(.+?),?\s+not\s+(.+)$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SEEN = "sayit_seen"
CONTINUED = "sayit_continued"
CORRECTED = "never-say-it-twice: the user corrected a repeated mistake. The reply carries `Guard: <path glob or ^command regex> | rule: <the rule line>` for the broken rule."
DONE_NUDGE = "never-say-it-twice: the user said something is done. If that meets the condition of a kept rule, the reply carries `Done: <id>`. Active temporary rules:\n"
FAILED = "never-say-it-twice: this command failed. Once the working way is known, the reply carries `Lesson: use <working command>, not <failed command> | why: <cause>`."


def _plain(value: str) -> str:
    return value.strip().strip("`").strip()


def markers(text: str) -> List[tuple]:
    found, fenced = [], False
    for line in text.splitlines():
        if re.match(r"\s*(?:```|~~~)", line):
            fenced = not fenced
        elif not fenced and (match := MARKER.match(line)):
            found.append((match.group(1), match.group(2)))
    return found


def turn_text(event: dict) -> tuple:
    texts, denied = [], False
    try:
        lines = Path(event.get("transcript_path") or "").read_text(errors="replace").splitlines()
    except OSError:
        lines = []
    for raw in reversed(lines):
        try:
            entry = json.loads(raw)
        except ValueError:
            continue
        content = (entry.get("message") or {}).get("content") if entry.get("type") in ("user", "assistant") else None
        blocks = [{"type": "text", "text": content}] if isinstance(content, str) else content or []
        if entry.get("type") == "user" and not entry.get("isMeta") and any(b.get("type") == "text" for b in blocks):
            break
        denied = denied or any(b.get("type") == "tool_result" and b.get("is_error") and "never-say-it-twice" in str(b.get("content"))
                               for b in blocks if isinstance(b, dict))
        if entry.get("type") == "assistant":
            texts[:0] = [b.get("text") or "" for b in blocks if b.get("type") == "text"]
    return "\n".join([*texts, event.get("last_assistant_message") or ""]), denied


def _until(value: str) -> List[str]:
    kind, _, arg = value.partition(" ")
    if kind in grammar.UNTIL_TYPES:
        return ["--until-type", kind, "--until-arg", _plain(arg)]
    return ["--until-type", "date" if DATE.match(value) else "manual", "--until-arg", _plain(value)]


def to_argv(kind: str, body: str) -> Optional[List[str]]:
    head, *rest = FIELD.split(body)
    fields = {key: _plain(value) for key, _, value in (part.partition(":") for part in rest)}
    if kind == "Done":
        return ["expire", _plain(head)] if re.fullmatch(r"\w+", _plain(head)) else None
    if kind == "Lesson":
        match = LESSON.match(_plain(head))
        return ["learn", "--good", _plain(match.group(1)), "--bad", _plain(match.group(2)),
                "--why", fields.get("why", "")] if match else None
    if kind == "Guard":
        target = _plain(head)
        if not target or not fields.get("rule"):
            return None
        pick = ["--tool", "Bash", "--regex", target] if target.startswith("^") else ["--tool", "Edit", "--glob", target]
        return ["enforce", "--rule", fields["rule"], *pick, "--level", "block"]
    argv = ["remember", "--text", _plain(head)]
    argv += ["--why", fields["why"]] if fields.get("why") else []
    argv += ["--who", fields["who"]] if fields.get("who") else []
    where = fields.get("where", "")
    if where.startswith("task:"):
        argv += ["--scope-task", *where[5:].replace(",", " ").split()]
    elif where:
        argv += ["--scope-paths", *(_plain(glob) for glob in re.split(r"[,\s]+", where) if glob)]
    argv += _until(fields["until"]) if fields.get("until") else []
    argv += ["--replace", fields["replaces"]] if fields.get("replaces") else []
    return argv


def run_cli(root: Path, argv: List[str]) -> tuple:
    out, err, cwd = io.StringIO(), io.StringIO(), os.getcwd()
    try:
        os.chdir(root)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(argv)
    except SystemExit as exit_:
        code = exit_.code or 2
    finally:
        os.chdir(cwd)
    return code, out.getvalue().strip(), err.getvalue().strip()


def banner(argv: List[str], code: int, out: str, err: str) -> str:
    if code:
        return f"never-say-it-twice did not keep `{argv[0]}` marker: {(err or out).splitlines()[-1] if (err or out) else 'invalid'}"
    first = out.splitlines()[0] if out else ""
    where = re.search(r" in (.+?)(?:: | \(store only\))", first)
    target = where.group(1) if where else ".claude/nsit/memory.json"
    if argv[0] == "remember":
        return f"never-say-it-twice kept: {argv[2]} -> {target}"
    if argv[0] == "learn":
        return f"never-say-it-twice learned: use `{argv[2]}`, not `{argv[4]}` -> {target}"
    return f"never-say-it-twice {first}"


def _stop(event: dict, ctx) -> Optional[dict]:
    seen = ctx.state.setdefault(SEEN, [])
    messages, ended = [], False
    text, denied = turn_text(event)
    for kind, body in markers(text):
        digest = hashlib.sha1(f"{kind}:{body}".encode()).hexdigest()[:16]
        if digest in seen:
            continue
        seen.append(digest)
        argv = to_argv(kind, body)
        if argv is None:
            messages.append(f"never-say-it-twice did not understand a {kind} marker")
            continue
        code, out, err = run_cli(ctx.root, argv)
        messages.append(banner(argv, code, out, err))
        ctx.state["learned"] = ctx.state.get("learned") or (kind == "Lesson" and not code)
        ended = ended or (kind == "Done" and not code)
    del seen[:-200]
    pair = ctx.state.get("pair")
    if pair and not ctx.state.get("learned"):
        argv = ["learn", "--good", pair["good"], "--bad", pair["bad"], "--why", pair.get("error") or ""]
        code, out, err = run_cli(ctx.root, argv)
        ctx.state["learned"] = True
        messages.append(banner(argv, code, out, err))
    result = {"systemMessage": "\n".join(messages)} if messages else {}
    if ended and denied and not ctx.state.get(CONTINUED) and not event.get("stop_hook_active"):
        ctx.state[CONTINUED] = True
        result.update(decision="block", reason="never-say-it-twice: that rule has ended; do the part of the user's "
                      "request it held back.")
    return result or None


def _session_start(event: dict, ctx) -> dict:
    items = capture._store_items(ctx)
    lines = [capture._item_line(item) for item in items[:capture.MAX_BRIEF_ITEMS]]
    listing = "\n".join(["Active temporary or task-scoped rules:", *lines]) if lines else "No temporary or task-scoped rules are active."
    return {"additionalContext": f"{PROTOCOL}\n{listing}"}


def _prompt(event: dict, ctx) -> Optional[dict]:
    capture._user_prompt_submit(event, ctx)
    every = capture.sentences_of(capture.CHITCHAT.sub(" ", event.get("prompt") or ""))
    nudges = [CORRECTED] * any(capture.CORRECTION.search(sentence) for sentence in every)
    if capture.done_sentence([s for s in every if not s.endswith("?")]):
        listing = [capture._item_line(item) for item in capture._store_items(ctx)[:capture.MAX_BRIEF_ITEMS]]
        nudges.append(DONE_NUDGE + ("\n".join(listing) or "(no temporary rules are kept)"))
    return {"additionalContext": "\n\n".join(nudges)} if nudges else None


def _failure(event: dict, ctx) -> Optional[dict]:
    out = failures._on_failure(event, ctx)
    return {**out, "additionalContext": FAILED} if out else None


def _post_tool(event: dict, ctx) -> Optional[dict]:
    outputs = [capture._post_tool_use(event, ctx) or {}, failures._on_success(event, ctx) or {}]
    out = {}
    for key in ("additionalContext", "systemMessage"):
        joined = "\n".join(part[key] for part in outputs if part.get(key))
        if joined:
            out[key] = FAILED if key == "additionalContext" else joined
    return out or None


HANDLERS = {
    "SessionStart": _session_start,
    "UserPromptSubmit": _prompt,
    "PreToolUse": capture._pre_tool_use,
    "PostToolUse": _post_tool,
    "PostToolUseFailure": _failure,
    "Stop": _stop,
}
