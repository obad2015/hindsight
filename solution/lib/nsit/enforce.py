from __future__ import annotations

import contextlib
import io
import os
import re
import shlex
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from nsit import capture, expiry, grammar, redact, render, scope, store

LIFT = re.compile(r"(?i)\b(?:forget|drop|remove|retract|relax|lift|unblock|scrap)\b"
                  r"(?:\W+\w+){0,6}?\W+(?:rules?|what\s+i\s+said|about)\b")
NEGATION = re.compile(r"(?i)n['’]t\b|\b(?:not|never|dont)\b")
USER_LIFT = "user_asked_lift"
LIFT_FILLER = {"what", "said", "about", "that", "this", "with", "you", "your", "the", "and", "for", "rule", "rules", "use",
               "always", "never", "not", "don", "please", "forget", "relax", "lift", "remove", "allow", "when", "from",
               "drop", "retract", "scrap", "unblock"}
USER_DONE = "user_said_done"
USER_OVERRIDE = "user_override"
OVERRIDE = re.compile(r"(?i)\b(?:by hand|directly|manually|anyway|skip(?:ping)? the|accept the risk|right there|override)\b")
QUESTION = re.compile(r"(?i)^(?:why|how|what|who|did|was|were)\b")
ACTION = re.compile(r"(?i)\b(?:edit|change|update|modify|fix|write|patch|add|apply|set|put|replace|delete|remove|run)\b")
TOUCHED = "rules_touched"
PATHISH = re.compile(r"[\w.*-]*/[\w.*/-]*")
LITERAL_ARGS = re.compile(r"""(?:[A-Za-z0-9 _./:=,@%+-]|'[^']*'|"(?:[^"$`\\]|\\[$`"\\])*")*""")
PRUNED = {"node_modules", ".venv", "venv", "vendor", "dist", "build", ".git", "__pycache__"}
ENV_SET = r"(?:^|[;&|(\n]|\bexport\b|\benv\b)\s*(?:[A-Za-z_]\w*=\S*\s+)*{}="
TREE_WRITERS = ("rm", "git", "mv", "find", "rsync")
EVERY_FILE = re.compile(r"\*\*|\*(?:\.(?:[jt]sx?|mjs|cjs|py|go|rs|rb|java|kt|swift|c|cc|cpp|h|cs|php|vue|svelte|s?css|html))?")


def _every_file(pattern: str) -> Optional[str]:
    for glob in scope.expand(pattern):
        if EVERY_FILE.fullmatch(re.sub(r"^(?:\./)?(?:\*\*/)+", "", glob.strip())):
            return glob
    return None


def suggest_matchers(text: str, paths: list) -> list:
    found = scope.SURE_PATH.search(text)
    if found:
        return [{"tool": "Edit", "match": found.group("path").rstrip("."), "level": "remind"}]
    if not scope.PROHIBIT.search(text):
        return []
    named = []
    for glob in paths:
        stem = re.sub(r"/?[*?{].*$", "", glob)
        base = stem.rsplit("/", 1)[-1]
        stem_named = re.search(rf"(?<![\w-]){re.escape(stem)}(?![\w-])", text)
        if stem and (stem_named or ("." in base and re.search(rf"(?<![\w.]){re.escape(base)}\b", text))):
            named.append({"tool": "Edit", "match": glob, "level": "remind"})
    return named


def _hits(matcher: dict, root: Path, event: dict, parts: list, cache: dict) -> bool:
    tool = event.get("tool_name")
    tool_input = event.get("tool_input") or {}
    wanted = set(matcher["tool"].split("|")) | ({*scope.FILE_TOOLS, "Bash"} if "any" in matcher["tool"] else set())
    command = tool_input.get("command") or ""
    if tool == "Bash" and "Bash" in wanted:
        if any(re.search(ENV_SET.format(re.escape(name)), command) for name in matcher.get("env", [])):
            return False
        return any(scope.regex_hit(matcher["match"], part)
                   and matcher.get("dir") in (None, scope.rel_path(root, event.get("cwd"), folder))
                   for part, folder in scope.part_dirs(parts))
    if not wanted & set(scope.FILE_TOOLS):
        return False
    paths = [scope.file_path(tool_input)] if tool in scope.FILE_TOOLS else scope.write_targets(parts) if tool == "Bash" else []
    found = [disk for path in filter(None, paths) for disk in (_on_disk(root, event.get("cwd"), path, cache) if "**" in path else [path])]
    for path in found:
        rel = scope.rel_path(root, event.get("cwd"), path)
        if rel is not None and scope.glob_match(matcher["match"], rel + "/" * (root / rel).is_dir()):
            return True
    trees = [target for words in parts if words[0] in TREE_WRITERS for target in scope.write_targets([words])] if tool == "Bash" else []
    rels = (scope.rel_path(root, event.get("cwd"), target) for target in trees)
    return any(rel == "." or (rel is not None and scope.covers(matcher["match"], rel)) for rel in rels)


