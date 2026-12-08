from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import List, Optional

from nsit import capture, enforce, redact, render, scope, store

TRIVIAL = {"cat", "ls", "echo", "cd", "tail", "head", "grep", "rg", "find", "pwd", "wc", "sed", "awk", "which", "printf",
           "sort", "less", "true", "nsit", "tree", "stat", "file", "diff", "test", "[", "[[", "cmp", "false", "curl",
           "wget", "kill", "pgrep", "pkill", "command", "type"}
SCRIPT_RUNNERS = {"npm", "pnpm", "yarn", "bun", "make", "just", "task"}
CAUSE = re.compile(
    r"(?i)\b(?:is not set|not defined|must be set|missing (?:required |env)|environment variable|no module named|"
    r"cannot find module|command not found|not installed|requires? (?:node|python|version)|unsupported engine|"
    r"missing script|no rule to make target|unknown (?:command|option)|use \S+ instead|see the (?:makefile|readme))"
)
ASSERTION = re.compile(r"(?i)assertionerror|\bassert(?:ion)?\b.*(?:failed|expected)|\bexpected\b.*\b(?:received|got|but)\b|^\s*\d+ failed\b", re.M)
PROJECT_SCRIPT = re.compile(
    r"^(?:(?:npm|pnpm|yarn|bun)\s+run(?:-script)?\s+|node\s+(?:\./)?scripts/|\./scripts/|make\s+|python3?\s+-m\s+)"
    r"(?!\S*(?:test|spec|jest|pytest))\S"
)
PIPE_TAIL = re.compile(r"(?:\s*(?<!\|)\|(?!\|)\s*[^|;&]+)+$")
MAKE_ERROR = re.compile(r"\*\*\* \[(?:\S*:\d+: )?([^\]\s]+)\] Error \d")
MISSING_ENV = re.compile(r"\b([A-Z][A-Z0-9]*_[A-Z0-9_]+|PATH|HOME|PORT|DEBUG|TMPDIR|PYTHONPATH|GOPATH)['\"]?\s+(?:is not set|must be set|is required|is undefined|not set)\b"
                         r"|environment variable\s+['\"]?([A-Z][A-Z0-9_]{2,})"
                         r"|['\"]([A-Z][A-Z0-9]*_[A-Z0-9_]+)['\"]\s+(?:is\s+)?(?:not found|missing|undefined)"
                         r"|(?:not found|missing|undefined)[:\s]+(?:(?:key|variable|env)\s+)?['\"]([A-Z][A-Z0-9]*_[A-Z0-9_]+)['\"]")
KEEP = re.compile(r"(?i)missing script|no rule to make target|see the (?:makefile|readme)")
ERROR_OUTPUT = re.compile(r"^(?:\w*Error\b|error\b|.*\berror:|npm ERR!|.*\*\*\* \[.*\] Error \d|FAIL(?:ED)?\b|Traceback \(|.*: command not found|.*No such file or directory)", re.M)


TEST_FILE = re.compile(r"(?:^|/)(?:tests?|specs?)/\S|(?:_test|_spec|\.test|\.spec)\.\w+$|(?:^|/)test_\w+\.py$")
CREDENTIAL_FLAG = re.compile(
    r"(?i)(?<!\S)--?(?:[a-z]+-)*(?:pass(?:word|wd|in|out|phrase)?|pwd|token|secret|auth|creds?|credentials|api-?key|storepass|keypass)(?![a-z])"
)


def _normalize(command: str, root: Path) -> str:
    plain = " ".join(command.split())
    clean = redact.scrub(plain, str(root))
    if clean == plain and not CREDENTIAL_FLAG.search(plain):
        return clean[:200]
    words = (scope.command_words(plain) or [[]])[-1]
    return " ".join([*words[:1], *(word for word in words[1:2] if re.fullmatch(r"[a-z][\w-]*", word)), "[args withheld]"])


def _first_error_line(error: str) -> str:
    lines = [line.strip() for line in error.splitlines() if line.strip() and not re.match(r"Exit code \d+$", line.strip())]
    pick = next((line for line in lines if re.search(r"error|not found|failed|cannot|no such", line, re.I)), None)
    return (pick or (lines[0] if lines else ""))[:200]


