from __future__ import annotations

import contextlib
import io
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path
from typing import List, Optional, Tuple

from nsit import capture, cli, enforce, grammar, redact, render, scope, store

MODEL = "haiku"
CHILD_TIMEOUT_S = 8
JOIN_WAIT_S = 6
PROMPT_MAX = 4000
STATS = "scribe"
PENDING = "scribe_pending"
OFF = "scribe_off"
STANDING_SENT = "scribe_standing_sent"
KINDS = ("remember", "enforce", "expire", "override_once")
INTRO = """never-say-it-twice keeps this project's decisions on its own: its hooks record them from what the user says, so nothing needs recording by hand.
- Only when the user asks what is kept or why a rule applies: run `nsit list` or `nsit why <path>` as a command of its own."""
SYSTEM = """You keep a software project's memory. The user message is JSON: "prompt" (what the developer just typed to their coding assistant), "claude_md" (the project's instruction lines), "items" (kept rules with ids, conditions and guarded paths), "branches", "folders".
Return ops for lasting project knowledge stated in the prompt, and nothing else. Most prompts need no ops: then return {"ops": []}.

Ops:
- remember: a convention, decision, preference, ownership, the reason behind a habit, or a temporary hold that should still apply in a later session. text = the rule as one short imperative line (keep tool and path names); why = the reason the user gave, else ""; who = the named person the rule comes from, only if the prompt names them, else ""; durable = true only if it should outlive this task.
  - scope_paths: globs when it applies to one folder or file type only ("in the web app" -> "web/**", using folders); else [].
  - task: one or two keywords when it applies only to one kind of task (release notes, migrations); else [].
  - until_type and until_arg for a temporary rule: branch_merged + branch name (pick from branches when one matches), date + YYYY-MM-DD, path_exists or path_absent + path, tag_exists + tag, manual + the condition in a few words. Else until_type "none".
  - replaces: when the rule updates or contradicts a claude_md line or an item, that line copied exactly, or the item id; else "".
- enforce: the user corrects a repeated mistake ("I told you", "again"). id = the item it concerns, or rule = the claude_md line copied exactly; glob = the files it protects (like "src/gen/**") or regex = the commands it forbids.
- expire: the user says an item's condition is met, or asks to drop that rule. id = that item.
- override_once: the user explicitly says to do what an item forbids, just this time. id = that item.
Every op: quote = the exact words of the prompt that state it, copied character for character.
Not ops: the task itself and its details (what a function returns, a label, a color, which tests to run), questions, greetings, requests the user takes back ("never mind"), anything true only for this turn.
Never put a password, token, key or other credential value in any field: name the setting and where it lives instead."""
TEXT = {"type": "string"}
WORDS = {"type": "array", "items": TEXT}
SCHEMA = {"type": "object", "required": ["ops"], "properties": {"ops": {"type": "array", "items": {
    "type": "object", "required": ["kind", "quote"],
    "properties": {"kind": {"enum": list(KINDS)}, "quote": TEXT, "durable": {"type": "boolean"}, "text": TEXT, "why": TEXT,
                   "who": TEXT, "scope_paths": WORDS, "task": WORDS, "until_type": {"enum": ["none", *grammar.UNTIL_TYPES]},
                   "until_arg": TEXT, "replaces": TEXT, "id": TEXT, "rule": TEXT, "glob": TEXT, "regex": TEXT}}}}}
CLAUSE = re.compile(r"[,;:]|\s(?:-|because|since|so|but)\s")
CODE = re.compile(r"`|[\w.-]*/[\w.*/-]*|\b\w+\.[a-z]{1,4}\b|\w\(")
KEPT = re.compile(r"remembered (\w+) in (.+?)(?:: | \(store only\))")
joined_ms = 0


def _holds(items: List[dict]) -> bool:
    return any(item.get("until") or (scope.guards(item) and item.get("kind") != "lesson") for item in items)


def moment(prompt: str, state: dict, hold: bool) -> bool:
    if os.environ.get("NSIT_SCRIBE") == "all" or hold or state.get(enforce.TOUCHED):
        return True
    sentences = capture.sentences_of(prompt)
    if all(sentence.endswith("?") for sentence in sentences):
        return False
    words = prompt.split()
    if len(sentences) >= 2 or (len(words) >= 14 and CLAUSE.search(prompt)):
        return True
    return len(words) <= 12 and not CODE.search(prompt)


