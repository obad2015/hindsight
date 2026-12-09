from __future__ import annotations

import os
import re
import shlex
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Tuple, Union

from nsit import render, store

FILE_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
SHOWN = "rules_shown"
SEPARATORS = set(";|&()`\n")
WRAPPERS = {"sudo", "env", "command", "exec", "nohup", "time", "nice", "timeout", "builtin"}
SHELLS = {"bash", "sh", "zsh", "dash"}
READ_ONLY = {"cat", "less", "head", "tail", "ls", "grep", "rg", "find", "wc", "file", "stat", "cd", "pwd", "echo", "sed", "awk", "diff"}
GIT_READ = {"diff", "log", "show", "status", "ls-files", "grep", "blame", "rev-parse"}
BRANCH_LIST = {"-a", "-r", "-v", "-vv", "--all", "--remotes", "--list"}
NSIT_READ = {"list", "why"}
PROHIBIT = re.compile(r"(?i)\b(?:(?:never|don'?t|do not|no)\s+(?:hand[- ]?)?(?:edit|touch|modify|change|write)"
                      r"|(?:nobody|no[- ]one)\s+(?:ever\s+)?(?:hand[- ]?)?(?:edits|touches|modifies|changes|writes)\b"
                      r"|hands off(?=\s+`?(?:[\w.*?-]*/|[\w*?-]+\.[A-Za-z*?]))|leave\b(?:[^.]|\.(?=\w))*\balone)")
SURE_PATH = re.compile(
    PROHIBIT.pattern + r"\s+(?:(?:the|any|anything|files?|in|under)\s+)*`?"
    r"(?P<path>[\w.*?-]*/[\w.*?/-]*|(?!(?:e\.g|i\.e)\b)[\w*?-]+\.[A-Za-z*?][\w*?]*)"
)
HOLD = re.compile(PROHIBIT.pattern + r"\b|\b(?:leave\b(?:[^.]|\.(?=\w))*\balone|hold off|hands off|(?:ping|ask)\b(?:[^.]|\.(?=\w))*\bbefore touching)\b", re.I)
BRACE = re.compile(r"\{([^{}]*,[^{}]*)\}")
DENY_SHOWN = 2
IN_PLACE = re.compile(r"-(?![MI])[A-Za-z0-9]*i[^\s/]*|--in-place(?:=\S*)?")
PY_OPEN = re.compile(r"""open\(\s*(['"])(.+?)\1\s*,\s*(?:mode\s*=\s*)?['"][wax]""")
SED_WRITES = re.compile(r"(?:^|[^A-Za-z\\])[wWe](?![A-Za-z])|/[gpiImM0-9]*[wWe](?![A-Za-z])")
AWK_WRITES = re.compile(r"[>|]|\bsystem\b|\bgetline\b|^-i|^--inplace")
READ_WRITES = re.compile(r"--output\b|--ext-diff\b|--pre\b|-fprint|-fls\b|--open-files-in-pager|\s-O")
NEGATED = re.compile(r"(?:\bnot|\bnever|\binstead of|\bavoid|\bno longer)\s*$", re.I)
DIR_FLAGS = ("--prefix", "-C", "--cwd", "--dir", "--directory")
SIGNIFICANT = re.compile(r"[a-z0-9][\w./-]{2,}[a-z0-9]")
COMMON = {"that", "this", "with", "from", "when", "what", "which", "have", "here", "there", "then", "them", "they", "into",
          "only", "also", "just", "will", "should", "would", "could", "your", "about", "before", "after", "make", "need"}
GENERIC = {"always", "never", "every", "some", "more", "does", "done", "like", "want", "same", "were", "been", "where", "other",
           "please", "again", "still", "help", "look", "check", "build", "test", "tests", "file", "files", "code", "change",
           "changes", "update", "work", "works", "thing", "time", "first", "last", "page", "user", "data", "output", "error",
           "issue", "problem", "today", "something", "know", "keep", "sure", "right", "wrong", "good", "fine", "used", "using"}
