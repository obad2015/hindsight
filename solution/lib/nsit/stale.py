from __future__ import annotations

import copy
import json
import os
import re
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

from nsit import redact, scope, store

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".claude"}
MAX_FILES, MAX_LINES, MAX_WALK = 30, 2000, 5000
EXTENSIONS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".py", ".go", ".rs", ".md")
MAKEFILES = ("GNUmakefile", "makefile", "Makefile")
MAKE_DIR_FLAGS = ("-C", "-f", "--directory", "--file", "--makefile")
BACKTICK = re.compile(r"`([^`\n]+)`")
BARE_PATH = re.compile(r"(?<![\w`/.:~$-])((?:\.\.?/)?[\w.-]+(?:/[\w.-]+)+/?)")
PM_BUILTINS = {"install", "i", "add", "remove", "rm", "ci", "exec", "dlx", "why", "init", "create", "update", "up",
               "outdated", "publish", "link", "x", "audit", "list", "ls", "config", "help", "-v", "--version",
               "workspace", "workspaces", "global", "bin", "node"}
MAKE_TARGET = re.compile(r"^([A-Za-z0-9_.%/ -]+?)\s*::?(?!=)", re.M)
MAKE_INCLUDE = re.compile(r"^-?s?include\s", re.M)
OUTPUT_FLAG = re.compile(r"-[od]|--out[\w-]*")
MOVE_TOOLS = ("mv", "git mv", "rm", "git rm", "rmdir")
BANNER_LINES, REFLAG_SESSIONS = 3, 3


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
    fenced = False
    for number, line in enumerate(lines, 1):
        if line.lstrip().startswith(("```", "~~~")):
            fenced = not fenced
            continue
        if fenced:
            continue
        for match in BACKTICK.finditer(line):
            token = match.group(1).strip()
            if scope.NEGATED.search(line[: match.start()]):
                continue
            if _command(token):
                found.append(Ref(rel, number, token, base, True))
            elif _pathlike(token, base, True):
                found.append(Ref(rel, number, token, base, False))
            elif " " in token:
                words = token.split()
                found += [Ref(rel, number, word, base, False) for index, word in enumerate(words)
                          if not word.startswith("-") and not OUTPUT_FLAG.fullmatch(words[index - 1] if index else "")
                          and _pathlike(word, base, True)]
        bare = BACKTICK.sub(" ", line)
        found += [Ref(rel, number, m.group(1).rstrip("."), base, False) for m in BARE_PATH.finditer(bare)
                  if _pathlike(m.group(1).rstrip("."), base, False)]
    return found


def _rels(ref: Ref, root: Path) -> List[str]:
    out = []
    for base in (ref.base, root):
        try:
            rel = Path(os.path.normpath(base / ref.token)).relative_to(root).as_posix()
        except ValueError:
            continue
        if rel != "." and rel not in out:
            out.append(rel)
    return out


def _exists(root: Path, rel: str) -> bool:
    return (root / rel).exists() or any((root / f"{rel}{ext}").exists() for ext in EXTENSIONS)


def _nearest(ref: Ref, root: Path, *names: str) -> Optional[Path]:
    return next((d / name for d in (ref.base, root) for name in names if (d / name).is_file()), None)


def command_problem(ref: Ref, root: Path) -> Optional[str]:
    words = ref.token.split()
    tool = words[0]
    if tool in ("npm", "pnpm", "yarn"):
        rest = words[1:]
        if any(word.startswith("-") for word in rest[: rest.index("--") if "--" in rest else len(rest)]):
            return None
        if rest[0] in ("run", "run-script") and len(rest) > 1:
            script = rest[1]
        elif tool == "npm" and rest[0] in ("test", "start", "t"):
            script = "test" if rest[0] == "t" else rest[0]
        elif tool != "npm" and rest[0] not in PM_BUILTINS:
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
        if any(word.startswith(MAKE_DIR_FLAGS) for word in words[1:]):
            return None
        target = next((word for word in words[1:] if not word.startswith("-") and "=" not in word), None)
        makefile = _nearest(ref, root, *MAKEFILES)
        if makefile is None:
            return "there is no Makefile"
        text = makefile.read_text(errors="replace")
        targets = {name for line in MAKE_TARGET.findall(text) for name in line.split()}
        if target is None or target in targets or MAKE_INCLUDE.search(text) or any("%" in name for name in targets):
            return None
        return f"the Makefile has no `{target}` target"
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
        for line in _git_lines(root, *args):
            parts = line.split("\t")
            if len(parts) == 3 and parts[0].startswith("R"):
                renames.setdefault(parts[1], parts[2])
    untracked: Dict[str, List[str]] = {}
    for rel in _git_lines(root, "ls-files", "--others", "--exclude-standard"):
        untracked.setdefault(Path(rel).name, []).append(rel)
    for rel in _git_lines(root, "ls-files", "--deleted"):
        if len(untracked.get(Path(rel).name, [])) == 1:
            renames.setdefault(rel, untracked[Path(rel).name][0])
    return renames