def context(root: Path, prompt: str, items: List[dict]) -> str:
    lines = [line for line in render.read_lines(root / "CLAUDE.md") if render.bare(line) and not line.startswith("<!--")]
    branches = (store.git(root, "for-each-ref", "--format=%(refname:short)", "refs/heads") or "").split()
    folders = sorted(path.name for path in root.iterdir() if path.is_dir() and not path.name.startswith("."))
    listed = [{"id": item["id"], "text": item["text"], "until": item.get("until"),
               "guards": [f"{m['match']} ({m['level']})" for m in scope.guards(item)]} for item in items[:30]]
    return json.dumps({"prompt": prompt[:PROMPT_MAX], "claude_md": lines[:60], "items": listed,
                       "branches": branches[:20], "folders": folders[:20]})


def call(payload: str) -> dict:
    binary = shutil.which("claude") or os.environ.get("CLAUDE_CODE_EXECPATH")
    result = {"ops": None, "ms": 0, "cost": 0.0, "error": "" if binary else "claude not found"}
    if not binary:
        return result
    env = dict(os.environ, NSIT_CHILD="1")
    env.pop("CLAUDE_CODE_PLUGIN_DIRS", None)
    start = time.monotonic()
    try:
        done = subprocess.run(
            [binary, "-p", "--model", MODEL, "--tools", "", "--setting-sources", "", "--no-session-persistence",
             "--strict-mcp-config", "--output-format", "json", "--json-schema", json.dumps(SCHEMA), "--system-prompt", SYSTEM],
            input=payload, capture_output=True, text=True, timeout=CHILD_TIMEOUT_S, cwd=tempfile.gettempdir(), env=env)
        out = json.loads(done.stdout or "{}")
        result["cost"] = float(out.get("total_cost_usd") or 0)
        result["ops"] = (out.get("structured_output") or {}).get("ops")
        if out.get("is_error") or not isinstance(result["ops"], list):
            result["error"] = "no structured output"
    except subprocess.TimeoutExpired:
        result["error"] = "timeout"
    except (OSError, ValueError, AttributeError) as error:
        result["error"] = type(error).__name__
    result["ms"] = int((time.monotonic() - start) * 1000)
    return result


def _norm(text: str) -> str:
    return " ".join(str(text).lower().split())


def verify(ops: list, prompt: str, items: List[dict]) -> Tuple[List[dict], int]:
    ids = {item["id"] for item in items}
    blocking = {item["id"] for item in items if enforce._blocking(item)}
    said = set(re.findall(r"[a-z]+", prompt.lower()))
    kept = []
    for op in ops:
        if not isinstance(op, dict) or op.get("kind") not in KINDS or len(_norm(op.get("quote", ""))) < 6:
            continue
        kind = op["kind"]
        valid = {"remember": bool(str(op.get("text") or "").strip()) and op.get("durable") is not False,
                 "enforce": op.get("id") in ids or bool(str(op.get("rule") or "").strip()),
                 "override_once": op.get("id") in ids - blocking}.get(kind, op.get("id") in ids)
        if not valid or _norm(op["quote"]) not in _norm(prompt):
            continue
        who = set(re.findall(r"[a-z]+", str(op.get("who") or "").lower())) - cli.WHO_FILLER
        if not who or not who <= said:
            op["who"] = ""
        kept.append(op)
    return kept, len(ops) - len(kept)


def _cli(root: Path, argv: List[str]) -> Tuple[int, str]:
    buffer, here = io.StringIO(), os.getcwd()
    try:
        os.chdir(root)
        with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
            code = cli.main(argv)
    except SystemExit as error:
        code = error.code if isinstance(error.code, int) else 2
    finally:
        os.chdir(here)
    return code, buffer.getvalue()


def _refused(out: str) -> str:
    first = next((line for line in out.splitlines() if line.strip()), "no reason given")
    return f"never-say-it-twice: not kept ({first.removeprefix('nsit: ')[:160]})"


def _remember(root: Path, op: dict, by_id: dict, created: List[str]) -> Tuple[bool, str]:
    text = op["text"].strip()
    argv = ["remember", "--text", text]
    argv += [arg for flag in ("why", "who") if str(op.get(flag) or "").strip() for arg in (f"--{flag}", op[flag].strip())]
    for glob in op.get("scope_paths") or []:
        glob = re.sub(r"^\./", "", str(glob).strip())
        if glob and not glob.startswith("/") and glob not in ("*", "**", "**/*"):
            argv += ["--scope-paths", glob]
    argv += [arg for word in op.get("task") or [] if str(word).strip() for arg in ("--scope-task", str(word).strip())]
    until, until_arg = op.get("until_type"), str(op.get("until_arg") or "").strip()
    if until in grammar.UNTIL_TYPES and (until_arg or until == "manual"):
        argv += ["--until-type", until, "--until-arg", until_arg]
    old = by_id.get(op.get("replaces") or "")
    line = old.get("line") if old else None
    if not old and str(op.get("replaces") or "").strip():
        with contextlib.suppress(LookupError):
            line = render.find(root, op["replaces"]).line
    argv += ["--replace", line] if line else []
    code, out = _cli(root, argv)
    kept = KEPT.search(out)
    if code or not kept:
        return False, _refused(out)
    if old and not line:
        _cli(root, ["expire", old["id"]])
    created.append(kept.group(1))
    return True, f"never-say-it-twice kept: {store.clip(text)} -> {kept.group(2)}"