POSITIVE = re.compile(r"(?i)\b(?:run|use|using|with|via|call|execute)\s*$")
PROHIBITION = re.compile(r"(?i)\b(?:never|not|no|avoid|stop)\b|n['’]t\b")
CLAUSE_END = re.compile(r"[.!?;,](?:\s|$)")
OPAQUE = re.compile(r"<<|\$\{?[A-Za-z_]|(?:^|[\s;&|(])(?:(?:python[\d.]*|node|ruby|perl|bash|sh|zsh)\s+(?:-\S+\s+)*?-[ce]?(?:\s|$)|git\s+apply\b|patch\b)")
HEREDOC = re.compile(r"^(?P<head>[^\n]*?)<<-?\s*(?P<q>['\"]?)(?P<tag>\w+)(?P=q)(?P<rest>[^\n]*)\n(?P<body>.*?)^\s*(?P=tag)\s*$", re.M | re.S)
CONSUMER = re.compile(r"(?:^|[\s;&|(])(?:python[\d.]*|node|ruby|perl|bash|sh|zsh|tee)(?:\s|$)|\bcat\b.*>")
FIND_KNOWN = {"-name", "-iname", "-path", "-ipath", "-type", "-maxdepth", "-mindepth", "-size", "-mtime", "-mmin", "-newer",
              "-empty", "-print", "-delete", "-depth", "-xdev", "-user", "-group", "-perm", "-not", "!", "-a", "-and", "(", ")"}
Command = Union[str, List[List[str]]]


def expand(pattern: str) -> List[str]:
    found = BRACE.search(pattern)
    if not found:
        return [pattern]
    return [glob for alt in found.group(1).split(",") for glob in expand(pattern[: found.start()] + alt + pattern[found.end():])]


def glob_match(pattern: str, rel: str) -> bool:
    if BRACE.search(pattern):
        return any(glob_match(glob, rel) for glob in expand(pattern))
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
    full = Path(cwd or root, path).expanduser()
    try:
        candidates = [full.resolve(), Path(os.path.normpath(full))]
    except (OSError, RuntimeError):
        candidates = [Path(os.path.normpath(full))]
    for candidate in candidates:
        try:
            return candidate.relative_to(root).as_posix()
        except ValueError:
            continue
    return None


def _words(command: str) -> List[str]:
    command = re.sub(r"\\([()])", r"'\\\1'", re.sub(r"&>", ">", re.sub(r"\d*>&\d+", " ", command)))
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";|&()`\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    return list(lexer)


def _unwrap(words: List[str]) -> List[str]:
    while words and (words[0] in WRAPPERS or re.fullmatch(r"[A-Za-z_]\w*=.*", words[0], re.S)):
        words = words[1:]
        while words and (words[0].startswith("-") or re.fullmatch(r"\d+[smhd]?", words[0])):
            words = words[1:]
    return words


def subcommands(command: str) -> List[str]:
    return [" ".join(words) for words in command_words(command)]


def command_words(command: str) -> List[List[str]]:
    try:
        words = _words(command)
    except ValueError:
        return [part.split() for part in re.split(r"&&|\|\||[;|&()`\n]|\$\(", command) if part.strip()]
    parts: List[List[str]] = [[]]
    for word in words:
        if word and set(word) <= SEPARATORS:
            parts.append([])
        elif word != "$":
            parts[-1].append(word)
    out = []
    for part in filter(None, map(_unwrap, parts)):
        out.append(part)
        if part[0] in SHELLS and "-c" in part[:-1]:
            out += command_words(part[part.index("-c") + 1])
        elif part[0] == "eval":
            out += command_words(" ".join(part[1:]))
        for word in part:
            for inner in re.findall(r"\$\(([^)]*)\)", word) + re.findall(r"`([^`]*)`", word):
                out += command_words(inner)
    return out


def _in_place(words: List[str]) -> List[str]:
    files, script_given, skip = [], False, False
    for index, word in enumerate(words[1:], 1):
        if skip:
            skip = False
        elif word in ("-e", "-f", "--expression", "--file"):
            script_given = skip = True
        elif word.startswith(("--expression=", "--file=")):
            script_given = True
        elif IN_PLACE.fullmatch(word):
            following = words[index + 1] if index + 1 < len(words) else "-"
            skip = words[0] == "sed" and word.endswith("i") and (following == "" or bool(re.fullmatch(r"\.\w+", following)))
        elif not word.startswith("-"):
            files.append(word)
    return files if script_given else files[1:]


