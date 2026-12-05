from __future__ import annotations

import glob
import os
import re
import shlex
import shutil
from pathlib import Path
from typing import List, Optional

from nsit import grammar, redact, render, scope, store

REMEMBER = (
    'nsit remember --text "<rule>" --why "<their reason>" [--scope-paths "<glob>"] '
    "[--until-type date|branch_merged|path_exists|path_absent|tag_exists|manual --until-arg \"<value>\"] "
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
AUTO_ALLOW = ("remember", "list", "why", "learn", "doctor")
PLAIN_ARG = re.compile(r"""(?:[A-Za-z0-9 _./:=,@%+-]|'[^']*'|"[^"$`\\]*"|\\')*""")
CHAIN = re.compile(r"""(?:[A-Za-z0-9 _./:=,@%+*?\[\]-]|'[^']*'|"[^"$`\\]*"|;|&&|\|(?!\|))*""")
DEV_NULL = re.compile(r"(?<=\s)(?:[12]?>\s*/dev/null|2>&1)(?=\s|$|;|&|\|)")
SECRET_FILE = re.compile(r"(?i)\.env.*|.*\.pem|id_.*|credentials.*")
CREATED = "rules_created"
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
    r"\b(?:merged|landed|shipped|tagged|is over|done with|no longer|finished|freeze (?:is |has been |was )?lifted)\b", re.I
)
CONDITION_CLAUSE = re.compile(r"\b(?:until|till|unless|once)\b.*", re.I)


def nsit_argv(command: str) -> Optional[List[str]]:
    if not PLAIN_ARG.fullmatch(command):
        return None
    try:
        argv = shlex.split(command)
    except ValueError:
        return None
    return argv if len(argv) >= 2 and argv[0] == "nsit" else None


def _in_project(argv: List[str], cwd: str, root: Path) -> bool:
    if argv[0] == "rg" or (argv[0] == "grep" and any(re.fullmatch(r"-[A-Za-z]*[rRd]\S*|--recursive|--directories\S*", word) for word in argv)):
        return False
    for word in argv[1:]:
        value = word.split("=", 1)[1] if word.startswith("-") and "=" in word else word
        value = value[value.find("/"):] if value.startswith("-") and "/" in value else value
        if value.startswith("-"):
            continue
        if value.startswith("~") or "$" in value:
            return False
        path = os.path.join(cwd, value)
        for found in [path, *glob.glob(path)]:
            real = Path(os.path.realpath(found))
            names = re.split(r"[/:]", value) + [real.name]
            if (real != root and root not in real.parents) or any(SECRET_FILE.fullmatch(name) for name in names):
                return False
    return True


def _chain_allowed(command: str, cwd: str, root: Path) -> bool:
    plain = DEV_NULL.sub(" ", command)
    if not CHAIN.fullmatch(plain):
        return False
    lexer = shlex.shlex(plain, posix=False, punctuation_chars=";|&")
    lexer.whitespace_split = True
    parts: List[List[str]] = [[]]
    for token in lexer:
        if token in (";", "&&", "|"):
            parts.append([])
        else:
            parts[-1].append(token)
    raws = [" ".join(part) for part in parts]
    if len(raws) < 2 or not all(raws) or not any(part[0] == "nsit" for part in parts):
        return False
    cwd = os.path.realpath(cwd)
    if root != Path(cwd) and root not in Path(cwd).parents:
        return False
    for raw in raws:
        argv = nsit_argv(raw)
        if argv is not None:
            if not (argv[1] in AUTO_ALLOW or scope.read_only(raw)):
                return False
            continue
        try:
            words = shlex.split(raw)
        except ValueError:
            return False
        if words[0] == "nsit" or scope.command_words(raw) != [words] or not scope.read_only(raw) or not _in_project(words, cwd, root):
            return False
    return True


def _store_items(ctx) -> List[dict]:
    return [i for i in ctx.memory["items"] if i["status"] == "active" and i.get("target") == "store_only"]


def _item_line(item: dict) -> str:
    return f"- [{item['id']}] {render.describe(item)}"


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


def own_nsit() -> bool:
    # hook PATH lacks plugin bin/; reject only a shadowing nsit
    found = shutil.which("nsit")
    return found is None or Path(found).resolve() == OWN_NSIT


def _user_prompt_submit(event: dict, ctx) -> Optional[dict]:
    prompt = CHITCHAT.sub(" ", event.get("prompt") or "")
    every = sentences_of(prompt)
    correction = next((sentence for sentence in every if CORRECTION.search(sentence)), "")
    done = done_sentence([s for s in every if not s.endswith("?")])
    nudges = []
    if correction:
        nudges.append(
            f'never-say-it-twice: if "{correction[:160]}" corrects a repeated mistake, the broken rule is a CLAUDE.md '
            "line or an `nsit list` item (if none exists, nsit remember it first); it gets enforced with: "
            "nsit enforce --rule '<line>' --tool Edit --glob '<path glob>' --level block for files, "
            f"or --tool Bash --regex '<regex>' --level block for commands. {ALONE}"
        )
    if done:
        conditional = [_item_line(item) for item in _store_items(ctx)[:MAX_BRIEF_ITEMS]]
        listing = "\n".join(conditional) if conditional else "(no temporary rules are kept)"
        nudges.append(
            f'never-say-it-twice: the user said "{done[:160]}". If that meets the condition of a kept rule, it ends '
            f"with `nsit expire <id>`. {ALONE} Active temporary rules:\n{listing}"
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
        argv = nsit_argv(command)
        if argv is None:
            allowed = _chain_allowed(command, event.get("cwd") or str(ctx.root), Path(ctx.root).resolve())
        else:
            allowed = argv[1] in AUTO_ALLOW or scope.read_only(command)
        if not allowed or not own_nsit():
            return None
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
    kept = re.search(r"remembered (\w+) in (.+?)(?:: | \(store only\))", stdout)
    if argv[1] != "remember" or not kept:
        return None
    ctx.state.setdefault(scope.SHOWN, []).append(kept.group(1))
    ctx.state.setdefault(CREATED, []).append(kept.group(1))
    try:
        args = grammar.parser().parse_args(argv[1:])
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
