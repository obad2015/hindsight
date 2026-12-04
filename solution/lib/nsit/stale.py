from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterator, List, Optional

from nsit import scope, store

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".claude"}
MAX_FILES, MAX_LINES, MAX_WALK = 30, 400, 5000
SHOWN = "stale_shown"
BACKTICK = re.compile(r"`([^`\n]+)`")
BARE_PATH = re.compile(r"(?<![\w`/.:~$-])((?:\.\.?/)?[\w.-]+(?:/[\w.-]+)+/?)")
NEGATED = re.compile(r"(?:\bnot|\bnever|\binstead of|\bavoid|\bno longer)\s*$", re.I)
PM_BUILTINS = {"install", "i", "add", "remove", "rm", "ci", "exec", "dlx", "why", "init", "create", "update", "up",
               "outdated", "publish", "link", "x", "audit", "list", "ls", "config", "help", "-v", "--version"}
MAKE_TARGET = re.compile(r"^([A-Za-z0-9_.-]+)\s*:(?!=)", re.M)
MOVE_TOOLS = ("mv", "git mv", "rm", "git rm", "rmdir")


@dataclass
class Ref:
    file: str
    line: int
    token: str
    base: Path
    command: bool


def instruction_files(root: Path) -> List[Path]:
    found = [root / "CLAUDE.md"] if (root / "CLAUDE.md").is_file() else []
    for dirpath, dirnames, filenames in os.walk(root):
        depth = len(Path(dirpath).relative_to(root).parts)
        dirnames[:] = [name for name in dirnames if name not in SKIP_DIRS and depth < 3]
        if depth and "CLAUDE.md" in filenames:
            found.append(Path(dirpath) / "CLAUDE.md")
    rules = root / ".claude" / "rules"
    found += sorted(rules.glob("*.md")) if rules.is_dir() else []
    return found[:MAX_FILES]


def _pathlike(token: str, base: Path, backticked: bool) -> bool:
    if "/" not in token or " " in token or "://" in token or re.search(r"[*?<>{}$~@:]", token):
        return False
    if token.startswith("/") or token.strip("./") == "":
        return False
    first = token.lstrip("./").split("/", 1)[0]
    anchored = (base / first).exists() or (base / token).exists()
    return anchored or (backticked and (token.endswith("/") or bool(re.search(r"\.\w{1,5}$", token))))


def _command(token: str) -> bool:
    return bool(re.match(r"(?:npm|pnpm|yarn|make|python3?\s+-m)\s+\S", token))


def refs(root: Path, path: Path) -> List[Ref]:
    rel = path.relative_to(root).as_posix()
    base = root if path.parent == root / ".claude" / "rules" else path.parent
    found = []
    try:
        lines = path.read_text(errors="replace").splitlines()[:MAX_LINES]
    except OSError:
        return []
    for number, line in enumerate(lines, 1):
        for match in BACKTICK.finditer(line):
            token = match.group(1).strip()
            if NEGATED.search(line[: match.start()]):
                continue
            if _command(token):
                found.append(Ref(rel, number, token, base, True))
            elif _pathlike(token, base, True):
                found.append(Ref(rel, number, token, base, False))
        bare = BACKTICK.sub(" ", line)
        found += [Ref(rel, number, m.group(1).rstrip("."), base, False) for m in BARE_PATH.finditer(bare)
                  if _pathlike(m.group(1).rstrip("."), base, False)]
    return found


def _exists(ref: Ref, root: Path) -> bool:
    return (ref.base / ref.token).exists() or (root / ref.token).exists()


def _nearest(ref: Ref, root: Path, name: str) -> Optional[Path]:
    return next((d / name for d in (ref.base, root) if (d / name).is_file()), None)


def command_problem(ref: Ref, root: Path) -> Optional[str]:
    words = ref.token.split()
    tool = words[0]
    if tool in ("npm", "pnpm", "yarn"):
        rest = words[1:]
        if rest[0] in ("run", "run-script") and len(rest) > 1:
            script = rest[1]
        elif tool == "npm" and rest[0] in ("test", "start", "t"):
            script = "test" if rest[0] == "t" else rest[0]
        elif tool != "npm" and rest[0] not in PM_BUILTINS and not rest[0].startswith("-"):
            script = rest[0]
        else:
            return None
        manifest = _nearest(ref, root, "package.json")
        if manifest is None:
            return "there is no package.json"
        try:
            scripts = json.loads(manifest.read_text()).get("scripts") or {}
        except (OSError, ValueError):
            return None
        return None if script in scripts else f"package.json has no `{script}` script"
    if tool == "make":
        target = next((word for word in words[1:] if not word.startswith("-") and "=" not in word), None)
        makefile = _nearest(ref, root, "Makefile")
        if makefile is None:
            return "there is no Makefile"
        if target is None:
            return None
        return None if target in MAKE_TARGET.findall(makefile.read_text(errors="replace")) else f"the Makefile has no `{target}` target"
    module = words[2] if len(words) > 2 else ""
    parts = module.split(".")
    if not parts[0] or not any((d / parts[0]).exists() or (d / f"{parts[0]}.py").exists() for d in (ref.base, root)):
        return None
    sub = "/".join(parts)
    if any((d / sub).exists() or (d / f"{sub}.py").exists() for d in (ref.base, root)):
        return None
    return f"module `{module}` no longer exists"