def write_targets(command: Command) -> List[str]:
    targets, folder = [], ""
    for words in command_words(command) if isinstance(command, str) else command:
        found = []
        redirects = [i for i, word in enumerate(words) if re.fullmatch(r"\d*>>?\|?.*", word)]
        for index in redirects:
            rest = re.sub(r"^\d*>>?\|?", "", words[index])
            found.append(rest or (words[index + 1] if index + 1 < len(words) else ""))
        words = words[: (redirects or [len(words)])[0]]
        args = [word for word in words[1:] if not word.startswith("-")]
        name = words[0] if words else ""
        if name == "cd":
            folder = os.path.join(folder, args[0]) if args else ""
        elif name in ("cp", "install", "ln", "rsync") and args:
            found.append(args[-1])
        elif name in ("tee", "touch", "mv", "rm"):
            found += args
        elif name == "find" and "-delete" in words:
            start = next((i for i, word in enumerate(words) if word[:1] in "-(!\\"), len(words))
            roots, tests = words[1:start] or ["."], words[start:]
            plain = all(word.lstrip("\\") in FIND_KNOWN or re.fullmatch(r"[-+]\d+\w*", word) for word in tests if word[:1] in "-(!\\)")
            negated = {i + 1 for i, word in enumerate(tests) if word in ("-not", "!")}
            kept = [(i, word) for i, word in enumerate(tests[:-1]) if i not in negated]
            paths = [tests[i + 1].replace("*", "**") for i, word in kept if word in ("-path", "-ipath")]
            names = [os.path.join(root, "**", tests[i + 1]) for i, word in kept if word in ("-name", "-iname") for root in roots]
            found += (paths or names) if plain and (paths or names) else roots
        elif name == "git" and args[:1] == ["clean"]:
            found += args[1:]
        elif name == "git" and args[:1] == ["checkout"]:
            split = words.index("--") if "--" in words else len(words)
            refs = [word for word in words[words.index("checkout") + 1: split] if not word.startswith("-")]
            paths = words[split + 1:] if split < len(words) else refs[1:]
            found += paths if refs and refs[0] != "HEAD" else []
        elif name == "git" and args[:1] == ["restore"]:
            sources = [word.split("=", 1)[1] for word in words if word.startswith("--source=")]
            sources += [words[index + 1] for index, word in enumerate(words[:-1]) if word in ("-s", "--source")]
            found += [arg for arg in args[1:] if arg not in sources] if set(sources) - {"HEAD"} else []
        elif name == "sort":
            found += [word[2:] or next(iter(words[index + 1:]), "") for index, word in enumerate(words) if word.startswith("-o")]
            found += [word.split("=", 1)[1] for word in words if word.startswith("--output=")]
        elif name == "truncate":
            found += [word for index, word in enumerate(words[1:], 1) if word[:1] != "-" and words[index - 1] not in ("-s", "-r")]
        elif name == "dd":
            found += [word[3:] for word in args if word.startswith("of=")]
        elif name in ("sed", "perl") and any(IN_PLACE.fullmatch(word) for word in words):
            found += _in_place(words)
        elif re.fullmatch(r"python[\d.]*", name) and "-c" in words[:-1]:
            found += [match[1] for match in PY_OPEN.findall(words[words.index("-c") + 1])]
        targets += [os.path.join(folder, target) for target in found if target and target != "/dev/null"]
    return targets


def opaque_text(command: str, root: Path, cwd: Optional[str]) -> str:
    if not OPAQUE.search(command):
        return ""
    texts = [HEREDOC.sub(lambda m: m.group(0) if CONSUMER.search(m["head"] + m["rest"]) else m["head"] + m["rest"], command)]
    for words in command_words(command):
        if words[:1] == ["patch"] or words[:2] == ["git", "apply"]:
            for word in words[1:]:
                path = Path(cwd or root, word.lstrip("<")).resolve()
                try:
                    texts.append(path.read_text(errors="replace")[:1_000_000] if path.is_file() and path.is_relative_to(root.resolve()) else "")
                except OSError:
                    continue
    return "\n".join(texts)


def opaque_hits(item: dict, command: str, root: Path, cwd: Optional[str]) -> List[str]:
    text = opaque_text(command, root, cwd)
    literals = {m["match"]: re.split(r"[*?{\[]", m["match"].removeprefix("./"))[0] for m in guards(item) if m["tool"] != "Bash"}
    return [glob for glob, literal in literals.items() if text and ("/" in literal or "." in literal)
            and re.search(rf"(?:^|(?<=[\s'\"`=(:,;<>|&])|(?<=\./)|(?<=\s[ab]/)|(?<={re.escape(str(root))}/)){re.escape(literal)}", text, re.M)]