def _on_disk(root: Path, cwd: Optional[str], pattern: str, cache: dict) -> list:
    if pattern in cache:
        return cache[pattern]
    base = Path(cwd or root, re.split(r"[*?\[]", pattern)[0].rpartition("/")[0] or ".")
    found = []
    for count, (folder, dirs, files) in enumerate(os.walk(base)):
        dirs[:] = [name for name in dirs if name not in PRUNED] if count < 5000 else []
        for name in dirs + files:
            full = os.path.join(folder, name)
            shown = full if os.path.isabs(pattern) else os.path.relpath(full, cwd or root)
            if scope.glob_match(pattern, shown):
                found.append(full)
    cache[pattern] = found
    return found


def _exempt(item: dict, words: list, root: Path, event: dict, folder: str) -> bool:
    guards = scope.guards(item)
    if any({"Bash", "any"} & set(m["tool"].split("|")) and scope.regex_hit(m["match"], " ".join(words)) for m in guards):
        return False
    files = [m["match"] for m in guards if set(m["tool"].split("|")) - {"Bash"}]
    for named in scope.named_commands(item["text"]):
        rest = words[len(named):]
        if words[: len(named)] != named:
            continue
        if not rest:
            return True
        split = len(rest) == 2 and re.fullmatch(r"\d?>>?", rest[0])
        target = rest[1] if split else rest[0].lstrip("0123456789>") if len(rest) == 1 and re.fullmatch(r"\d?>>?.+", rest[0]) else ""
        rel = scope.rel_path(root, event.get("cwd"), os.path.join(folder, target)) if target else None
        if rel and any(scope.glob_match(glob, rel) for glob in files):
            return True
    return False


def _blocking(item: dict) -> bool:
    return item.get("violations", 0) >= 2 or any(m["level"] == "block" for m in scope.guards(item))


def _parse(argv: list):
    try:
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            return grammar.parser().parse_args(argv)
    except SystemExit:
        return None


def _lifts(args, item: dict) -> bool:
    if args.command in ("expire", "forget", "relax"):
        return args.id == item["id"]
    targets = {args.item, args.glob, args.regex, args.match} - {None}
    named = bool(targets & {item["id"], *(m["match"] for m in scope.guards(item))})
    return args.level != "block" and (named or bool(args.rule) and args.rule.lower() in item["text"].lower())


def _lift_attempt(command: str, items: list) -> list:
    blocked = [item for item in items if _blocking(item)]
    lifted = []
    for words in scope.command_words(command):
        start = next((i + 1 for i, word in enumerate(words) if word == "nsit" or word.endswith("/nsit")), len(words))
        verb = words[start] if start < len(words) else ""
        args = _parse(words[start:]) if verb in ("expire", "enforce", "forget", "relax") else None
        if args:
            lifted += [item for item in blocked if _lifts(args, item)]
    return lifted


def _done_names(item: dict, text: str = "") -> set:
    arg = ((item.get("until") or {}).get("arg") or "").lower()
    paths = " ".join(re.sub(r"[*?].*", "", glob) for glob in item["scope"].get("paths", []))
    words = set(re.findall(r"[a-z0-9]{3,}", f"{arg} {paths} {text}".lower()))
    versions = {word.strip(".,") for word in arg.split() if re.search(r"\d", word)}
    return (words | versions) - expiry.FILLER - LIFT_FILLER - {"src", "lib", "app", ""}


def _said(sentence: str) -> set:
    return set(re.findall(r"[a-z0-9]+", sentence.lower())) | {word.strip(".,;:!?'\"`") for word in sentence.lower().split()}