def _enforce(root: Path, op: dict, by_id: dict) -> Tuple[bool, str]:
    item = by_id.get(op.get("id") or "")
    glob, regex = str(op.get("glob") or "").strip(), str(op.get("regex") or "").strip()
    if item and not (glob or regex):
        guards = scope.guards(item)
        if not guards:
            return False, "never-say-it-twice: not kept (no guard to raise)"
        store.update(root, item["id"], enforce=[{**m, "level": "block"} for m in guards], violations=item.get("violations", 0) + 1)
        return True, f"never-say-it-twice: now blocking: {item['text']}"
    if not (glob or regex):
        return False, "never-say-it-twice: not kept (no path or command to block)"
    target = ["--item", item["id"]] if item else ["--rule", op["rule"]]
    code, out = _cli(root, ["enforce", *target, "--tool", "Edit" if glob else "Bash",
                            "--glob" if glob else "--regex", glob or regex, "--level", "block"])
    return (False, _refused(out)) if code else (True, f"never-say-it-twice: now blocking: {item['text'] if item else op['rule']}")


def apply(root: Path, ops: List[dict], items: List[dict], state: Optional[dict]) -> Tuple[List[str], List[str], int]:
    by_id = {item["id"]: item for item in items}
    banners, created, applied = [], [], 0
    for op in ops:
        if op["kind"] == "remember":
            ok, banner = _remember(root, op, by_id, created)
        elif op["kind"] == "enforce":
            ok, banner = _enforce(root, op, by_id)
        elif op["kind"] == "expire":
            code, out = _cli(root, ["expire", op["id"]])
            ok, banner = (False, _refused(out)) if code else (True, f"never-say-it-twice expired: {by_id[op['id']]['text']}")
        elif state is not None:
            state.setdefault(enforce.USER_OVERRIDE, []).append(op["id"])
            ok, banner = True, f"never-say-it-twice: rule {op['id']} lifted for this turn, as asked"
        else:
            continue
        applied += ok
        banners.append(banner)
    return banners, created, applied


def _count(state: dict, **adds) -> None:
    stats = state.setdefault(STATS, {})
    for key, value in adds.items():
        stats[key] = stats.get(key, [] if isinstance(value, list) else 0) + value


def _save_stats(ctx) -> None:
    path = store.nsit_dir(ctx.root) / "scribe-stats.json"
    data = store.read_json(path, {})
    data[ctx.session_id] = ctx.state.get(STATS, {})
    store.write_json(path, data)


def _created(state: dict, ids: List[str]) -> None:
    state.setdefault(scope.SHOWN, []).extend(ids)
    state.setdefault(capture.CREATED, []).extend(ids)


def _result_path(root: Path, session_id: str) -> Path:
    return store.nsit_dir(root) / "state" / (re.sub(r"[^A-Za-z0-9_-]", "", session_id) + ".scribe")


def _fail(state: dict, error: str) -> str:
    state[OFF] = error
    _count(state, errors=1)
    return f"never-say-it-twice: scribe off ({error}); Claude records decisions with nsit for the rest of this session"