def read_only(command: str) -> bool:
    for part in subcommands(command):
        words = part.split()
        if READ_WRITES.search(part):
            return False
        git_list = words[1:2] == ["branch"] and set(words[2:]) <= BRANCH_LIST
        if words[0] == "git" and len(words) > 1 and (words[1] in GIT_READ or git_list):
            continue
        nsit_help = len(words) <= 3 and words[-1] in ("--help", "-h")
        if words[0] == "nsit" and (set(words[1:2]) & NSIT_READ or nsit_help):
            continue
        if words[0] not in READ_ONLY or (words[0] == "find" and {"-exec", "-execdir", "-delete", "-ok"} & set(words)):
            return False
        if words[0] == "sed" and ("-n" not in words or any(IN_PLACE.fullmatch(word) or (word[:1] != "-" and SED_WRITES.search(word)) for word in words[1:])):
            return False
        if words[0] == "awk" and any(AWK_WRITES.search(word) for word in words[1:]):
            return False
    return not write_targets(command)


def guards(item: dict) -> List[dict]:
    if item.get("enforce"):
        return item["enforce"]
    held = item.get("until") or SURE_PATH.search(item["text"])
    if held and item["scope"].get("paths") and HOLD.search(item["text"]):
        return [{"tool": "Edit", "match": glob, "level": "remind"} for glob in item["scope"]["paths"]]
    return []


def file_path(tool_input: dict) -> str:
    return tool_input.get("file_path") or tool_input.get("notebook_path") or ""


def deny_reason(item: dict) -> str:
    return (f"never-say-it-twice: {render.describe(item)}. Ask the user before doing this; "
            "re-run only if their request clearly overrides the rule.")


def named_commands(text: str) -> List[List[str]]:
    masked = re.sub(r"`[^`\n]+`", lambda m: "`" + "x" * (len(m.group()) - 2) + "`", text)
    out = []
    for m in re.finditer(r"`([^`\n]+)`", text):
        start = max((end.end() for end in CLAUSE_END.finditer(masked, 0, m.start())), default=0)
        end = CLAUSE_END.search(masked, m.end())
        parts = command_words(m.group(1))
        positive = POSITIVE.search(masked[start: m.start()]) and not PROHIBITION.search(masked[start: end.start() if end else None])
        if positive and len(parts) == 1:
            out.append(parts[0])
    return out


def part_dirs(command: Command) -> List[Tuple[str, str]]:
    out, folder = [], ""
    for words in command_words(command) if isinstance(command, str) else command:
        given = [words[i + 1] for i, word in enumerate(words[:-1]) if word in DIR_FLAGS]
        given += [word.split("=", 1)[1] for word in words if word.split("=", 1)[0] in DIR_FLAGS and "=" in word]
        out.append((" ".join(words), os.path.join(folder, *given[:1])))
        if words[0] == "cd":
            folder = os.path.join(folder, words[1]) if len(words) > 1 else ""
    return out


def deny_text(reasons: List[str], target: str) -> str:
    more = [f"+{len(reasons) - DENY_SHOWN} more (nsit why {target})"] * (len(reasons) > DENY_SHOWN)
    return "\n".join(reasons[:DENY_SHOWN] + more)


def first_time(state: dict, item_id: str) -> bool:
    shown = state.setdefault(SHOWN, [])
    if item_id in shown:
        return False
    shown.append(item_id)
    return True


def _active(ctx) -> List[dict]:
    return [item for item in ctx.memory["items"] if item["status"] == "active"]


def _stamp(root: Path, items: List[dict]) -> None:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for item in items:
        store.update(root, item["id"], last_used=now)


def _on_prompt(event: dict, ctx) -> Optional[dict]:
    prompt = event.get("prompt") or ""
    said = set(SIGNIFICANT.findall(prompt.lower())) - COMMON
    hits = []
    for item in _active(ctx):
        keywords = item["scope"].get("task", [])
        named = any(re.search(rf"(?i)\b{re.escape(word)}\b", prompt) for word in keywords)
        shared = said & set(SIGNIFICANT.findall(item["text"].lower()))
        distinct = any(re.search(r"[\d/._]", word) or word not in GENERIC for word in shared)
        if keywords and (named or (len(shared) >= 2 and distinct)) and first_time(ctx.state, item["id"]):
            hits.append(item)
    if not hits:
        return None
    _stamp(ctx.root, hits)
    return {"additionalContext": "never-say-it-twice, applies to this task:\n" + "\n".join(f"- {render.describe(i)}" for i in hits)}


