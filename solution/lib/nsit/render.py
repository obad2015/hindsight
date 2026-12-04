from __future__ import annotations

import re
from pathlib import Path
from typing import List, Optional

START, END = "<!-- nsit:start -->", "<!-- nsit:end -->"


def line_for(item: dict) -> str:
    why = f": {item['why']}" if item.get("why") else ""
    return f"- {item['text']}{why} ({item['who']}, {item['when']})"


def target_for(item: dict) -> str:
    if item.get("until") or item["scope"]["task"]:
        return "store_only"
    return "rule_file" if item["scope"]["paths"] else "claude_md"


def _rule_file(root: Path, item: dict) -> Path:
    slug = "-".join(re.findall(r"[a-z0-9]+", item["text"].lower())[:5]) or item["id"]
    return root / ".claude" / "rules" / f"nsit-{slug}.md"


def _read_lines(path: Path) -> List[str]:
    return path.read_text().splitlines() if path.exists() else []


def _write_lines(path: Path, lines: List[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n")


def _find(lines: List[str], text: str) -> int:
    wanted = text.strip()
    for index, line in enumerate(lines):
        if line.strip() in (wanted, f"- {wanted}"):
            return index
    raise LookupError(f"line not found in CLAUDE.md: {wanted}")


def _add_to_claude_md(lines: List[str], line: str) -> None:
    if START not in lines:
        lines += ["", START, END] if lines else [START, END]
    lines.insert(lines.index(END), line)


def place(root: Path, item: dict, replace: Optional[str] = None) -> Path:
    line = line_for(item)
    claude_md = root / "CLAUDE.md"
    target = claude_md if target_for(item) == "claude_md" else _rule_file(root, item)
    if replace is not None:
        lines = _read_lines(claude_md)
        index = _find(lines, replace)
        if target == claude_md:
            lines[index] = line
            _write_lines(claude_md, lines)
            return target
        del lines[index]
        _write_lines(claude_md, lines)
    lines = _read_lines(target)
    if line not in lines:
        if target == claude_md:
            _add_to_claude_md(lines, line)
        else:
            lines = lines or ["---", "paths:", *[f'  - "{glob}"' for glob in item["scope"]["paths"]], "---", ""]
            lines.append(line)
        _write_lines(target, lines)
    return target


def remove(root: Path, item: dict) -> None:
    if not item.get("file") or not item.get("line"):
        return
    path = root / item["file"]
    lines = [line for line in _read_lines(path) if line != item["line"]]
    if path.name.startswith("nsit-") and not any(line.startswith("- ") for line in lines):
        path.unlink(missing_ok=True)
    elif path.exists():
        _write_lines(path, lines)
