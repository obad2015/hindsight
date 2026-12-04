from __future__ import annotations

import functools
import math
import os
import re
from collections import Counter
from pathlib import Path
from typing import Dict, Optional, Tuple

R = "[REDACTED]"
NOT_REDACTED = r"(?!\[REDACTED)"
SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASS|AUTH")
KV_NAMES = r"(?:password|passwd|pwd|secret|token|api[_-]?key|auth|authorization|credentials?|private[_-]?key)"

PATTERNS: Tuple[Tuple["re.Pattern[str]", str], ...] = tuple(
    (re.compile(pattern), replacement)
    for pattern, replacement in (
        (r"-----BEGIN[A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END[A-Z ]*PRIVATE KEY-----|\Z)", R),
        (r"\b([a-z][a-z0-9+.-]*://)[^/\s:@]+:[^/\s@]+@", r"\1" + R + "@"),
        (r"sk-(?:ant-)?[A-Za-z0-9_-]{20,}", R),
        (r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|npm_[A-Za-z0-9]{30,})", R),
        (r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b", R),
        (r"\bxox[abprs]-[A-Za-z0-9-]{10,}", R),
        (r"https://hooks\.slack\.com/services/[A-Za-z0-9/]+", R),
        (r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*", R),
        (r"\b[rsp]k_(?:live|test)_[A-Za-z0-9]{10,}", R),
        (r"\bAIza[0-9A-Za-z_-]{35}", R),
        (r"(?i)(\bbearer\s+)" + NOT_REDACTED + r"[A-Za-z0-9._~+/=-]{16,}", r"\1" + R),
        (
            r"(?i)(\b[A-Za-z0-9_.-]*" + KV_NAMES + r"[\"']?\s*[:=]\s*[\"']?)" + NOT_REDACTED + r"[^\s\"',;]+",
            r"\1" + R,
        ),
        (
            r"(?i)(\b(?:password|passwd|pwd|token|secret|api[_ -]?key|credentials?|auth)\b\W{0,3}(?:\w+\W+){0,3}?(?:is|=|:|to)\s+)"
            + NOT_REDACTED
            + r"\S+",
            r"\1" + R,
        ),
    )
)
ENTROPY_CANDIDATE = re.compile(r"[A-Za-z0-9+/=_-]{24,}")


def _entropy(token: str) -> float:
    return -sum(n / len(token) * math.log2(n / len(token)) for n in Counter(token).values())


def _wordlike(part: str) -> bool:
    runs = re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|[0-9]+", part)
    return len(part) < 8 or len(part) / len(runs) >= 4


def _high_entropy(token: str) -> bool:
    if all(_wordlike(part) for part in re.split(r"[/_=+-]", token)):
        return False
    has_classes = any(c.islower() for c in token) and any(c.isupper() for c in token) and any(c.isdigit() for c in token)
    return has_classes and _entropy(token) > 4.0


@functools.lru_cache(maxsize=8)
def _known_values(project_root: Optional[str]) -> Dict[str, str]:
    values = {name: value for name, value in os.environ.items() if SECRET_NAME.search(name.upper())}
    if project_root:
        for env_file in sorted(Path(project_root).glob(".env*")):
            if env_file.suffix in (".example", ".sample", ".template") or not env_file.is_file():
                continue
            try:
                lines = env_file.read_text(errors="replace").splitlines()
            except OSError:
                continue
            for line in lines:
                name, sep, value = line.strip().removeprefix("export ").partition("=")
                if sep and not name.startswith("#"):
                    values[name.strip()] = value.strip().strip("\"'")
    return {name: value for name, value in values.items() if len(value) >= 6}


def scrub(text: str, project_root: Optional[str] = None) -> str:
    known = sorted(_known_values(project_root).items(), key=lambda kv: -len(kv[1]))
    for name, value in known:
        text = text.replace(value, f"[REDACTED:{name}]")
    for pattern, replacement in PATTERNS:
        text = pattern.sub(replacement, text)
    return ENTROPY_CANDIDATE.sub(lambda m: R if _high_entropy(m.group()) else m.group(), text)


def scrub_obj(obj, project_root: Optional[str] = None):
    if isinstance(obj, str):
        return scrub(obj, project_root)
    if isinstance(obj, dict):
        return {key: scrub_obj(value, project_root) for key, value in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [scrub_obj(value, project_root) for value in obj]
    return obj


def contains_secret(text: str) -> bool:
    if any(pattern.search(text) for pattern, _ in PATTERNS):
        return True
    return any(_high_entropy(m.group()) for m in ENTROPY_CANDIDATE.finditer(text))