def _touched_paths(event: dict, root: Path) -> List[str]:
    tool_input = event.get("tool_input") or {}
    if event.get("tool_name") == "Bash":
        words = [word for part in command_words(tool_input.get("command") or "") if part[0] != "nsit" for word in part]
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
    reading = tool == "Read" or (tool == "Bash" and read_only(command))
    paths = _touched_paths(event, ctx.root)
    written = (rel_path(ctx.root, event.get("cwd"), target) for target in write_targets(command))
    targets = [rel for rel in written if rel] if tool == "Bash" else paths
    hits, holds = [], []
    for item in _active(ctx):
        where = item["scope"]
        if (guards(item) and not reading) or (item.get("target") == "rule_file" and not lands_late):
            continue
        by_command = tool == "Bash" and any(regex_hit(pattern, command) for pattern in where.get("commands", []))
        by_path = any(glob_match(glob, rel) for glob in where.get("paths", []) for rel in {*paths, *targets})
        if (by_command or by_path) and first_time(ctx.state, item["id"]):
            hits.append(item)
            if (by_path and (item.get("until") or HOLD.search(item["text"]))) or (by_command and item.get("kind") == "failure"):
                holds.append(item)
    if not hits:
        return None
    _stamp(ctx.root, hits)
    denies = lands_late and not reading
    notes = [i for i in hits if i not in holds] if denies else hits
    lines = "\n".join(f"- {render.describe(i)}" for i in notes)
    context = {"additionalContext": f"never-say-it-twice, applies here:\n{lines}"}
    if notes == hits:
        return context
    target = paths[0] if paths else "<path>"
    reason = deny_text([f"never-say-it-twice: {i['text']}" if i.get("kind") == "failure" else deny_reason(i) for i in holds], target)
    return {"permissionDecision": "deny", "permissionDecisionReason": reason, **(context if notes else {})}


def _rule_globs(text: str) -> List[str]:
    if not text.startswith("---") or text.count("---") < 2:
        return []
    front = text.split("---", 2)[1]
    found = re.search(r"^paths:[ \t]*(.*)$((?:\n[ \t]+-.*)*)", front, re.M)
    if not found:
        return []
    raw = re.split(r"\n|,(?![^{]*})", found.group(1).strip("[] ") + found.group(2))
    return [glob.strip(" \t-\"'") for glob in raw if glob.strip(" \t-\"'")]


def covers(glob: str, rel: str) -> bool:
    return glob_match(glob, rel) or any(re.split(r"[*?]", alt.strip().removeprefix("./"))[0].startswith(rel + "/") for alt in expand(glob))


def why(root: Path, path: str) -> int:
    rel = rel_path(root, os.getcwd(), path)
    if rel is None:
        print(f"nsit: {path} is outside {root}", file=sys.stderr)
        return 1
    out = []
    rules_dir = root / ".claude" / "rules"
    for rule_file in sorted(rules_dir.rglob("*.md")) if rules_dir.is_dir() else ():
        text = "\n".join(render.read_lines(rule_file))
        globs = _rule_globs(text)
        if globs and not any(covers(glob, rel) for glob in globs):
            continue
        body = text.split("---", 2)[2] if globs else text
        out.append(f"{rule_file.relative_to(root)} ({'paths: ' + ', '.join(globs) if globs else 'always loaded'})")
        out += [f"  {line}" for line in body.splitlines() if line.strip()][:8]
    lines = render.read_lines(root / "CLAUDE.md")
    if render.START in lines and render.END in lines:
        out.append("CLAUDE.md (global, managed by nsit)")
        out += [f"  {line}" for line in lines[lines.index(render.START) + 1 : lines.index(render.END)]]
    for item in store.active(root):
        matchers = [m for m in guards(item)[::-1] if "Bash" not in m["tool"] and covers(m["match"], rel)]
        matcher = max(matchers, key=lambda m: m["level"] == "block", default=None)
        enforced = matcher is not None
        scoped = item["target"] == "store_only" and any(covers(glob, rel) for glob in item["scope"]["paths"])
        if enforced or scoped:
            level = "block" if item["violations"] >= 2 else matcher["level"] if enforced else ""
            guard = f", {level} on {matcher['match']}, {item['violations']} violations" if enforced else ""
            out.append(f"store {item['id']} [{item['source']}{guard}]: {render.describe(item)}")
    print("\n".join(out) if out else f"no rules apply to {rel}")
    return 0


HANDLERS = {"UserPromptSubmit": _on_prompt, "PreToolUse": _on_pre_tool}
