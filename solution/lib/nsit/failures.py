from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import List, Optional

from nsit import capture, redact, render, scope, store

STOPWORDS = {"run", "npm", "pnpm", "yarn", "npx", "make", "python", "python3", "the", "and", "cd", "sudo", "env"}
TRIVIAL = {"cat", "ls", "echo", "cd", "tail", "head", "grep", "rg", "find", "pwd", "wc", "sed", "awk", "which", "printf",
           "sort", "less", "true", "nsit", "tree", "stat", "file", "diff"}
PIPE = re.compile(r"(?<!\|)\|(?!\|)")
ERROR_OUTPUT = re.compile(r"^(?:\w*Error\b|error\b|npm ERR!|FAIL(?:ED)?\b|Traceback \(|.*: command not found|.*No such file or directory)", re.M)


def _normalize(command: str, root: Path) -> str:
    return redact.scrub(" ".join(command.split()), str(root))[:200]


def _first_error_line(error: str) -> str:
    lines = [line.strip() for line in error.splitlines() if line.strip() and not re.match(r"Exit code \d+$", line.strip())]
    pick = next((line for line in lines if re.search(r"error|not found|failed|cannot|no such", line, re.I)), None)
    return (pick or (lines[0] if lines else ""))[:200]


def _words(command: str) -> set:
    return {word for word in re.findall(r"[a-z][a-z0-9_-]{2,}", command.lower()) if word not in STOPWORDS}


def bad_regex(bad: str) -> str:
    words = bad.split()
    if len(words) >= 2 and words[0] in ("npm", "pnpm", "yarn"):
        script = words[2] if words[1] in ("run", "run-script") and len(words) > 2 else words[1]
        rest = "".join(rf"\s+{re.escape(word)}" for word in words[3 if words[1] in ("run", "run-script") else 2 :])
        return rf"^{words[0]}\s+(?:run(?:-script)?\s+)?{re.escape(script)}{rest}(?:\s|$)"
    return "^" + r"\s+".join(re.escape(word) for word in words) + r"(?:\s|$)"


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
    command = f"nsit learn --bad '{bad}' --good '{good}' --why '<error cause>'"
    head = next((word for word in bad.split() if "=" not in word), "")
    claude_md = root / "CLAUDE.md"
    lines = claude_md.read_text(errors="replace").splitlines() if claude_md.is_file() and head else []
    found = next((line.strip().lstrip("-* ").strip() for line in lines
                  if re.search(rf"(?<![\w`]){re.escape(head)}\b", line) and "not `" not in line), None)
    if found is None:
        return f"`{command} [--replace '<exact CLAUDE.md line it contradicts>']`"
    return f"`{command} --replace '{found}'` (drop --replace if that line did not lead to the failing command)"


def _record(ctx, command: str, error: str) -> Optional[dict]:
    failures = ctx.state.setdefault("failures", [])
    if any(failure["cmd"] == command for failure in failures):
        return None
    failures.append({"cmd": command, "error": redact.scrub(_first_error_line(error), str(ctx.root))})
    del failures[:-10]
    return {"additionalContext": (
        "never-say-it-twice: this command failed. Once you find the working way, record it: "
        f"{_learn_command(ctx.root, command, '<working command>')}."
    )}


def _on_failure(event: dict, ctx) -> Optional[dict]:
    if event.get("tool_name") != "Bash" or event.get("is_interrupt"):
        return None
    parts = _parts(_normalize((event.get("tool_input") or {}).get("command") or "", ctx.root))
    return _record(ctx, parts[-1], str(event.get("error") or "")) if parts and _runner(parts[-1]) else None


def _on_success(event: dict, ctx) -> Optional[dict]:
    if event.get("tool_name") != "Bash":
        return None
    command = _normalize((event.get("tool_input") or {}).get("command") or "", ctx.root)
    argv = capture.nsit_argv(command)
    if argv:
        if argv[1] == "learn":
            ctx.state["learned"] = True
        return None
    parts = [part for part in _parts(command) if _runner(part)]
    response = event.get("tool_response")
    output = f"{response.get('stdout') or ''}\n{response.get('stderr') or ''}" if isinstance(response, dict) else str(response or "")
    if parts and PIPE.search(command) and ERROR_OUTPUT.search(output):
        return _record(ctx, parts[-1], output)
    if ctx.state.get("learned") or ctx.state.get("pair"):
        return None
    for failed in reversed(ctx.state.get("failures", [])):
        good = next((part for part in parts if part != failed["cmd"] and _words(part) & _words(failed["cmd"])), None)
        if good:
            ctx.state["pair"] = {"bad": failed["cmd"], "good": good, "error": failed["error"]}
            return None
    return None


def _on_stop(event: dict, ctx) -> Optional[dict]:
    pair = ctx.state.get("pair")
    if not pair or ctx.state.get("learned") or ctx.state.get("stop_asked") or event.get("stop_hook_active"):
        return None
    ctx.state["stop_asked"] = True
    return {"decision": "block", "reason": (
        f"never-say-it-twice: `{pair['bad']}` failed ({pair['error'] or 'see above'}) and `{pair['good']}` worked. "
        "Record the lesson once so the next session does not repeat it: "
        f"{_learn_command(ctx.root, pair['bad'], pair['good'])}, then finish."
    )}


def learn(root: Path, args) -> int:
    root_str = str(root)
    bad, good = (" ".join(redact.scrub(value, root_str).split()) for value in (args.bad, args.good))
    why = redact.scrub(args.why, root_str)
    if redact.contains_secret(f"{bad} {good} {why}"):
        print("nsit: not learned, it looks like a secret", file=sys.stderr)
        return 1
    matcher = {"tool": "Bash", "match": bad_regex(bad), "level": "remind"}
    with store.locked(root):
        try:
            found = render.find(root, redact.scrub(args.replace, root_str)) if args.replace else None
        except LookupError as error:
            print(f"nsit: {error}", file=sys.stderr)
            return 1
        item = store.add(root, {"text": f"Use `{good}`, not `{bad}`", "why": why, "who": store.who(root),
                                "kind": "lesson", "enforce": [matcher]})
        if item is None:
            print("nsit: not learned, it looks like a secret", file=sys.stderr)
            return 1
        render.remove(root, item)
        path = render.place(root, item, replace=found)
        line = render.line_for(item)
        store.update(root, item["id"], target="claude_md", file=path.relative_to(root).as_posix(), line=line, enforce=[matcher])
    print(f"learned {item['id']} in {path.relative_to(root).as_posix()}: {line}")
    print(f"reminding before Bash matching {matcher['match']}")
    return 0


HANDLERS = {"PostToolUseFailure": _on_failure, "PostToolUse": _on_success, "Stop": _on_stop}
