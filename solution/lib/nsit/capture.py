from __future__ import annotations

import os
import re
import shlex
import shutil
from pathlib import Path
from typing import List, Optional

from nsit import cli, redact, scope, store

REMEMBER = (
    'nsit remember --text "<rule>" --why "<their reason>" [--scope-paths "<glob>"] '
    "[--until-type date|branch_merged|path_exists|path_absent|manual --until-arg \"<value>\"] "
    '[--replace "<exact conflicting line>"]'
)
ALONE = "Run each nsit command on its own, not chained with ; && or $(...), and single-quote text with backticks."
STANDING = f"""never-say-it-twice keeps this project's decisions as memory through the `nsit` CLI (on PATH; remember, list, why, learn, enforce are pre-approved).
- When the user states a decision, convention, preference, a "from now on" rule or the reason behind a habit, it is recorded once with: {REMEMBER}. A lasting convention, ownership, temporary hold or reason said in passing mid-task is recorded too, before the turn ends.
- A rule for one folder or file type takes --scope-paths and lands in .claude/rules/, not root CLAUDE.md. A temporary rule takes --until-type.
- When a CLAUDE.md line already says something this contradicts or updates, that exact line goes to --replace, so no contradiction is appended.
- Secret values never go into memory: only the variable name or where it lives.
- `nsit list` shows kept items; `nsit why <path>` answers "why can't I" or which rules apply to a path; `nsit expire <id>` ends one whose condition is met.
- {ALONE}"""
MAX_BRIEF_ITEMS = 8
SECRET_REASON = "this would store a secret in project memory; record only the variable name/location"
GUARDED_NAMES = ("claude.md", "claude.local.md", "agents.md")
GUARDED_DIRS = ("/.claude/rules/", "/.claude/nsit/")
WRITE_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
AUTO_ALLOW = ("remember", "list", "why", "learn")
ATOM = r"""[A-Za-z0-9 _./:=,@%+-]|'[^']*'|"[^"$`\\]*"|\\'"""
PLAIN_ARG = re.compile(rf"(?:{ATOM})*")
SEGMENT = re.compile(rf"(?:{ATOM}|[*>])+")
CHAIN = re.compile(rf"(?:{ATOM}|[*>;|]|&&)*")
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
    r"\b(?:merged|landed|shipped|is over|done with|no longer|finished|freeze (?:is |has been |was )?lifted)\b", re.I
)
CONDITION_CLAUSE = re.compile(r"\b(?:until|till|unless|once)\b.*", re.I)
DECISION = re.compile(
    r"\b(?:always|never|ever|from now on|going forward|prefer|prefers|switched to|moved to|migrated to|any ?more|"
    r"only(?=[.!]?$)|we (?:don['’]?t |do not |never |always )?(?:use|log|test|build|deploy|pin|run|write|format|keep|put)|"
    r"that['’]?s why|which is why|the reason (?:is|we|being)|remember|keep in mind|heads up|fyi|reminder|"
    r"no exceptions|until|till|turf|owns|owner of|ask \w+ before|leave (?:\S+ ){1,4}?alone)\b",
    re.I,
)


def nsit_argv(command: str) -> Optional[List[str]]:
    if not PLAIN_ARG.fullmatch(command):
        return None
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
    return f"- [{item['id']}] {item['text']}{why} ({item['who']}, {item['when']}{condition}{task})"


def _session_start(event: dict, ctx) -> dict:
    items = _store_items(ctx)
    if not items:
        return {"additionalContext": f"{STANDING}\nNo temporary or task-scoped rules are active."}
    lines = [_item_line(item) for item in items[:MAX_BRIEF_ITEMS]]
    more = [f"- ...{len(items) - MAX_BRIEF_ITEMS} more in `nsit list`"] if len(items) > MAX_BRIEF_ITEMS else []
    return {"additionalContext": "\n".join([STANDING, "Active temporary or task-scoped rules:", *lines, *more])}


