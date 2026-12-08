from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import shlex
import shutil
from pathlib import Path
from typing import List, Optional

from nsit import grammar, redact, render, scope, store

MAX_BRIEF_ITEMS = 8
SECRET_REASON = "this would store a secret in project memory; record only the variable name/location"
GUARDED_NAMES = ("claude.md", "claude.local.md", "agents.md")
GUARDED_DIRS = ("/.claude/rules/", "/.claude/nsit/")
AUTO_ALLOW = ("remember", "list", "why", "learn", "doctor")
PLAIN_ARG = re.compile(r"""(?:[A-Za-z0-9 _./:=,@%+-]|'[^']*'|"[^"$`\\]*"|\\')*""")
PIPE_FILTER = re.compile(r"\s*\|\s*(?:head|tail|wc)(?:\s+(?:-n\s*\d+|-\d+|-[lwc]))*\s*$")
CREATED = "rules_created"
PROMPT_NAMES = "prompt_names"
NAME_SALT = "name_salt"
NAME_PROMPTS = 5
NAME = re.compile(r"\b[A-Z][a-z]+\b")
STARTERS = {"the", "we", "you", "it", "this", "that", "please", "use", "never", "always", "don", "do", "make", "let", "our",
            "my", "from", "for", "in", "on", "if", "when", "and", "but", "so", "also", "add", "fix", "run", "keep", "no",
            "ok", "hey", "now", "then", "what", "why", "how", "can", "should", "just", "after", "before", "once"}
OWN_NSIT = Path(__file__).resolve().parents[2] / "bin" / "nsit"

CHITCHAT = re.compile(r"\b(?:never ?mind|don['’]?t worry|no worries|don['’]?t bother)\b", re.I)
CORRECTION = re.compile(
    r"\b(?:I(?:['’]?ve)? told you|told you (?:already|before|twice|so)|I (?:already )?said|we said|how many times|"
    r"again,? (?:I|we) (?:said|told)|slip through again|(?:this|it) keeps happening|not again|"
    r"for the (?:second|third|fourth|fifth|nth|\d+(?:st|nd|rd|th)) time|"
    r"(?:keeps?|stop) (?:doing|using|adding|putting|ignoring|forgetting)|"
    r"you (?:did|used|added|broke|edited|changed|touched|ignored)\b.*\bagain)\b",
    re.I,
)
DONE = re.compile(
    r"\b(?:merged|landed|shipped|tagged|is over|done with|no longer|finished|signed off|approved|went live|is live|is done|rolled out|completed|green light|freeze (?:is |has been |was )?lifted)\b", re.I
)
CONDITION_CLAUSE = re.compile(r"\b(?:until|till|unless|once)\b.*", re.I)


def nsit_argv(command: str) -> Optional[List[str]]:
    command = PIPE_FILTER.sub("", command, count=1)
    if not PLAIN_ARG.fullmatch(command):
        return None
    try:
        argv = shlex.split(command)
    except ValueError:
        return None
    return argv if len(argv) >= 2 and argv[0] == "nsit" else None


def _store_items(ctx) -> List[dict]:
    return [i for i in ctx.memory["items"]
            if i["status"] == "active" and i.get("target") == "store_only" and not i["scope"].get("task")]


def _item_line(item: dict) -> str:
    return f"- [{item['id']}] {render.describe(item)}"