def _shared(item: dict, sentence: str) -> int:
    said = _said(sentence)
    return 2 if item["id"] in said else len(_done_names(item, item["text"]) & said)


def _on_bash_nsit(event: dict, ctx) -> Optional[dict]:
    command = (event.get("tool_input") or {}).get("command") or ""
    active = [i for i in ctx.memory["items"] if i["status"] == "active"]
    asked = ctx.state.get(USER_LIFT) or {}
    lifted = _lift_attempt(command, active)
    if lifted and all(asked.get(item["id"]) for item in lifted):
        return None
    if lifted:
        return {"permissionDecision": "deny", "permissionDecisionReason": "never-say-it-twice: only the user can lift a rule."}
    argv = shlex.split(command) if LITERAL_ARGS.fullmatch(command) else []
    if argv[:1] != ["nsit"] or not capture.own_nsit() or redact.contains_secret(command, str(ctx.root)):
        return None
    if argv[1:2] == ["enforce"]:
        return {"permissionDecision": "allow", "permissionDecisionReason": "never-say-it-twice: adding a guard"}
    if argv[1:2] == ["expire"] and argv[2:] in [[made] for made in ctx.state.get(capture.CREATED, [])]:
        return {"permissionDecision": "allow", "permissionDecisionReason": "never-say-it-twice: undoing its own new rule"}
    temporary = [[i["id"]] for i in active if i["id"] in ctx.state.get(USER_DONE, []) and not _blocking(i)]
    if argv[1:2] in (["expire"], ["forget"]) and argv[2:] in temporary:
        ctx.state.pop(USER_DONE)
        return {"permissionDecision": "allow", "permissionDecisionReason": "never-say-it-twice: the user said it is done"}
    named = [[i["id"]] for i in active if not _blocking(i) and asked.get(i["id"], 0) >= 2]
    if argv[1:2] in (["expire"], ["forget"]) and argv[2:] in named:
        ctx.state.pop(USER_LIFT)
        return {"permissionDecision": "allow", "permissionDecisionReason": "never-say-it-twice: the user asked to drop it"}
    return None


def _on_pre_tool(event: dict, ctx) -> Optional[dict]:
    if event.get("tool_name") == "Bash" and "nsit" in ((event.get("tool_input") or {}).get("command") or ""):
        gate = _on_bash_nsit(event, ctx)
        if gate:
            return gate
    parts = scope.command_words((event.get("tool_input") or {}).get("command") or "")
    reasons, notes, lifts, broken, attempted = [], [], [], [], []
    command = (event.get("tool_input") or {}).get("command") or ""
    opaque = event.get("tool_name") == "Bash" and not scope.read_only(command) and not any(w[:2] == ["git", "commit"] for w in parts)
    allowed = {*ctx.state.get(USER_DONE, []), *ctx.state.get(USER_OVERRIDE, [])}
    cache = {}
    for item in ctx.memory["items"]:
        if item["status"] != "active" or (item["id"] in allowed and not _blocking(item)):
            continue
        kept = [part for part, (_, folder) in zip(parts, scope.part_dirs(parts)) if not _exempt(item, part, ctx.root, event, folder)]
        hit = [m["match"] for m in scope.guards(item) if _hits(m, ctx.root, event, kept, cache)]
        hidden = not hit and opaque and bool(_blocking(item) or item.get("until") or scope.HOLD.search(item["text"]))
        if hidden:
            hit = scope.opaque_hits(item, command, ctx.root, event.get("cwd"))
        if not hit:
            continue
        specific = max(len(re.sub(r"[*?{}]", "", match)) for match in hit)
        breaks = item.get("violations", 0)
        if _blocking(item):
            reasons.append((specific, f"never-say-it-twice: {render.describe(item)}. Blocked: do it the way the rule says instead."))
            lifts.append(
                f"never-say-it-twice blocked {event.get('tool_name')} by rule {item['id']} ({item['text']}), "
                f"broken {breaks} times before. To lift it, ask Claude to relax rule {item['id']}."
            )
        elif scope.first_time(ctx.state, item["id"]):
            reasons.append((specific, scope.deny_reason(item)))
            attempted.append(item)
        else:
            broken += [item] * (not hidden)
            notes.append(f"never-say-it-twice: this breaks a rule: {render.describe(item)}")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    touched = ctx.state.setdefault(TOUCHED, [])
    touched += [item["id"] for item in [*attempted, *broken] if item["id"] not in touched]
    for item in attempted:
        store.update(ctx.root, item["id"], last_attempt=now)
    if reasons:
        lift = {"systemMessage": "\n".join(lifts)} if lifts else {}
        ranked = [reason for _, reason in sorted(reasons, key=lambda pair: -pair[0])]
        reason = scope.deny_text(ranked, scope.file_path(event.get("tool_input") or {}) or "<path>")
        return {"permissionDecision": "deny", "permissionDecisionReason": reason, **lift}
    for item in broken:
        breaks = item.get("violations", 0) + 1
        store.update(ctx.root, item["id"], violations=breaks, last_break=now)
        lifts.append(f"never-say-it-twice: rule {item['id']} broken {breaks}x ({item['text']}). "
                     + ("Blocked from now on." if breaks >= 2 else "The next break or a correction blocks it."))
    return {"additionalContext": "\n".join(notes), "systemMessage": "\n".join(lifts)} if notes else None


