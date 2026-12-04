from __future__ import annotations

import functools
import json
import os
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional

from nsit import capture, doctor, enforce, expiry, failures, redact, scope, stale, store

MODULES = (expiry, capture, scope, enforce, stale, failures, doctor)
DECISION_RANK = {"allow": 1, "ask": 2, "deny": 3}
TOP_LEVEL = ("systemMessage", "decision", "reason")
WITHHELD = "[never-say-it-twice: text withheld, it held a secret]"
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
    if any(out.get("decision") == "block" for out in outputs):
        merged["decision"] = "block"
        merged["reason"] = "\n".join(out["reason"] for out in outputs if out.get("decision") == "block" and out.get("reason"))
    if decisions:
        top = max(DECISION_RANK[out["permissionDecision"]] for out in decisions)
        winners = [out for out in decisions if DECISION_RANK[out["permissionDecision"]] == top]
        merged["permissionDecision"] = winners[0]["permissionDecision"]
        merged["permissionDecisionReason"] = "\n".join(
            out["permissionDecisionReason"] for out in winners if out.get("permissionDecisionReason")
        )
    return merged


def to_hook_json(event_name: str, merged: dict) -> dict:
    out = {key: merged.pop(key) for key in TOP_LEVEL if key in merged}
    if merged:
        out["hookSpecificOutput"] = {"hookEventName": event_name, **merged}
    return out


def _safe(obj, root: Optional[Path]):
    if isinstance(obj, str):
        text = redact.scrub(obj, str(root) if root else None)
        if redact.contains_secret(text, str(root) if root else None):
            store.log(root, "withheld hook output: secret")
            return WITHHELD
        return text
    if isinstance(obj, dict):
        return {key: _safe(value, root) for key, value in obj.items()}
    if isinstance(obj, list):
        return [_safe(value, root) for value in obj]
    return obj


def emit(out: dict, root: Optional[Path]) -> None:
    if out:
        sys.stdout.write(json.dumps(_safe(out, root)) + "\n")


def _handle(event_name: str, event: dict, ctx: Ctx) -> List[dict]:
    outputs = []
    for handler in handlers_for(event_name):
        try:
            outputs.append(handler(event, ctx) or {})
        except Exception:
            store.log(ctx.root, f"{event_name} {getattr(handler, '__module__', '')}: {traceback.format_exc()}")
    return outputs


def run(event_name: str, event: dict, root: Path) -> None:
    session_id = event.get("session_id") or "nosession"
    try:
        with store.session_state(root, session_id) as state:
            outputs = _handle(event_name, event, Ctx(root, session_id, state))
    except OSError:
        outputs = _handle(event_name, event, Ctx(root, session_id, {}))
        if event_name == "SessionStart":
            outputs.append({"systemMessage": f"never-say-it-twice: cannot write {root}/.claude/nsit, nothing new is kept"})
    if os.environ.get("NSIT_DEBUG") == "1":
        store.log(root, f"{event_name} ok, {len(outputs)} handlers")
    emit(to_hook_json(event_name, merge(outputs)), root)


def main(argv: List[str]) -> int:
    root = None
    try:
        event_name = argv[1] if len(argv) > 1 else ""
        event = json.loads(sys.stdin.read() or "{}")
        root = store.project_root(event.get("cwd") or os.getcwd())
        run(event_name, event, root)
    except Exception:
        store.log(root, traceback.format_exc())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