def _learnable(error: str) -> bool:
    return bool(CAUSE.search(error) or MISSING_ENV.search(error)) and not ASSERTION.search(error)


def _goal(part: str) -> tuple:
    words = [word for word in part.split() if "=" not in word or word.startswith("-")]
    head = re.sub(r"^python3?(?:\.\d+)?$", "python", words[0].rsplit("/", 1)[-1]) if words else ""
    args = [word for word in words[1:] if not word.startswith("-")]
    if head in SCRIPT_RUNNERS and args:
        script = args[1] if args[0] in ("run", "run-script") and len(args) > 1 else args[0]
        return head, "test" if script == "t" else script, args
    return head, None, args


def same_goal(bad: str, good: str) -> bool:
    bad_tool, bad_goal, bad_args = _goal(bad)
    good_tool, good_goal, good_args = _goal(good)
    if bad_tool != good_tool:
        return bad_goal is not None and bad_goal == good_goal
    return bad != good and bad_args == good_args


def bad_regex(bad: str, end: str = r"(?:\s|$)") -> str:
    words = bad.split()
    if len(words) >= 2 and words[0] in ("npm", "pnpm", "yarn"):
        script = words[2] if words[1] in ("run", "run-script") and len(words) > 2 else words[1]
        rest = "".join(rf"\s+{re.escape(word)}" for word in words[3 if words[1] in ("run", "run-script") else 2 :])
        return rf"^{words[0]}\s+(?:run(?:-script)?\s+)?{re.escape(script)}{rest}{end}"
    return "^" + r"\s+".join(re.escape(word) for word in words) + end


EXACT = r"(?:\s+\d*>.*)?\s*$"
LAUNCH = ("-m", "run", "run-script", "exec", "compose", "dlx", "x", "workspace")


def _program(bad: str) -> str:
    words = bad.split()
    second = words[1] if len(words) > 1 else ""
    launcher = words[:1] in (["npx"], ["bunx"]) or second in LAUNCH or re.search(r"\.(?:py|[cm]?js|ts|sh|rb)$", second)
    kube = second in ("apply", "delete", "rollout") and "-f" in words[2:]
    size = 4 if second == "workspace" else 3 if launcher or kube else 2
    head = words[:size]
    if len(head) < size or any(word.startswith("-") and word not in ("-m", "-f" * kube) for word in head[1:]):
        return bad
    return " ".join(head)


def _guard_for(bad: str, good: str, env: List[str], tail: str) -> Optional[dict]:
    exempt = any(re.search(enforce.ENV_SET.format(re.escape(name)), good) for name in env)
    ends = (tail + r"(?:\s|$)", tail + r"(?:\s|$)", tail + EXACT)
    for regex in (bad_regex(word, end) for word, end in zip((_program(bad), bad, bad), ends)):
        if exempt or not any(scope.regex_hit(regex, part) for part in scope.subcommands(good)):
            return {"tool": "Bash", "match": regex, "level": "remind"}
    return None


def keep_failure(root: Path, failure: dict) -> Optional[dict]:
    bad = failure["cmd"]
    text = (f"`{bad}` failed here last time: {failure['error'][:100].rstrip('.')}. Check how the project runs it "
            "(Makefile/scripts/README) first; re-run only if the setup is now fixed.")
    return store.add(root, {"text": text, "who": store.who(root), "kind": "failure",
                            "scope": {"paths": [], "commands": [bad_regex(bad, EXACT)], "task": []}})


def _bare(command: str) -> str:
    return " ".join(word for word in command.split() if not re.match(r"[A-Za-z_]\w*=", word))


def _parts(command: str) -> List[str]:
    found = []
    for part in scope.subcommands(command):
        words = part.split()
        cut = next((index for index, word in enumerate(words) if "<" in word or ">" in word), len(words))
        kept = words[: cut - 1] if cut < len(words) and cut and words[cut - 1].isdigit() else words[:cut]
        if kept and not kept[0].isdigit():
            found.append(" ".join(kept))
    return found