def _git_lines(root: Path, *args: str) -> List[str]:
    return (store.git(root, "-c", "core.quotepath=off", *args) or "").splitlines()


def _gitignored(root: Path, rels: List[str]) -> set:
    if not rels:
        return set()
    ignored = store.git(root, "check-ignore", "--stdin", stdin="\n".join(rels + [f"{rel}/" for rel in rels]))
    return {line.rstrip("/") for line in (ignored or "").splitlines()}


@dataclass
class Tree:
    files: Dict[str, List[str]]
    dirs: Dict[str, set]


def _walk(root: Path) -> Tree:
    tree = Tree({}, {})
    seen = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [name for name in dirnames if name not in SKIP_DIRS]
        rel = Path(dirpath).relative_to(root).as_posix()
        tree.dirs[rel] = set(dirnames + filenames)
        for name in [*dirnames, *filenames]:
            tree.files.setdefault(name, []).append(name if rel == "." else f"{rel}/{name}")
        seen += len(dirnames) + len(filenames)
        if seen > MAX_WALK:
            break
    return tree


def _rename_target(old: str, renames: Dict[str, str]) -> Optional[str]:
    for src, dst in renames.items():
        src, dst = src.rstrip("/"), dst.rstrip("/")
        if src == old:
            return dst
        if src.startswith(old + "/") and dst.endswith(src[len(old):]):
            return dst[: len(dst) - len(src) + len(old)]
    return None


def _moved_to(old: str, renames: Dict[str, str], tree: Tree, snapshot: Dict[str, List[str]]) -> Optional[str]:
    renamed = _rename_target(old, renames)
    if renamed:
        return renamed
    parent = Path(old).parent
    same_name = [rel for rel in tree.files.get(Path(old).name, []) if rel != old]
    if len(same_name) == 1 and (Path(same_name[0]).parent.name == parent.name or Path(same_name[0]).parts[0] == Path(old).parts[0]):
        return same_name[0]
    children = set(snapshot.get(old, []))
    best, best_score = None, 0.0
    for rel, entries in tree.dirs.items() if children else ():
        if rel != "." and not old.startswith(rel + "/"):
            score = len(children & entries) / len(children)
            if score > best_score:
                best, best_score = rel, score
    return best if best_score >= 0.5 else None


def _load(root: Path) -> dict:
    try:
        data = json.loads((store.nsit_dir(root) / "stale.json").read_text())
    except (OSError, ValueError):
        data = {}
    return {"paths": data.get("paths", {}), "commands": data.get("commands", []), "flagged": data.get("flagged", {})}


def _hint(new: str, ref: Ref, root: Path) -> str:
    base = ref.base.relative_to(root).as_posix()
    shown = new[len(base) + 1:] if base != "." and new.startswith(base + "/") else new
    return f" (moved to `{shown}{'/' if ref.token.endswith('/') else ''}`?)"


