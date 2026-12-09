from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
from pathlib import Path
from typing import List, Optional, Tuple

from nsit import capture, cli, enforce, failures, grammar, redact, render, store

PROTOCOL = """never-say-it-twice keeps this project's decisions. It reads marker lines in your replies (own line, at line start, outside code fences) and stores them at the end of the turn; no command or tool call is involved, and the user sees what was kept.
- A decision, convention, preference, "from now on" rule, temporary hold, ownership or the reason behind a habit that the user states, also in passing mid-task, gets one line in the reply:
  Memory: <rule> | why: <their reason> | who: <name> | where: <path glob, or task:<word>> | until: <type> <arg> | replaces: <exact CLAUDE.md line>
  Only the rule is required; fields that do not apply are left out. `who` only when the user credits a named person (else the git user is the author).
  `where` scopes it to a folder or file type, or `task:<word>` only for a step of a named recurring task (changelogs, deploys), shown only when that task comes up; never for facts or settings (ports, URLs, hosts), which get no `where`. `until` types: date YYYY-MM-DD, branch_merged <branch>, path_exists <path>, path_absent <path>, tag_exists <tag>, manual <condition>.
  `replaces` names the existing CLAUDE.md line it updates or contradicts, so nothing contradictory is appended.
- A command that failed, then a working one: `Lesson: use <working command>, not <failed command> | why: <cause>`.
- A correction of a repeated mistake: `Guard: <path glob or ^command regex> | rule: <the rule line>` blocks repeats.
- A kept temporary rule whose condition the user says is met: `Done: <id>`.
- Secrets: the setting name and what it is for, never its value.
- Questions, chit-chat and details of the current task only get no marker.
- The user can run `nsit list` and `nsit why <path>` to see kept rules."""
MARKER = re.compile(r"^ {0,3}(?:[-*]\s+)?\**(Memory|Lesson|Guard|Done)\**:\**\s*(.+?)\s*$")
FIELD = re.compile(r"\s+\|\s+(?=(?:why|who|where|until|replaces|rule):)")
LESSON = re.compile(r"(?i)^use\s+(`[^`]+`|.+?(?=,\s+not\s)|.+?),?\s+not\s+(.+)$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SEEN = "marker_seen"
CONTINUED = "marker_continued"


def _plain(value: str) -> str:
    value = value.strip()
    wrapped = len(value) > 1 and value[0] == value[-1] == "`" and "`" not in value[1:-1]
    return value[1:-1].strip() if wrapped else value


def markers(text: str) -> List[Tuple[str, str]]:
    found, fenced, pre = [], False, False
    for line in text.splitlines():
        if re.match(r"\s*(?:```|~~~)", line):
            fenced = not fenced
        elif not fenced and (pre or re.search(r"(?i)<pre\b", line)):
            pre = not re.search(r"(?i)</pre>", line)
        elif not fenced and (match := MARKER.match(line)):
            found.append((match.group(1), match.group(2)))
    return found


def turn_text(event: dict) -> Tuple[List[str], bool]:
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
    return [*texts, event.get("last_assistant_message") or ""], denied


def _until(value: str) -> List[str]:
    kind, _, arg = value.partition(" ")
    if kind in grammar.UNTIL_TYPES:
        return ["--until-type", kind, "--until-arg", _plain(arg)]
    return ["--until-type", "date" if DATE.match(value) else "manual", "--until-arg", _plain(value)]


def to_argv(kind: str, body: str) -> Optional[List[str]]:
    head, *rest = FIELD.split(body)
    fields = {key: _plain(value) for key, _, value in (part.partition(":") for part in rest)}
    replace = ["--replace", fields["replaces"]] if fields.get("replaces") else []
    if kind == "Done":
        return ["expire", _plain(head)] if re.fullmatch(r"\w+", _plain(head)) else None
    if kind == "Lesson":
        match = LESSON.match(_plain(head))
        return ["learn", "--good", _plain(match.group(1)), "--bad", _plain(match.group(2)),
                "--why", fields.get("why", ""), *replace] if match else None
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
        argv += ["--scope-paths", *(_plain(glob) for glob in re.split(r"(?:,|\s)+(?![^{]*})", where) if glob)]
    argv += _until(fields["until"]) if fields.get("until") else []
    return argv + replace


def run_cli(root: Path, argv: List[str]) -> Tuple[int, str, str]:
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
    where = re.search(r"^(?:remembered|learned) \w+ in (.+?)(?:: | \(store only\))", out, re.M)
    target = where.group(1) if where else ".claude/nsit/memory.json"
    if argv[0] == "remember":
        return f"never-say-it-twice kept: {argv[2]} -> {target}"
    if argv[0] == "learn":
        return f"never-say-it-twice learned: use `{argv[2]}`, not `{argv[4]}` -> {target}"
    return f"never-say-it-twice {first}"


def _held(argv: List[str], ctx) -> Optional[str]:
    if argv[0] != "expire" and "--replace" not in argv:
        return None
    blocking = [item for item in store.active(ctx.root) if enforce._blocking(item)]
    if argv[0] == "expire":
        said = {*ctx.state.get(enforce.USER_DONE, []), *ctx.state.get(capture.CREATED, [])}
        return argv[1] if argv[1] not in said or any(item["id"] == argv[1] for item in blocking) else None
    try:
        found = render.find(ctx.root, argv[argv.index("--replace") + 1])
    except LookupError:
        return None
    line = (found.path.relative_to(ctx.root).as_posix(), found.line)
    asked = ctx.state.get(enforce.USER_LIFT) or {}
    return next((item["id"] for item in blocking
                 if (item.get("file"), item.get("line")) == line and not asked.get(item["id"])), None)


def _stop(event: dict, ctx) -> Optional[dict]:
    seen = ctx.state.setdefault(SEEN, [])
    messages, ended = [], False
    texts, denied = turn_text(event)
    for kind, body in dict.fromkeys(found for text in texts for found in markers(text)):
        digest = hashlib.sha1(f"{kind}:{body}".encode()).hexdigest()[:16]
        if digest in seen:
            continue
        if redact.looks_like_credential(body) or redact.contains_secret(body, str(ctx.root)):
            messages.append(f"never-say-it-twice did not keep a {kind} marker: {redact.CREDENTIAL_REASON}")
            continue
        argv = to_argv(kind, body)
        if argv is None:
            messages.append(f"never-say-it-twice did not understand a {kind} marker")
            continue
        held = _held(argv, ctx)
        if held:
            messages.append(f"never-say-it-twice: only the user can end rule {held}")
            continue
        seen.append(digest)
        code, out, err = run_cli(ctx.root, argv)
        messages.append(banner(argv, code, out, err))
        kept = re.search(r"^remembered (\w+) in ", out, re.M)
        if kept and not code:
            ctx.state.setdefault(capture.CREATED, []).append(kept.group(1))
        ctx.state["learned"] = ctx.state.get("learned") or (kind == "Lesson" and not code)
        ended = ended or (kind == "Done" and not code)
    del seen[:-200]
    pair = ctx.state.get("pair")
    if pair and not ctx.state.get("learned"):
        known = any(item["text"] == f"Use `{pair['good']}`, not `{pair['bad']}`" for item in store.active(ctx.root))
        argv = ["learn", "--good", pair["good"], "--bad", pair["bad"], "--why", "" if known else pair.get("error") or ""]
        code, out, err = run_cli(ctx.root, argv)
        ctx.state["learned"] = True
        messages.append(banner(argv, code, out, err))
    kept = ctx.state.setdefault("failures_kept", [])
    for failure in [] if ctx.state.get("learned") or pair else ctx.state.get("failures", []):
        if failure.get("keep") and failure["cmd"] not in kept and failures.keep_failure(ctx.root, failure):
            kept.append(failure["cmd"])
            messages.append(f"never-say-it-twice kept: `{failure['cmd']}` failed with no working command yet; "
                            "the cause is shown before it runs again")
    result = {"systemMessage": "\n".join(messages)} if messages else {}
    if ended and denied and not ctx.state.get(CONTINUED) and not event.get("stop_hook_active"):
        ctx.state[CONTINUED] = True
        result.update(decision="block", reason="never-say-it-twice: that rule has ended; do the part of the user's "
                      "request it held back.")
    return result or None


def _session_start(event: dict, ctx) -> dict:
    items = capture._store_items(ctx)
    lines = [capture._item_line(item) for item in items[:capture.MAX_BRIEF_ITEMS]]
    more = [f"- ...{len(items) - capture.MAX_BRIEF_ITEMS} more in `nsit list`"] if len(items) > capture.MAX_BRIEF_ITEMS else []
    listing = "\n".join(["Active temporary rules:", *lines, *more]) if lines else "No temporary rules are active."
    return {"additionalContext": f"{PROTOCOL}\n{listing}"}


HANDLERS = {"SessionStart": _session_start, "Stop": _stop}
