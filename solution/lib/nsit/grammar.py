from __future__ import annotations

import argparse

UNTIL_TYPES = ("date", "branch_merged", "path_exists", "path_absent", "tag_exists", "manual")


def parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="nsit")
    sub = parser.add_subparsers(dest="command", required=True)
    remember = sub.add_parser("remember")
    remember.add_argument("--text", required=True)
    remember.add_argument("--why", default="")
    remember.add_argument("--who")
    remember.add_argument("--scope-paths", nargs="+", action="extend", default=[])
    remember.add_argument("--scope-task", nargs="+", action="extend", default=[])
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
