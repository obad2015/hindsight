from __future__ import annotations

import argparse
import os
import sys
from typing import List

from nsit import redact, render, store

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
    enforce = sub.add_parser("enforce")
    enforce.add_argument("--rule", required=True)
    enforce.add_argument("--tool", required=True)
    enforce.add_argument("--match", required=True)
    enforce.add_argument("--level", choices=("remind", "block"), default="remind")
    learn = sub.add_parser("learn")
    learn.add_argument("--bad", required=True)
    learn.add_argument("--good", required=True)
    learn.add_argument("--why", default="")
    return parser


def _remember(root, args) -> int:
    root_str = str(root)
    fields = {
        "text": redact.scrub(args.text, root_str),
        "why": redact.scrub(args.why, root_str),
        "who": args.who or store.who(root),
        "scope": {"paths": args.scope_paths, "commands": [], "task": args.scope_task},
        "until": {"type": args.until_type, "arg": args.until_arg, "note": ""} if args.until_type else None,
    }
    if redact.contains_secret(fields["text"] + " " + fields["why"]):
        print("nsit: not remembered, it looks like a secret", file=sys.stderr)
        return 1
    item = store.add(root, fields)
    target = render.target_for(item)
    if target == "store_only":
        store.update(root, item["id"], target=target)
        print(f"remembered {item['id']} in .claude/nsit/memory.json (store only)")
        return 0
    render.remove(root, item)
    try:
        path = render.place(root, item, replace=args.replace)
    except LookupError as error:
        print(f"nsit: {error}", file=sys.stderr)
        return 1
    rel = str(path.relative_to(root))
    store.update(root, item["id"], target=target, file=rel, line=render.line_for(item))
    print(f"remembered {item['id']} in {rel}: {render.line_for(item)}")
    return 0


def _end(root, item_id: str, status: str) -> int:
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
    print(f"nsit {args.command}: not implemented yet", file=sys.stderr)
    return 2