def _runner(part: str) -> bool:
    head = next((word for word in part.split() if "=" not in word), "")
    return bool(re.match(r"[A-Za-z./_]", head)) and head not in TRIVIAL


def _learn_command(root: Path, bad: str, good: str) -> str:
    command = f"Lesson: use {good}, not {bad} | why: <error cause>"
    core = " ".join(word for word in bad.split() if "=" not in word and not word.startswith("-"))
    names = [re.escape(name) for name in (core, *(word for word in core.split() if "/" in word)) if name]
    found = next((line.strip().lstrip("-* ").strip() for line in render.read_lines(root / "CLAUDE.md")
                  if any(re.search(rf"(?<![\w/]){name}(?![\w/])", line) for name in names) and "not `" not in line), None)
    if found is None:
        return f"`{command} [| replaces: <exact CLAUDE.md line it contradicts>]`"
    return f"`{command} | replaces: {found}` (drop replaces if that line did not lead to the failing command)"


def _record(ctx, event: dict, command: str, error: str, script: bool = False, named: bool = False) -> Optional[dict]:
    seen = ctx.state.setdefault("failures", [])
    named = named or _learnable(error)
    script_error = script and bool(_first_error_line(error)) and not ASSERTION.search(error)
    env = sorted({name for pair in MISSING_ENV.findall(error) for name in pair if name})
    if "--exit-code" in command.split() or not (named or script_error):
        return None
    same = [failure for failure in seen if _bare(failure["cmd"]) == _bare(command)]
    for failure in same:
        failure["env"] = sorted({*failure.get("env", []), *env})
    if any(failure["cmd"] == command for failure in same):
        return None
    first = redact.scrub(_first_error_line(error), str(ctx.root))
    full = _normalize((event.get("tool_input") or {}).get("command") or "", ctx.root)
    folder = next((folder for part, folder in reversed(scope.part_dirs(full)) if part.startswith(command)), "")
    seen.append({"cmd": command, "error": first, "named": named, "keep": bool(env or KEEP.search(error)),
                 "dir": scope.rel_path(ctx.root, event.get("cwd"), folder), "env": env})
    del seen[:-10]
    return {"additionalContext": (
        "never-say-it-twice: this command failed. Once the working way is known, the reply carries "
        f"{_learn_command(ctx.root, command, '<working command>')}."
    ), "systemMessage": f"never-say-it-twice noted: `{command}` failed ({first[:80]})"}


def _on_failure(event: dict, ctx) -> Optional[dict]:
    if event.get("tool_name") != "Bash" or event.get("is_interrupt"):
        return None
    parts = _parts(_normalize((event.get("tool_input") or {}).get("command") or "", ctx.root))
    if not parts or not _runner(parts[-1]):
        return None
    return _record(ctx, event, parts[-1], str(event.get("error") or ""), bool(PROJECT_SCRIPT.match(parts[-1])))


def _on_success(event: dict, ctx) -> Optional[dict]:
    if event.get("tool_name") != "Bash":
        return None
    command = _normalize((event.get("tool_input") or {}).get("command") or "", ctx.root)
    argv = capture.nsit_argv(command)
    if argv:
        if argv[1] == "learn":
            ctx.state["learned"] = True
        return None
    every = _parts(command)
    parts = [part for part in every if _runner(part)]
    if PIPE_TAIL.sub("", command) == command:
        for item in ctx.memory["items"]:
            if item["status"] == "active" and item.get("kind") == "failure" and any(scope.regex_hit(regex, part) for regex in item["scope"]["commands"] for part in every):
                store.update(ctx.root, item["id"], status="superseded")
    response = event.get("tool_response")
    output = f"{response.get('stdout') or ''}\n{response.get('stderr') or ''}" if isinstance(response, dict) else str(response or "")
    if parts and len(every) > 1 and (CAUSE.search(output) or ERROR_OUTPUT.search(output)) and not ASSERTION.search(output):
        target = MAKE_ERROR.search(output)
        made = [part for part in parts if target and part.split()[0] == "make" and target.group(1) in part.split()]
        if made:
            return _record(ctx, event, made[0], output, named=True)
        head = PIPE_TAIL.sub("", command)
        last = _parts(head)
        if head != command and last and _runner(last[-1]) and not any(map(_runner, _parts(command[len(head):]))):
            return _record(ctx, event, last[-1], output, bool(PROJECT_SCRIPT.match(last[-1])))
    if ctx.state.get("learned") or ctx.state.get("pair"):
        return None
    for failed in reversed([failure for failure in ctx.state.get("failures", []) if failure.get("named", True)]):
        good = next((part for part in parts if same_goal(failed["cmd"], part)), None)
        if good:
            ctx.state["pair"] = {"bad": failed["cmd"], "good": good, "error": failed["error"]}
            return None
    return None