def scan(root: Path, shown: List[str], related: Optional[List[str]] = None, moves: Optional[Dict[str, str]] = None,
         files: Optional[List[Path]] = None, commands_only: bool = False, save: bool = True) -> List[str]:
    saved = _load(root)
    data = copy.deepcopy(saved)
    snapshot = saved["paths"]
    out, missing = [], []
    for path in files if files is not None else instruction_files(root):
        for ref in refs(root, path):
            if redact.contains_secret(ref.token, str(root)):
                continue
            key = f"{ref.file}:{ref.token}"
            if ref.command:
                problem = command_problem(ref, root)
                if problem is None and ref.token not in data["commands"]:
                    data["commands"].append(ref.token)
                elif problem and ref.token in saved["commands"] and key not in shown:
                    shown.append(key)
                    out.append(f"{ref.file} line {ref.line} says `{ref.token}` but {problem}.")
                continue
            rels = _rels(ref, root)
            present = next((rel for rel in rels if _exists(root, rel)), None)
            if present:
                data["paths"][present] = sorted(os.listdir(root / present))[:20] if (root / present).is_dir() else []
                continue
            if commands_only or key in shown:
                continue
            if related is not None and not any(rel == r or rel.startswith(r + "/") or r.startswith(rel + "/") for rel in rels for r in related):
                continue
            missing.append((ref, key, rels))
    renames = {**_git_renames(root), **(moves or {})} if missing else {}
    ignored = _gitignored(root, [rel for _, _, rels in missing for rel in rels])
    head = set(_git_lines(root, "ls-tree", "-r", "--name-only", "HEAD")) if missing else set()
    head |= {parent.as_posix() for rel in head for parent in Path(rel).parents}
    tree = None
    for ref, key, rels in missing:
        known = [rel for rel in rels if rel in snapshot or _rename_target(rel, renames)
                 or any(rel + ext in head for ext in ("", *EXTENSIONS))]
        if not known or (related is None and any(rel in ignored for rel in rels)):
            continue
        tree = tree or _walk(root)
        shown.append(key)
        new = _moved_to(known[0], renames, tree, snapshot)
        out.append(f"{ref.file} line {ref.line} points at `{ref.token}` which no longer exists{_hint(new, ref, root) if new else ''}.")
    if save and data != saved:
        store.write_json(store.nsit_dir(root) / "stale.json", redact.scrub_obj(data, str(root)))
    return out


def _nudge(lines: List[str]) -> Optional[dict]:
    if not lines:
        return None
    shown = [line.replace(" line ", ":", 1).replace(" which no longer exists", "").rstrip(".") for line in lines]
    more = [f"{len(shown) - BANNER_LINES} more"] if len(shown) > BANNER_LINES else []
    return {"additionalContext": "never-say-it-twice: stale instruction. " + " ".join(lines)
            + " Update that line now with Edit, in place: change only the stale part, add no new line.",
            "systemMessage": "\n".join(f"never-say-it-twice: {line}" for line in shown[:BANNER_LINES] + more)}


def _shown(ctx) -> List[str]:
    return ctx.state.setdefault("stale_shown", [])


def _on_session_start(event: dict, ctx) -> Optional[dict]:
    shown = _shown(ctx)
    muted = [key for key, count in _load(ctx.root)["flagged"].items() if count >= REFLAG_SESSIONS and key not in shown]
    seen = shown + muted
    lines = scan(ctx.root, seen)
    fresh = seen[len(shown) + len(muted):]
    if fresh:
        data = _load(ctx.root)
        data["flagged"].update({key: data["flagged"].get(key, 0) + 1 for key in fresh})
        store.write_json(store.nsit_dir(ctx.root) / "stale.json", redact.scrub_obj(data, str(ctx.root)))
    shown += fresh
    return _nudge(lines)


def _moves(command: str, root: Path, cwd: Optional[str]) -> Dict[str, Optional[str]]:
    moves: Dict[str, Optional[str]] = {}
    try:
        shlex.split(command)
    except ValueError:
        return {}
    for words in scope.command_words(command):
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
        return _nudge(scan(ctx.root, _shown(ctx), related=list(moves), moves=known))
    if tool not in scope.FILE_TOOLS or not scope.file_path(tool_input):
        return None
    rel = scope.rel_path(ctx.root, event.get("cwd"), scope.file_path(tool_input)) or ""
    if Path(rel).name in ("package.json", *MAKEFILES):
        return _nudge(scan(ctx.root, _shown(ctx), commands_only=True))
    target = ctx.root / rel
    if (Path(rel).name == "CLAUDE.md" or rel.startswith(".claude/rules/")) and target in instruction_files(ctx.root):
        return _nudge(scan(ctx.root, _shown(ctx), files=[target]))
    return None


HANDLERS = {"SessionStart": _on_session_start, "PostToolUse": _on_post_tool, "PostToolUseFailure": _on_post_tool}
