from __future__ import annotations

import functools
import json
import os
import sys
import traceback
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional

from nsit import capture, enforce, expiry, failures, redact, scope, stale, store

MODULES = (capture, scope, enforce, expiry, stale, failures)
DECISION_RANK = {"allow": 1, "ask": 2, "deny": 3}
Handler = Callable[[dict, "Ctx"], Optional[dict]]


@dataclass
class Ctx:
    root: Path
    session_id: str
    state: dict

    @functools.cached_property
    def who(self) -> str:
        return store.who(self.root)

    @functools.cached_property
    def memory(self) -> dict:
        return store.load(self.root)


def _session_start(event: dict, ctx: Ctx) -> None:
    store.prune_states(ctx.root)


def _session_end(event: dict, ctx: Ctx) -> None:
    store.delete_state(ctx.root, ctx.session_id)


CORE: Dict[str, Handler] = {"SessionStart": _session_start, "SessionEnd": _session_end}


def log(root: Optional[Path], message: str) -> None:
    if root is None:
        return
    try:
        path = store.nsit_dir(root) / "state" / "hook.log"
        path.parent.mkdir(exist_ok=True)
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with open(path, "a") as handle:
            handle.write(f"{stamp} {redact.scrub(message, str(root))}\n")
    except OSError:
        pass


def handlers_for(event_name: str) -> List[Handler]:
    found = [module.HANDLERS[event_name] for module in MODULES if event_name in module.HANDLERS]
    return [CORE[event_name], *found] if event_name in CORE else found


def merge(outputs: List[dict]) -> dict:
    contexts = [out["additionalContext"] for out in outputs if out.get("additionalContext")]
    messages = [out["systemMessage"] for out in outputs if out.get("systemMessage")]
    decisions = [out for out in outputs if out.get("permissionDecision") in DECISION_RANK]
    merged: dict = {}
    if contexts:
        merged["additionalContext"] = "\n\n".join(contexts)
    if messages:
        merged["systemMessage"] = "\n".join(messages)
    if decisions:
        top = max(DECISION_RANK[out["permissionDecision"]] for out in decisions)
        winners = [out for out in decisions if DECISION_RANK[out["permissionDecision"]] == top]
        merged["permissionDecision"] = winners[0]["permissionDecision"]
        merged["permissionDecisionReason"] = "\n".join(
            out["permissionDecisionReason"] for out in winners if out.get("permissionDecisionReason")
        )
    return merged


def to_hook_json(event_name: str, merged: dict) -> dict:
    out: dict = {}
    if "systemMessage" in merged:
        out["systemMessage"] = merged.pop("systemMessage")
    if merged:
        out["hookSpecificOutput"] = {"hookEventName": event_name, **merged}
    return out


def emit(out: dict, root: Optional[Path]) -> None:
    if not out:
        return
    text = json.dumps(redact.scrub_obj(out, str(root) if root else None))
    if redact.contains_secret(text):
        log(root, "dropped hook output: secret")
        return
    sys.stdout.write(text + "\n")


def run(event_name: str, event: dict, root: Path) -> None:
    session_id = event.get("session_id") or "nosession"
    outputs = []
    with store.session_state(root, session_id) as state:
        ctx = Ctx(root, session_id, state)
        for handler in handlers_for(event_name):
            try:
                outputs.append(handler(event, ctx) or {})
            except Exception:
                log(root, f"{event_name} {getattr(handler, '__module__', '')}: {traceback.format_exc()}")
    if os.environ.get("NSIT_DEBUG") == "1":
        log(root, f"{event_name} ok, {len(outputs)} handlers")
    emit(to_hook_json(event_name, merge(outputs)), root)


def main(argv: List[str]) -> int:
    root = None
    try:
        event_name = argv[1] if len(argv) > 1 else ""
        event = json.loads(sys.stdin.read() or "{}")
        root = store.project_root(event.get("cwd") or os.getcwd())
        run(event_name, event, root)
    except Exception:
        log(root, traceback.format_exc())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