def learn(root: Path, args) -> int:
    root_str = str(root)
    if redact.looks_like_credential(f"{args.bad} {args.good} {args.why}"):
        print(f"nsit: {redact.CREDENTIAL_REASON}", file=sys.stderr)
        return 1
    if redact.contains_secret(f"{args.bad} {args.good} {args.why}", root_str):
        print("nsit: not learned, it looks like a secret", file=sys.stderr)
        return 1
    bad, good = (" ".join(value.split()) for value in (args.bad, args.good))
    why = args.why
    failed = next((f for f in reversed(store.latest_state(root).get("failures", [])) if f["cmd"] == bad), None)
    env = sorted({name for f in store.latest_state(root).get("failures", []) if _bare(f["cmd"]) == _bare(bad) for name in f.get("env", [])})
    plain = " ".join(word for word in bad.split() if not TEST_FILE.search(word)) or bad
    matcher = _guard_for(plain, good, env, r"\s+\S*(?:test|spec)\S*" * (plain != bad))
    if matcher and failed and failed.get("dir"):
        matcher["dir"] = failed["dir"]
    with store.locked(root):
        try:
            found = render.find(root, redact.scrub(args.replace, root_str)) if args.replace else None
        except LookupError as error:
            print(f"nsit: {error}", file=sys.stderr)
            return 1
        known = {old["id"] for old in store.load(root)["items"]}
        item = store.add(root, {"text": f"Use `{good}`, not `{bad}`", "why": why, "who": store.who(root),
                                "kind": "lesson", "enforce": [matcher] if matcher else []}, replace=True)
        if item is None:
            print("nsit: not learned, it looks like a secret", file=sys.stderr)
            return 1
        known_env = {name for old in item.get("enforce") or [] if matcher and old["match"] == matcher["match"] for name in old.get("env", [])}
        if matcher and (env or known_env):
            matcher["env"] = sorted({*env, *known_env})
        for old in store.active(root):
            if old.get("kind") == "failure" and any(scope.regex_hit(regex, bad) for regex in old["scope"]["commands"]):
                store.update(root, old["id"], status="superseded", superseded_by=item["id"])
        render.remove(root, item)
        try:
            path = render.place(root, item, replace=found)
        except (OSError, ValueError) as error:
            if item["id"] not in known:
                store.discard(root, item["id"])
            print(f"nsit: {error}", file=sys.stderr)
            return 1
        line = render.line_for(item)
        store.update(root, item["id"], target="claude_md", file=path.relative_to(root).as_posix(), line=line,
                     enforce=[matcher] if matcher else [])
        if found is not None:
            store.supersede(root, found.path.relative_to(root).as_posix(), found.line, item["id"])
    print(f"learned {item['id']} in {path.relative_to(root).as_posix()}: {line}")
    lost = render.dropped(found.line, item["text"]) if found is not None else []
    if lost:
        print(f"nsit: the replaced line also said: {'; '.join(lost)}; remember it again if it still applies")
    if matcher is None:
        print(f"nsit: no Bash guard, any match of `{bad}` would also match `{good}`")
    else:
        exact = " (the whole command only, so the working one is not matched)" * matcher["match"].endswith(EXACT)
        print(f"reminding before Bash matching {matcher['match']}{exact}")
    return 0


HANDLERS = {"PostToolUseFailure": _on_failure, "PostToolUse": _on_success}