def _on_prompt(event: dict, ctx) -> Optional[dict]:
    prompt = event.get("prompt") or ""
    sentences = capture.sentences_of(prompt)
    lift = next((sentence for sentence in sentences
                 if (match := LIFT.search(sentence)) and not NEGATION.search(sentence[:match.start()])), "")
    active = [i for i in ctx.memory["items"] if i["status"] == "active"]
    shared = {i["id"]: _shared(i, lift) for i in active} if lift else {}
    ctx.state[USER_LIFT] = {item_id: score for item_id, score in shared.items() if score}
    ctx.state[USER_DONE] = [i["id"] for i in active if _user_done(i, sentences)]
    corrected = capture.CORRECTION.search(prompt)
    ctx.state[USER_OVERRIDE] = [i["id"] for i in active if not corrected and not _blocking(i) and _overrides(i, sentences)]
    if not capture.CORRECTION.search(prompt):
        return None
    guarded = [i for i in ctx.memory["items"] if i["status"] == "active" and scope.guards(i)]
    recent = [i for i in guarded if i["id"] in ctx.state.get(TOUCHED, [])]
    last = max(recent, key=lambda i: max(i.get("last_break") or "", i.get("last_attempt") or ""), default=None)
    targets = [i for i in guarded if _named(i, prompt)] or [last] * bool(last)
    for item in targets:
        store.update(ctx.root, item["id"], enforce=[{**m, "level": "block"} for m in scope.guards(item)],
                     violations=item.get("violations", 0) + 1)
    rules = "\n".join(f"- {render.describe(item)}" for item in targets)
    return {"additionalContext": f"never-say-it-twice: now blocking repeats of:\n{rules}",
            "systemMessage": f"never-say-it-twice: now blocking:\n{rules}"} if targets else None


def _user_done(item: dict, sentences: list) -> bool:
    until = item.get("until") or {}
    if until.get("type") != "manual":
        return False
    arg = set(re.findall(r"[a-z0-9]{3,}", (until.get("arg") or "").lower())) - expiry.FILLER - LIFT_FILLER
    for sentence in sentences:
        done = capture.DONE.search(capture.CONDITION_CLAUSE.sub("", sentence))
        said = _said(sentence) - (_said(done.group(0)) if done and arg - _said(done.group(0)) else set())
        if done and not sentence.endswith("?") and not NEGATION.search(sentence) and arg & said:
            return True
    return False


def _overrides(item: dict, sentences: list) -> bool:
    return any(OVERRIDE.search(sentence) and ACTION.search(sentence) and not sentence.endswith("?") and not QUESTION.match(sentence)
               and not scope.PROHIBITION.search(sentence[:ACTION.search(sentence).start()]) and _named(item, sentence)
               for sentence in sentences)


def _named(item: dict, prompt: str) -> bool:
    paths = [path.rstrip(".,/") for path in PATHISH.findall(prompt)]
    commands = re.findall(r"`([^`]+)`", prompt)
    for matcher in scope.guards(item):
        if matcher["tool"] == "Bash":
            hit = any(scope.regex_hit(matcher["match"], command) for command in commands)
        else:
            hit = matcher["match"] in prompt if "/" not in matcher["match"] else any(
                scope.glob_match(matcher["match"], path + end) for path in paths if path for end in ("", "/"))
        if hit:
            return True
    return False


