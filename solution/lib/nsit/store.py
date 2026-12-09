from __future__ import annotations

import contextlib
import fcntl
import itertools
import json
import os
import re
import subprocess
import tempfile
import time
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Iterator, List, Optional

from nsit import redact

JACCARD_SAME = 0.8
TEXT_MAX = 240
FILLER = {"the", "a", "an", "all", "please", "always", "just", "for", "to", "in", "on", "of", "we", "our"}
NEGATION = re.compile(r"\b(?:never|don'?t|do not|no|stop|avoid|instead)\b", re.I)
LOG_MAX_BYTES = 256_000
_lock_depth = 0


def project_root(cwd: str) -> Path:
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    start = Path(env or cwd).resolve()
    home = Path.home().resolve()
    chain = list(itertools.takewhile(lambda folder: folder != home and folder not in home.parents, [start, *start.parents]))
    repos = [index for index, folder in enumerate(chain) if (folder / ".git").exists()]
    if env:
        chain = chain[: repos[0] + 1 if repos else 1]
    outer, near = (repos[-1] + 1, repos[0] + 1) if repos else (None, None)
    found = next((folder for folder in chain[:outer] if (folder / ".claude" / "nsit").is_dir()), None)
    if found or env:
        return found or start
    marked = [folder for folder in chain[:near] if (folder / "CLAUDE.md").exists() or (folder / ".git").exists()]
    return marked[-1] if marked else start


