from __future__ import annotations

import argparse
import os
import sys
from typing import List

from nsit import checks, doctor, enforce, expiry, failures, redact, render, scope, store

UNTIL_TYPES = ("date", "branch_merged", "path_exists", "path_absent", "text_absent", "manual")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="nsit")
    sub = parser.add_subparsers(dest="command", required=True)
    remember = sub.add_parser("remember")
    remember.add_argument("--text", required=True)
    remember.add_argument("--why", default="")
    remember.add_argument("--who")
    remember.add_argument("--scope-paths", nargs="+", default=[])
    remember.add_argument("--scope-task", nargs="+", default=[])
    remember.add_argument("--until-type", choices=UNTIL_TYPES)
    remember.add_argument("--until-arg", default="")
    remember.add_argument("--replace")
    sub.add_parser("list")
    for name in ("expire", "forget", "relax"):
        sub.add_parser(name).add_argument("id")
    sub.add_parser("why").add_argument("path")
    enforce = sub.add_parser("enforce", description="One call guards every file tool plus Bash writes to the glob.")
    enforce.add_argument("--rule", help="CLAUDE.md line (or part of it) the guard enforces")
    enforce.add_argument("--tool", required=True, help="Edit (all file tools and Bash writes), Bash, or Edit|Bash")
    enforce.add_argument("--match", help="glob for Edit, regex for Bash")
    enforce.add_argument("--glob", help="path glob for file tools, e.g. 'src/gen/**'")
    enforce.add_argument("--regex", help="command regex for Bash, e.g. '^npm '")
    enforce.add_argument("--level", choices=("remind", "block"), default="remind")
    enforce.add_argument("--why", default="")
    enforce.add_argument("--item")
    learn = sub.add_parser("learn")
    learn.add_argument("--bad", required=True)
    learn.add_argument("--good", required=True)
    learn.add_argument("--why", default="")
    learn.add_argument("--replace")
    sub.add_parser("doctor")
    check = sub.add_parser("check")
    check.add_argument("--install-hook", action="store_true")
    check.add_argument("--message-file")
    return parser


def _remember(root, args) -> int:
    root_str = str(root)
    raw = {
        "text": args.text,
        "why": args.why,
        "who": args.who or store.who(root),
        "scope": {"paths": [glob for arg in args.scope_paths for glob in arg.split(",") if glob], "commands": [],
                  "task": args.scope_task},
        "until": {"type": args.until_type, "arg": args.until_arg, "note": ""} if args.until_type else None,
    }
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
    item = store.add(root, fields)
    if item is None:
        print("nsit: not remembered, it still looks like a secret", file=sys.stderr)
        return 1
    matcher = enforce.suggest_matcher(item["text"])
    if matcher and not item.get("enforce"):
        store.update(root, item["id"], enforce=[matcher])
        print(f"guarding edits to {matcher['match']} (remind, escalates to block on repeats)")
    elif not item.get("enforce") and enforce.PROHIBIT.search(item["text"]):
        print(f"suggested guard: nsit enforce --item {item['id']} --tool Edit --glob '<path glob>'")
    target = render.target_for(item)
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
    except ValueError as error:
        print(f"nsit: {error}", file=sys.stderr)
        return 1
    rel = str(path.relative_to(root))
    store.update(root, item["id"], target=target, file=rel, line=render.line_for(item))
    if found is not None:
        replaced_file = str(found.path.relative_to(root))
        for old in store.list(root):
            if old["id"] != item["id"] and (old.get("file"), old.get("line")) == (replaced_file, found.line):
                store.update(root, old["id"], status="superseded", superseded_by=item["id"])
    print(f"remembered {item['id']} in {rel}: {render.line_for(item)}")
    return 0


def _end(root, item_id: str, status: str) -> int:
    with store.locked(root):
        item = store.update(root, item_id, status=status)
        if item is None:
            print(f"nsit: no item {item_id}", file=sys.stderr)
            return 1
        render.remove(root, item)
    print(f"{status} {item_id}: {item['text']}")
    return 0


def main(argv: List[str]) -> int:
    args = _parser().parse_args(argv)
    root = store.project_root(os.getcwd())
    if args.command == "remember":
        with store.locked(root):
            return _remember(root, args)
    if args.command == "list":
        for item in store.list(root):
            print(f"{item['id']}  {item['text']}: {item['why'] or 'no reason given'} ({item['who']}, {item['when']})")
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
    if args.command == "check":
        return checks.install_hook(root) if args.install_hook else checks.run(root, args.message_file)
    print(f"nsit {args.command}: not implemented yet", file=sys.stderr)
    return 2