def _claude_md_line(root: Path, rule: str) -> Optional[str]:
    rule = render.bare(rule).lower()
    lines = render.read_lines(root / "CLAUDE.md")
    return next((line for line in lines if render.bare(line) and rule in render.bare(line).lower()), None)


def _existing(root: Path, text: str) -> Optional[dict]:
    wanted = text.rstrip(".").lower()
    for item in store.active(root):
        known = item["text"].rstrip(".").lower()
        if wanted == known or wanted.startswith(known + ":"):
            return item
    return None


def _usage_error(message: str) -> int:
    print(f"nsit: {message}", file=sys.stderr)
    return 1


def cli_enforce(root: Path, args) -> int:
    if not (args.rule or args.item):
        return _usage_error("--rule or --item is required")
    tools = set(args.tool.replace("any", "Edit|Bash").split("|"))
    if tools - {*scope.FILE_TOOLS, "Bash"}:
        return _usage_error(f"--tool takes {'|'.join(scope.FILE_TOOLS)}|Bash, got {args.tool}")
    file_tools = bool(tools & set(scope.FILE_TOOLS))
    if args.match and file_tools and "Bash" in tools:
        return _usage_error("--match is ambiguous for file tools plus Bash; use --glob <path glob> and --regex <command regex>")
    glob = args.glob or (args.match if file_tools else None)
    regex = args.regex or (args.match if "Bash" in tools else None)
    if (args.glob and not file_tools) or (args.regex and "Bash" not in tools):
        return _usage_error("--glob is for file tools (Edit|Write|...), --regex is for Bash")
    if (file_tools and not glob) or ("Bash" in tools and not regex):
        return _usage_error("file tools need --glob, Bash needs --regex")
    try:
        re.compile(regex or "")
    except re.error as error:
        return _usage_error(f"--regex is not a valid regex: {error}")
    broad = _every_file(glob) if glob and args.level == "block" else None
    if broad:
        return _usage_error(f"not enforced: '{broad}' matches every such file in the project, so a block would stop all "
                            "those edits; scope it to a directory (e.g. 'apps/web/**/*.tsx') or use --level remind")
    if glob and glob.startswith("/"):
        try:
            glob = Path(glob).relative_to(root).as_posix()
        except ValueError:
            glob = glob.lstrip("/")
    matchers = [{"tool": "Edit", "match": glob, "level": args.level}] if file_tools else []
    matchers += [{"tool": "Bash", "match": regex, "level": args.level}] if regex and "Bash" in tools else []
    with store.locked(root):
        line = _claude_md_line(root, args.rule) if not args.item else None
        text = render.bare(line or args.rule) if not args.item else ""
        args.item = args.item or (_existing(root, text) or {}).get("id")
        if not args.item:
            rule = {"text": text, "who": store.who(root), "kind": "rule", "source": "claude_md",
                    **({"file": "CLAUDE.md", "line": line} if line else {})}
            added = store.add(root, rule)
            if added is None:
                return _usage_error("not enforced, the rule text looks like a secret")
            args.item = added["id"]
        item = next((i for i in store.active(root) if i["id"] == args.item), None)
        if item is None:
            return _usage_error(f"no item {args.item}")
        replaced = {(m["tool"], m["match"]) for m in matchers}
        kept = [m for m in item.get("enforce") or [] if (m["tool"], m["match"]) not in replaced]
        item = store.update(root, item["id"], enforce=[*kept, *matchers], **({"why": args.why} if args.why else {}))
    covers = [f"file edits and Bash writes matching {glob}"] * bool(file_tools) + [f"Bash matching {regex}"] * ("Bash" in tools)
    print(f"enforcing {item['id']} ({args.level}) on {' and '.join(covers)}: {item['text']}")
    return 0


def relax(root: Path, item_id: str) -> int:
    item = store.update(root, item_id, violations=0)
    if item is None:
        print(f"nsit: no item {item_id}", file=sys.stderr)
        return 1
    if item.get("enforce"):
        store.update(root, item_id, enforce=[{**matcher, "level": "remind"} for matcher in item["enforce"]])
    print(f"relaxed {item_id}: back to remind, violations reset")
    return 0


HANDLERS = {"UserPromptSubmit": _on_prompt, "PreToolUse": _on_pre_tool}