def git(root: Path, *args: str, timeout: float = 2, stdin: Optional[str] = None) -> Optional[str]:
    try:
        done = subprocess.run(["git", "-C", str(root), *args], input=stdin, capture_output=True, text=True, errors="replace", timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def who(root: Path) -> str:
    return (git(root, "config", "user.name") or "").strip() or os.environ.get("USER") or "user"


def nsit_dir(root: Path) -> Path:
    path = root / ".claude" / "nsit"
    if not path.is_dir():
        path.mkdir(parents=True, exist_ok=True)
        (path / ".gitignore").write_text("*\n")
    return path


def log(root: Optional[Path], message: str) -> None:
    if root is None:
        return
    try:
        path = nsit_dir(root) / "state" / "hook.log"
        path.parent.mkdir(exist_ok=True)
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with open(path, "a") as handle:
            handle.write(f"{stamp} {redact.scrub(message, str(root))}\n")
    except Exception:
        pass


@contextlib.contextmanager
def locked(root: Path) -> Iterator[None]:
    global _lock_depth
    if _lock_depth:
        _lock_depth += 1
        try:
            yield
        finally:
            _lock_depth -= 1
        return
    with open(nsit_dir(root) / ".lock", "w") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        _lock_depth = 1
        try:
            yield
        finally:
            _lock_depth = 0
            fcntl.flock(lock_file, fcntl.LOCK_UN)


def read_json(path: Path, default: dict) -> dict:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    with os.fdopen(fd, "w") as handle:
        json.dump(data, handle, indent=2)
    os.replace(tmp, path)


def load(root: Path) -> dict:
    return read_json(root / ".claude" / "nsit" / "memory.json", {"version": 1, "items": []})


def save(root: Path, data: dict) -> None:
    data = redact.scrub_obj(data, str(root))
    kept = [item for item in data["items"] if redact.scrub_obj(item, str(root)) == item]
    if len(kept) < len(data["items"]):
        log(root, "dropped memory item: secret")
    data["items"] = kept
    with locked(root):
        write_json(nsit_dir(root) / "memory.json", data)


def clip(text: str) -> str:
    if len(text) <= TEXT_MAX:
        return text
    return text[: TEXT_MAX - 3].rsplit(" ", 1)[0].rstrip(" ,;:.") + "..."


def tokens(text: str) -> set:
    return {word.strip("./-") for word in re.findall(r"[a-z0-9_./-]+", text.lower())} - FILLER - {""}


def similar(a: str, b: str) -> bool:
    small, large = sorted((tokens(a), tokens(b)), key=len)
    if not large:
        return False
    return len(small & large) / len(small | large) >= JACCARD_SAME or (len(small) >= 2 and small <= large)


def polarity(text: str) -> set:
    return {re.sub(r"do not|dont", "don't", word.lower()) for word in NEGATION.findall(text)}


def _same(existing: dict, new: dict) -> bool:
    return (
        existing["status"] == "active"
        and similar(existing["text"], new["text"])
        and polarity(existing["text"]) == polarity(new["text"])
        and existing["scope"] == new["scope"]
        and all((existing["until"] or {}).get(key) == (new["until"] or {}).get(key) for key in ("type", "arg"))
    )


def add(root: Path, item: dict, replace: bool = False) -> Optional[dict]:
    with locked(root):
        data = load(root)
        today = date.today().isoformat()
        new = {
            "id": uuid.uuid4().hex[:8],
            "why": "",
            "who": "user",
            "when": today,
            "session": "",
            "kind": "decision",
            "status": "active",
            "scope": {"paths": [], "commands": [], "task": []},
            "until": None,
            "anchors": [],
            "enforce": None,
            "target": "store_only",
            "file": None,
            "line": None,
            "source": "claude",
            "hits": 0,
            "violations": 0,
            "superseded_by": None,
            **item,
        }
        new = redact.scrub_obj(new, str(root))
        if redact.scrub_obj(new, str(root)) != new:
            log(root, "dropped memory item: secret")
            return None
        clipped = clip(new["text"]) != new["text"]
        new["text"], new["why"] = clip(new["text"]), clip(new["why"])
        for existing in data["items"]:
            if not clipped and _same(existing, new):
                existing["hits"] += 1
                existing["when"] = today
                existing["why"] = (replace and new["why"]) or existing["why"] or new["why"]
                save(root, data)
                return existing
        data["items"].append(new)
        save(root, data)
        return new


def update(root: Path, item_id: str, **fields) -> Optional[dict]:
    with locked(root):
        data = load(root)
        for item in data["items"]:
            if item["id"] == item_id:
                item.update(fields, **{key: clip(fields[key]) for key in ("text", "why") if key in fields})
                save(root, data)
                return item
    return None


def discard(root: Path, item_id: str) -> None:
    with locked(root):
        data = load(root)
        data["items"] = [item for item in data["items"] if item["id"] != item_id]
        save(root, data)


def supersede(root: Path, file: str, line: str, new_id: str) -> None:
    for old in active(root):
        if old["id"] != new_id and (old.get("file"), old.get("line")) == (file, line):
            update(root, old["id"], status="superseded", superseded_by=new_id)


def active(root: Path) -> List[dict]:
    return [item for item in load(root)["items"] if item["status"] == "active"]


def _state_path(root: Path, session_id: str) -> Path:
    return nsit_dir(root) / "state" / (re.sub(r"[^A-Za-z0-9_-]", "", session_id) + ".json")


@contextlib.contextmanager
def session_state(root: Path, session_id: str) -> Iterator[dict]:
    with locked(root):
        path = _state_path(root, session_id)
        state = read_json(path, {})
        before = json.dumps(state, sort_keys=True)
        yield state
        if json.dumps(state, sort_keys=True) != before:
            clean = redact.scrub_obj(state, str(root))
            kept = {key: value for key, value in clean.items() if redact.scrub_obj(value, str(root)) == value}
            if len(kept) < len(clean):
                log(root, "dropped session state: secret")
            write_json(path, kept)


def latest_state(root: Path) -> dict:
    try:
        paths = sorted((nsit_dir(root) / "state").glob("*.json"), key=lambda path: path.stat().st_mtime)
    except OSError:
        return {}
    return read_json(paths[-1], {}) if paths else {}


def delete_state(root: Path, session_id: str) -> None:
    _state_path(root, session_id).unlink(missing_ok=True)


def prune_states(root: Path, max_age_s: int = 86400) -> None:
    state_dir = root / ".claude" / "nsit" / "state"
    for path in state_dir.glob("*.json") if state_dir.is_dir() else ():
        if time.time() - path.stat().st_mtime > max_age_s:
            path.unlink(missing_ok=True)
    log_path = state_dir / "hook.log"
    if log_path.is_file() and log_path.stat().st_size > LOG_MAX_BYTES:
        log_path.unlink(missing_ok=True)