def _spawn(ctx, prompt: str, payload: str) -> None:
    token = secrets.token_hex(4)
    _result_path(ctx.root, ctx.session_id).unlink(missing_ok=True)
    worker = subprocess.Popen([sys.executable, "-m", "alt_scribe.scribe"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, start_new_session=True, cwd=str(ctx.root))
    worker.stdin.write(json.dumps({"root": str(ctx.root), "session_id": ctx.session_id, "token": token,
                                   "prompt": prompt, "payload": payload}).encode())
    worker.stdin.close()
    ctx.state[PENDING] = token


def _scribe(prompt: str, ctx, items: List[dict]) -> Optional[dict]:
    if ctx.state.get(OFF):
        if ctx.state.get(STANDING_SENT):
            return None
        ctx.state[STANDING_SENT] = True
        return {"additionalContext": capture.STANDING}
    hold = _holds(items)
    if not moment(prompt, ctx.state, hold):
        return None
    _count(ctx.state, gated=1, calls=1)
    payload = context(ctx.root, prompt, items)
    if not (hold or os.environ.get("NSIT_SCRIBE_MODE") == "sync"):
        _spawn(ctx, prompt, payload)
        return None
    result = call(payload)
    _count(ctx.state, sync=1, ms=[result["ms"]], cost=result["cost"])
    if result["error"]:
        ctx.state[STANDING_SENT] = True
        return {"systemMessage": _fail(ctx.state, result["error"]), "additionalContext": capture.STANDING}
    ops, dropped = verify(result["ops"], prompt, items)
    store.write_json(store._state_path(ctx.root, ctx.session_id), redact.scrub_obj(ctx.state, str(ctx.root)))
    banners, created, applied = apply(ctx.root, ops, items, ctx.state)
    _created(ctx.state, created)
    _count(ctx.state, applied=applied, dropped=dropped + len(ops) - applied)
    return {"systemMessage": "\n".join(banners), "additionalContext": "\n".join(banners)} if banners else None


def _on_prompt(event: dict, ctx) -> Optional[dict]:
    ctx.state[enforce.USER_DONE], ctx.state[enforce.USER_OVERRIDE], ctx.state[enforce.USER_LIFT] = [], [], {}
    _count(ctx.state, prompts=1)
    try:
        return _scribe(event.get("prompt") or "", ctx, [item for item in ctx.memory["items"] if item["status"] == "active"])
    finally:
        _save_stats(ctx)


def join(data: str) -> None:
    global joined_ms
    with contextlib.suppress(Exception):
        event = json.loads(data or "{}")
        root = store.project_root(event.get("cwd") or os.getcwd())
        session_id = event.get("session_id") or "nosession"
        if not store.read_json(store._state_path(root, session_id), {}).get(PENDING):
            return
        start, path = time.monotonic(), _result_path(root, session_id)
        while not path.exists() and time.monotonic() - start < JOIN_WAIT_S:
            time.sleep(0.05)
        joined_ms = int((time.monotonic() - start) * 1000)


def _learn(event: dict, ctx) -> List[str]:
    pair = ctx.state.get("pair")
    if not pair or ctx.state.get("learned") or event.get("stop_hook_active"):
        return []
    ctx.state["learned"] = True
    why = f"`{pair['bad']}` fails here" + (f" ({pair['error']})" if pair.get("error") else "")
    code, out = _cli(ctx.root, ["learn", "--bad", pair["bad"], "--good", pair["good"], "--why", why])
    kept = re.search(r"learned \w+ in (\S+?):", out)
    if code or not kept:
        return [_refused(out)]
    return [f"never-say-it-twice learned: use `{pair['good']}`, not `{pair['bad']}` -> {kept.group(1)}"]


def _on_stop(event: dict, ctx) -> Optional[dict]:
    banners = []
    token = ctx.state.pop(PENDING, None)
    if token:
        path = _result_path(ctx.root, ctx.session_id)
        result = store.read_json(path, {})
        path.unlink(missing_ok=True)
        _count(ctx.state, wait_ms=[joined_ms])
        if result.get("token") != token:
            _count(ctx.state, late=1)
        elif result.get("error"):
            _count(ctx.state, ms=[result.get("ms", 0)], cost=result.get("cost", 0.0))
            banners.append(_fail(ctx.state, result["error"]))
        else:
            _count(ctx.state, ms=[result["ms"]], cost=result["cost"], applied=result["applied"], dropped=result["dropped"])
            _created(ctx.state, result["created"])
            banners += result["banners"]
    banners += _learn(event, ctx)
    _save_stats(ctx)
    return {"systemMessage": "\n".join(banners)} if banners else None


def _on_start(event: dict, ctx) -> dict:
    items = capture._store_items(ctx)
    lines = [capture._item_line(item) for item in items[:capture.MAX_BRIEF_ITEMS]]
    return {"additionalContext": "\n".join([INTRO, *(["Active temporary or task-scoped rules:", *lines] if lines else [])])}


def worker() -> None:
    job = json.loads(sys.stdin.read())
    root = Path(job["root"])
    out = {"token": job["token"], "banners": [], "created": [], "applied": 0, "dropped": 0, "ms": 0, "cost": 0.0, "error": ""}
    try:
        result = call(job["payload"])
        out.update(ms=result["ms"], cost=result["cost"], error=result["error"])
        if not result["error"]:
            items = store.active(root)
            ops, dropped = verify(result["ops"], job["prompt"], items)
            out["banners"], out["created"], out["applied"] = apply(root, ops, items, None)
            out["dropped"] = dropped + len(ops) - out["applied"]
    except Exception:
        out["error"] = "worker crashed"
        store.log(root, traceback.format_exc())
    out["banners"] = [redact.scrub(banner, str(root)) for banner in out["banners"]]
    store.write_json(_result_path(root, job["session_id"]), out)


HANDLERS = {"SessionStart": _on_start, "UserPromptSubmit": _on_prompt, "Stop": _on_stop}

if __name__ == "__main__":
    worker()