def _git_renames(root: Path) -> Dict[str, str]:
    renames: Dict[str, str] = {}
    for args in (["log", "--diff-filter=R", "-M", "--name-status", "-n", "50", "--format="],
                 ["diff", "--cached", "-M", "--name-status", "--diff-filter=R"]):
        try:
            out = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=2).stdout
        except (OSError, subprocess.SubprocessError):
            return renames
        for line in out.splitlines():
            parts = line.split("\t")
            if len(parts) == 3 and parts[0].startswith("R"):
                renames.setdefault(parts[1], parts[2])
    return renames


def _walk(root: Path) -> Iterator[Path]:
    seen = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if name not in SKIP_DIRS]
        for name in [*dirnames, *filenames]:
            seen += 1
            if seen > MAX_WALK:
                return
            yield Path(dirpath) / name


def _moved_to(token: str, root: Path, moves: Dict[str, str], snapshot: Dict[str, List[str]]) -> Optional[str]:
    old = token.lstrip("./").rstrip("/")
    renames = {**_git_renames(root), **moves}
    for src, dst in renames.items():
        src, dst = src.rstrip("/"), dst.rstrip("/")
        if src == old:
            return dst
        if src.startswith(old + "/") and dst.endswith(src[len(old):]):
            return dst[: len(dst) - len(src) + len(old)]
    children = set(snapshot.get(old, []))
    best, best_score = None, 0.0
    for path in _walk(root):
        rel = path.relative_to(root).as_posix()
        if path.name == Path(old).name and rel != old:
            return rel
        if children and path.is_dir() and not old.startswith(rel + "/"):
            score = len(children & set(os.listdir(path))) / len(children)
            if score > best_score:
                best, best_score = rel, score
    return best if best_score >= 0.5 else None


def _snapshot_path(root: Path) -> Path:
    return store.nsit_dir(root) / "paths.json"


def _load_snapshot(root: Path) -> Dict[str, List[str]]:
    try:
        return json.loads(_snapshot_path(root).read_text())
    except (OSError, ValueError):
        return {}


def scan(root: Path, state: dict, related: Optional[List[str]] = None, moves: Optional[Dict[str, str]] = None,
         files: Optional[List[Path]] = None, commands_only: bool = False) -> List[str]:
    snapshot = _load_snapshot(root)
    fresh = dict(snapshot)
    shown = state.setdefault(SHOWN, [])
    out = []
    for path in files if files is not None else instruction_files(root):
        for ref in refs(root, path):
            key = f"{ref.file}:{ref.token}"
            if ref.command:
                problem = command_problem(ref, root)
                if problem and key not in shown:
                    shown.append(key)
                    out.append(f"{ref.file} line {ref.line} says `{ref.token}` but {problem}.")
                continue
            norm = ref.token.lstrip("./").rstrip("/")
            if _exists(ref, root):
                if (root / norm).is_dir():
                    fresh[norm] = sorted(os.listdir(root / norm))[:20]
                continue
            if commands_only or key in shown:
                continue
            if related is not None and not any(norm == r or norm.startswith(r + "/") or r.startswith(norm + "/") for r in related):
                continue
            shown.append(key)
            new = _moved_to(ref.token, root, moves or {}, snapshot)
            hint = f" (moved to `{new}{'/' if ref.token.endswith('/') else ''}`?)" if new else ""
            out.append(f"{ref.file} line {ref.line} points at `{ref.token}` which no longer exists{hint}.")
    if fresh != snapshot:
        _snapshot_path(root).write_text(json.dumps(fresh))
    return out


def _nudge(lines: List[str]) -> Optional[dict]:
    if not lines:
        return None
    return {"additionalContext": "never-say-it-twice: stale instruction. " + " ".join(lines)
            + " Update that line now with Edit, in place: change only the stale part, add no new line."}


def _on_session_start(event: dict, ctx) -> Optional[dict]:
    return _nudge(scan(ctx.root, ctx.state))


def _moves(command: str, root: Path, cwd: Optional[str]) -> Dict[str, Optional[str]]:
    moves: Dict[str, Optional[str]] = {}
    for part in scope.subcommands(command):
        try:
            words = shlex.split(part)
        except ValueError:
            continue
        verb = next((tool for tool in MOVE_TOOLS if words[: len(tool.split())] == tool.split()), None)
        if verb is None:
            continue
        args = [scope.rel_path(root, cwd, word) for word in words[len(verb.split()):] if not word.startswith("-")]
        args = [arg for arg in args if arg]
        if verb.endswith("mv") and len(args) >= 2:
            dest = args[-1]
            for src in args[:-1]:
                inside = f"{dest}/{Path(src).name}"
                moves[src] = inside if (root / inside).exists() else dest
        else:
            moves.update({arg: None for arg in args})
    return moves


def _on_post_tool(event: dict, ctx) -> Optional[dict]:
    tool = event.get("tool_name")
    tool_input = event.get("tool_input") or {}
    if tool == "Bash":
        moves = _moves(tool_input.get("command") or "", ctx.root, event.get("cwd"))
        if not moves:
            return None
        known = {src: dst for src, dst in moves.items() if dst}
        return _nudge(scan(ctx.root, ctx.state, related=list(moves), moves=known))
    if tool not in scope.FILE_TOOLS or not scope.file_path(tool_input):
        return None
    rel = scope.rel_path(ctx.root, event.get("cwd"), scope.file_path(tool_input)) or ""
    if Path(rel).name in ("package.json", "Makefile"):
        return _nudge(scan(ctx.root, ctx.state, commands_only=True))
    target = ctx.root / rel
    if rel and target in instruction_files(ctx.root):
        return _nudge(scan(ctx.root, ctx.state, files=[target]))
    return None


HANDLERS = {"SessionStart": _on_session_start, "PostToolUse": _on_post_tool, "PostToolUseFailure": _on_post_tool}