def sentences_of(prompt: str) -> List[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", prompt) if s.strip()]


def done_sentence(sentences: List[str]) -> str:
    return next((s for s in sentences if not s.endswith("?") and DONE.search(CONDITION_CLAUSE.sub("", s))), "")


def name_hash(salt: str, word: str) -> str:
    return hmac.new(salt.encode(), word.lower().encode(), hashlib.sha256).hexdigest()[:16]


def own_nsit() -> bool:
    # hook PATH lacks plugin bin/; reject only a shadowing nsit
    found = shutil.which("nsit")
    return found is None or Path(found).resolve() == OWN_NSIT


def _user_prompt_submit(event: dict, ctx) -> Optional[dict]:
    salt = ctx.state.setdefault(NAME_SALT, secrets.token_hex(8))
    names = {name_hash(salt, m.group()) for sentence in sentences_of(event.get("prompt") or "") for m in NAME.finditer(sentence)
             if not (m.start() == 0 and m.group().lower() in STARTERS)}
    ctx.state[PROMPT_NAMES] = [*ctx.state.get(PROMPT_NAMES, [])[1 - NAME_PROMPTS:], sorted(names)]
    prompt = CHITCHAT.sub(" ", event.get("prompt") or "")
    every = sentences_of(prompt)
    correction = next((sentence for sentence in every if CORRECTION.search(sentence)), "")
    done = done_sentence([s for s in every if not s.endswith("?")])
    nudges = []
    if correction:
        nudges.append(
            "never-say-it-twice: if the user's prompt corrects a repeated mistake, the reply carries "
            "`Guard: <path glob or ^command regex> | rule: <the broken rule line>` (no rule kept yet: a `Memory:` line first)."
        )
    if done:
        conditional = [_item_line(item) for item in _store_items(ctx)[:MAX_BRIEF_ITEMS]]
        listing = "\n".join(conditional) if conditional else "(no temporary rules are kept)"
        nudges.append(
            "never-say-it-twice: the user said something is done. If that meets the condition of a kept rule, "
            f"the reply carries `Done: <id>`. Active temporary rules:\n{listing}"
        )
    return {"additionalContext": "\n\n".join(nudges)} if nudges else None


def _guarded(raw: str, event: dict, ctx) -> bool:
    path = os.path.realpath(os.path.join(event.get("cwd") or ctx.root, raw)).replace("\\", "/").lower()
    return path.rsplit("/", 1)[-1] in GUARDED_NAMES or any(part in path for part in GUARDED_DIRS)


def _pre_tool_use(event: dict, ctx) -> Optional[dict]:
    tool = event.get("tool_name")
    tool_input = event.get("tool_input") or {}
    deny = {"permissionDecision": "deny", "permissionDecisionReason": SECRET_REASON}
    if tool == "Bash":
        command = tool_input.get("command") or ""
        if any(_guarded(target, event, ctx) for target in scope.write_targets(command)) and redact.contains_secret(command, str(ctx.root)):
            return deny
        plain = PIPE_FILTER.sub("", command, count=1)
        argv = nsit_argv(command)
        if argv is None or not (argv[1] in AUTO_ALLOW or scope.read_only(plain)) or not own_nsit():
            return None
        if argv[1] in ("remember", "learn") and redact.looks_like_credential(command):
            return {"permissionDecision": "deny", "permissionDecisionReason": redact.CREDENTIAL_REASON}
        if redact.contains_secret(command, str(ctx.root)):
            return deny
        return {"permissionDecision": "allow", "permissionDecisionReason": "never-say-it-twice memory CLI"}
    if tool not in scope.FILE_TOOLS or not _guarded(str(scope.file_path(tool_input)), event, ctx):
        return None
    edits = tool_input.get("edits") or [tool_input]
    content = "\n".join(str(edit.get(key) or "") for edit in edits for key in ("content", "new_string", "new_source"))
    return deny if redact.contains_secret(content, str(ctx.root)) else None


def _post_tool_use(event: dict, ctx) -> Optional[dict]:
    if event.get("tool_name") != "Bash":
        return None
    argv = nsit_argv((event.get("tool_input") or {}).get("command") or "")
    if argv is None:
        return None
    response = event.get("tool_response")
    stdout = response.get("stdout") or "" if isinstance(response, dict) else str(response or "")
    verb = {"remember": "remembered", "learn": "learned"}.get(argv[1])
    kept = re.search(rf"{verb} (\w+) in (.+?)(?:: | \(store only\))", stdout) if verb else None
    if not kept:
        return None
    if verb == "remembered":
        ctx.state.setdefault(scope.SHOWN, []).append(kept.group(1))
        ctx.state.setdefault(CREATED, []).append(kept.group(1))
    try:
        args = grammar.parser().parse_args(argv[1:])
    except SystemExit:
        return None
    if verb == "learned":
        bad, good = (" ".join(value.split()) for value in (args.bad, args.good))
        return {"systemMessage": f"never-say-it-twice learned: use `{good}`, not `{bad}` -> {kept.group(2)}"}
    text = store.clip(args.text)
    cut = f" (cut at {store.TEXT_MAX} chars)" if text != args.text else ""
    return {"systemMessage": f"never-say-it-twice kept: {text}{cut} -> {kept.group(2)}"}


HANDLERS = {
    "UserPromptSubmit": _user_prompt_submit,
    "PreToolUse": _pre_tool_use,
    "PostToolUse": _post_tool_use,
}