def sentences_of(prompt: str) -> List[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", prompt) if s.strip()]


def done_sentence(sentences: List[str]) -> str:
    return next((s for s in sentences if not s.endswith("?") and DONE.search(CONDITION_CLAUSE.sub("", s))), "")


def _first_hit(pattern: "re.Pattern[str]", sentences: List[str]) -> str:
    return next((sentence for sentence in sentences if pattern.search(sentence)), "")


def _own_nsit() -> bool:
    # hook PATH lacks plugin bin/; reject only a shadowing nsit
    found = shutil.which("nsit")
    return found is None or Path(found).resolve() == OWN_NSIT


def _user_prompt_submit(event: dict, ctx) -> Optional[dict]:
    prompt = CHITCHAT.sub(" ", event.get("prompt") or "")
    every = sentences_of(prompt)
    sentences = [s for s in every if not s.endswith("?")]
    correction = _first_hit(CORRECTION, every)
    decision = _first_hit(DECISION, sentences) if os.environ.get("NSIT_NUDGE") == "v1" else ""
    done = done_sentence(sentences)
    nudges = []
    if correction:
        nudges.append(
            f'never-say-it-twice: if "{correction[:160]}" corrects a repeated mistake, the broken rule is a CLAUDE.md '
            "line or an `nsit list` item (if none exists, nsit remember it first); it gets enforced with: "
            "nsit enforce --rule '<line>' --tool Edit --glob '<path glob>' --level block for files, "
            f"or --tool Bash --regex '<regex>' --level block for commands. {ALONE}"
        )
    elif decision:
        nudges.append(
            f'never-say-it-twice: if "{decision[:160]}" states a lasting project decision, convention, ownership or '
            f"preference (not a one-off request), it is recorded before continuing with: {REMEMBER}. "
            f"If a CLAUDE.md line says otherwise, that exact line goes to --replace. {ALONE}"
        )
    if done:
        conditional = [_item_line(item) for item in _store_items(ctx)[:MAX_BRIEF_ITEMS]]
        listing = "\n".join(conditional) if conditional else "(no temporary rules are kept)"
        nudges.append(
            f'never-say-it-twice: the user said "{done[:160]}". If that meets the condition of a kept rule, it ends '
            f"with `nsit expire <id>`. {ALONE} Active temporary rules:\n{listing}"
        )
    return {"additionalContext": "\n\n".join(nudges)} if nudges else None


def _allowed_nsit_calls(command: str) -> List[List[str]]:
    if not CHAIN.fullmatch(command):
        return []
    argvs = []
    for part in filter(str.strip, SEGMENT.findall(command)):
        argv = nsit_argv(part.strip())
        if argv is not None and (argv[1] in AUTO_ALLOW or scope.read_only(part)):
            argvs.append(argv)
        elif argv is not None or not scope.read_only(part) or shlex.split(part)[0] not in scope.READ_ONLY | {"git"}:
            return []
    return argvs


def _pre_tool_use(event: dict, ctx) -> Optional[dict]:
    tool = event.get("tool_name")
    tool_input = event.get("tool_input") or {}
    deny = {"permissionDecision": "deny", "permissionDecisionReason": SECRET_REASON}
    if tool == "Bash":
        argvs = _allowed_nsit_calls(tool_input.get("command") or "")
        if not argvs or not _own_nsit():
            return None
        if any(_has_secret(" ".join(argv), ctx) for argv in argvs):
            return deny
        return {"permissionDecision": "allow", "permissionDecisionReason": "never-say-it-twice memory CLI"}
    if tool not in WRITE_TOOLS:
        return None
    raw = str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
    path = os.path.realpath(os.path.join(ctx.root, raw)).replace("\\", "/").lower()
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
    response = event.get("tool_response")
    stdout = response.get("stdout") or "" if isinstance(response, dict) else str(response or "")
    kept = re.search(r"remembered (\w+) in (.+?)(?:: | \(store only\))", stdout)
    if argv[1] != "remember" or not kept:
        return None
    ctx.state.setdefault(scope.SHOWN, []).append(kept.group(1))
    try:
        args = cli._parser().parse_args(argv[1:])
    except SystemExit:
        return None
    text = store.clip(args.text)
    cut = f" (cut at {store.TEXT_MAX} chars)" if text != args.text else ""
    return {"systemMessage": f"never-say-it-twice kept: {text}{cut} -> {kept.group(2)}"}


HANDLERS = {
    "SessionStart": _session_start,
    "UserPromptSubmit": _user_prompt_submit,
    "PreToolUse": _pre_tool_use,
    "PostToolUse": _post_tool_use,
}
