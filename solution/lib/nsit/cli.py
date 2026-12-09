from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import List

from nsit import capture, checks, doctor, enforce, expiry, failures, grammar, redact, render, scope, store

WHO_FILLER = {"from", "the", "in", "team", "of", "and", "at", "on", "our", "my", "for", "a", "an"}


def _remember(root, args) -> int:
    root_str = str(root)
    state = store.latest_state(root)
    said = state.get(capture.PROMPT_NAMES)
    named = {name for names in said or [] for name in names}
    words = set(re.findall(r"[a-z]+", (args.who or "").lower())) - WHO_FILLER
    asked = {capture.name_hash(state.get(capture.NAME_SALT, ""), word) for word in words}
    who = args.who if said is None or (asked and asked <= named) else None
    if args.who and not who:
        print(f"nsit: --who {args.who} dropped, the user's recent prompts do not name them; using the git user")
    raw = {
        "text": args.text,
        "why": args.why,
        "who": who or store.who(root),
        "scope": {"paths": [glob for arg in args.scope_paths for glob in re.split(r",(?![^{]*})", arg) if glob],
                  "commands": [], "task": args.scope_task},
        "until": {"type": args.until_type, "arg": args.until_arg, "note": ""} if args.until_type else None,
    }
    if any(redact.looks_like_credential(raw[key]) for key in ("text", "why")):
        print(f"nsit: {redact.CREDENTIAL_REASON}", file=sys.stderr)
        return 1
    fields = redact.scrub_obj(raw, root_str)
    if fields != raw:
        print("nsit: secret value removed; stored without it")
    warning = expiry.date_warning(args.until_arg) if args.until_type == "date" else None
    if warning:
        print(f"nsit: {warning}")
    if any(len(fields[key]) > store.TEXT_MAX for key in ("text", "why")):
        print(f"nsit: over {store.TEXT_MAX} chars, cut at a word; rerun with a shorter --text/--why and --replace the cut line")
    try:
        found = render.find(root, redact.scrub(args.replace, root_str)) if args.replace else None
    except LookupError as error:
        print(f"nsit: {error}", file=sys.stderr)
        return 1
    known = {old["id"] for old in store.load(root)["items"]}
    item = store.add(root, fields, replace=bool(args.replace))
    if item is None:
        print("nsit: not remembered, it still looks like a secret", file=sys.stderr)
        return 1
    matchers = enforce.suggest_matchers(item["text"], item["scope"]["paths"])
    if matchers and not item.get("enforce"):
        store.update(root, item["id"], enforce=matchers)
        print(f"guarding edits to {', '.join(m['match'] for m in matchers)} (remind, escalates to block on repeats)")
    elif not item.get("enforce") and scope.PROHIBIT.search(item["text"]):
        print(f"suggested guard: nsit enforce --item {item['id']} --tool Edit --glob '<path glob>'")
    target = render.target_for(item)
    if target == "rule_file" and root == Path.home().resolve():
        print("nsit: the project root is your home folder, where .claude/rules applies to every project; kept in the store only")
        target = "store_only"
    if target == "store_only":
        store.update(root, item["id"], target=target)
        print(f"remembered {item['id']} in .claude/nsit/memory.json (store only)")
        return 0
    render.remove(root, item)
    try:
        found = render.find(root, found.line) if found is not None else None
    except LookupError:
        found = None
    try:
        path = render.place(root, item, replace=found)
    except (OSError, ValueError) as error:
        if item["id"] not in known:
            store.discard(root, item["id"])
        print(f"nsit: {error}", file=sys.stderr)
        return 1
    rel = str(path.relative_to(root))
    store.update(root, item["id"], target=target, file=rel, line=render.line_for(item))
    if found is not None:
        store.supersede(root, str(found.path.relative_to(root)), found.line, item["id"])
    print(f"remembered {item['id']} in {rel}: {render.line_for(item)}")
    lost = render.dropped(found.line, item["text"]) if found is not None else []
    if lost:
        print(f"nsit: the replaced line also said: {'; '.join(lost)}; remember it again if it still applies")
    return 0


def _end(root, item_id: str, status: str) -> int:
    with store.locked(root):
        item = store.update(root, item_id, status=status)
        if item is None:
            print(f"nsit: no item {item_id}", file=sys.stderr)
            return 1
        location = (item.get("file"), item.get("line"))
        if not any((i.get("file"), i.get("line")) == location for i in store.active(root)):
            render.remove(root, item)
    print(f"{status} {item_id}: {item['text']}")
    return 0


def main(argv: List[str]) -> int:
    args = grammar.parser().parse_args(argv)
    root = store.project_root(os.getcwd())
    if args.command == "remember":
        with store.locked(root):
            return _remember(root, args)
    if args.command == "list":
        for item in store.active(root):
            print(f"{item['id']}  {render.describe(item)}")
        return 0
    if args.command == "expire":
        return _end(root, args.id, "expired")
    if args.command == "forget":
        return _end(root, args.id, "retired")
    if args.command == "why":
        return scope.why(root, args.path)
    if args.command == "enforce":
        return enforce.cli_enforce(root, args)
    if args.command == "relax":
        return enforce.relax(root, args.id)
    if args.command == "learn":
        return failures.learn(root, args)
    if args.command == "doctor":
        return doctor.run(root)
    return checks.install_hook(root) if args.install_hook else checks.run(root, args.message_file)
