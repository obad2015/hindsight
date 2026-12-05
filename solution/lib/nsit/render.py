from __future__ import annotations

import os
import re
import stat
import tempfile
import unicodedata
from pathlib import Path
from typing import List, NamedTuple, Optional, Tuple

from nsit import redact

START, END = "<!-- nsit:start -->", "<!-- nsit:end -->"
BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
MANAGED_SUFFIX = re.compile(r" \([^()]*, \d{4}-\d\d-\d\d\)$")
BOM = b"\xef\xbb\xbf"
ESCAPED = re.compile("[\udc80-\udcff]")


class Found(NamedTuple):
    path: Path
    index: int
    line: str


def line_for(item: dict) -> str:
    why = f": {item['why']}" if item.get("why") else ""
    text = item["text"].rstrip()
    return f"- {text if text.endswith('...') else text.rstrip('.')}{why} ({item['who']}, {item['when']})"


def describe(item: dict) -> str:
    why = f", why: {item['why']}" if item.get("why") else ""
    until = item.get("until") or {}
    condition = f"; until {until['type']} {until.get('arg', '')}".rstrip() if until.get("type") else ""
    task = f"; task {', '.join(item['scope']['task'])}" if item["scope"].get("task") else ""
    return f"{item['text']} ({item['who']}, {item['when']}{why}{condition}{task})"


def bare(line: str) -> str:
    return MANAGED_SUFFIX.sub("", BULLET.sub("", line).strip()).strip()


def dropped(old_line: str, new_text: str) -> List[str]:
    clauses = [part.strip() for part in re.split(r";\s+|(?<=[.!?])\s+", bare(old_line)) if part.strip()]
    kept = set(re.findall(r"[a-z0-9_-]{3,}", new_text.lower()))
    lost = []
    for clause in clauses if len(clauses) > 1 else ():
        words = set(re.findall(r"[a-z0-9_-]{3,}", clause.lower())) - {"and", "with", "the", "for", "use", "not"}
        if len(words & kept) * 2 < len(words):
            lost.append(clause)
    return lost


def target_for(item: dict) -> str:
    if item.get("until") or item["scope"]["task"]:
        return "store_only"
    return "rule_file" if item["scope"]["paths"] else "claude_md"


def _rule_file(root: Path, item: dict) -> Path:
    slug = "-".join(re.findall(r"[a-z0-9]+", item["text"].lower())[:5])
    return root / ".claude" / "rules" / f"nsit-{slug + '-' if slug else ''}{item['id']}.md"


def _decode(data: bytes) -> Tuple[str, str]:
    data = data[len(BOM):] if data.startswith(BOM) else data
    text = data.decode("utf-8", "surrogateescape")
    if ESCAPED.search(text) and not re.search("[^\x00-\x7f\udc80-\udcff]", text):
        return data.decode("latin-1"), "latin-1"
    return text, "utf-8"


def read_lines(path: Path) -> List[str]:
    if not path.is_file():
        return []
    lines = re.split(r"\r\n|\r|\n", _decode(path.read_bytes())[0])
    return lines[:-1] if lines[-1] == "" else lines


def _encoded(path: Path, lines: List[str]) -> bytes:
    data = path.read_bytes() if path.is_file() else b""
    text, codec = _decode(data)
    endings = re.findall(r"\r\n|\r|\n", text)
    newline = max(("\n", "\r\n", "\r"), key=endings.count)
    try:
        encoded = (newline.join(lines) + newline).encode(codec, "surrogateescape")
    except UnicodeEncodeError as error:
        raise ValueError(f"{path.name} is Latin-1 and cannot hold {error.object[error.start:error.end]!r}; not written") from None
    return BOM * data.startswith(BOM) + encoded


def _write_bytes(path: Path, encoded: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-nsit-")
    with os.fdopen(fd, "wb") as handle:
        handle.write(encoded)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def _write_lines(path: Path, lines: List[str]) -> None:
    _write_bytes(path, _encoded(path, lines))


def _rewrite(path: Path, lines: List[str]) -> None:
    if path.name.startswith("nsit-") and not any(line.startswith("- ") for line in lines):
        path.unlink(missing_ok=True)
    else:
        _write_lines(path, lines)


def _matches(line: str, wanted: str) -> bool:
    line, wanted = unicodedata.normalize("NFC", line), unicodedata.normalize("NFC", wanted)
    body = BULLET.sub("", line).strip()
    managed = bare(line)
    if wanted in (body.rstrip("."), managed.rstrip(".")):
        return True
    return managed != body and managed.startswith(wanted + ":")


def find(root: Path, text: str) -> Found:
    wanted = BULLET.sub("", text).strip().rstrip(".")
    for path in [root / "CLAUDE.md", *sorted((root / ".claude" / "rules").glob("*.md"))]:
        for index, line in enumerate(read_lines(path)):
            if wanted and _matches(line, wanted):
                return Found(path, index, line)
    raise LookupError(f"line not found in CLAUDE.md or .claude/rules: {wanted}")


def _add_to_claude_md(lines: List[str], line: str) -> None:
    if START not in lines:
        lines += ["", START, END] if lines else [START, END]
    elif END not in lines:
        lines.append(END)
    lines.insert(lines.index(END), line)


def place(root: Path, item: dict, replace: Optional[Found] = None) -> Path:
    line = line_for(item)
    if redact.contains_secret(line, str(root)):
        raise ValueError("line still holds a secret, not written")
    claude_md = root / "CLAUDE.md"
    target = claude_md if target_for(item) == "claude_md" else _rule_file(root, item)
    lines = read_lines(replace.path) if replace is not None else []
    replacing = replace is not None and lines[replace.index : replace.index + 1] == [replace.line]
    if replacing and replace.path == target == claude_md:
        lines[replace.index] = line
        _write_lines(target, lines)
        return target
    if target != claude_md:
        content = ["---", "paths:", *[f'  - "{glob}"' for glob in item["scope"]["paths"]], "---", "", line]
    else:
        content = read_lines(target)
        if line not in content:
            _add_to_claude_md(content, line)
    encoded = _encoded(target, content)
    if replacing:
        del lines[replace.index]
        _rewrite(replace.path, lines)
    _write_bytes(target, encoded)
    return target


def remove(root: Path, item: dict) -> None:
    if not item.get("file") or not item.get("line"):
        return
    path = root / item["file"]
    if path.exists():
        _rewrite(path, [line for line in read_lines(path) if line != item["line"]])
