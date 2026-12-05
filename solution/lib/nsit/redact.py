from __future__ import annotations

import functools
import math
import os
import re
from collections import Counter
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple, Union

R = "[REDACTED]"
NOT_REDACTED = r"(?!\[REDACTED)"
SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASS|AUTH")
PLAIN_VALUE = re.compile(r"[A-Za-z_-]+|\d+")
KEY_NAMES = r"(?:api|access|deploy|secret|private|signing|encryption|master)[_ -]?key"
KV_NAMES = r"(?:password|passwd|pwd|(?<![a-z])pass(?![a-z])|secret|token|" + KEY_NAMES + r"|auth|authorization|credentials?)"
PROSE_NAMES = r"(?:password|passwd|pwd|token|secret|" + KEY_NAMES + r"|key|credentials?|auth)"
LETTER_NAMES = r"(?:password|passphrase|pass|pin|access code|invite (?:key|code)|key|secret)"
COMMON_WORDS = {
    "required", "deprecated", "optional", "mandatory", "generated", "available", "provided", "included", "rotating",
    "configured", "encrypted", "hardcoded", "somewhere", "elsewhere", "different", "unchanged", "separate", "temporary",
    "documented", "something", "personal", "important", "supposed", "expiring", "disabled", "readonly",
    "length", "monthly", "weekly", "daily", "hourly", "yearly", "nightly", "strength", "rhythm", "expire", "expires", "admin",
    "broken", "slow", "down", "wrong", "stale", "default", "unknown", "none", "null", "true", "false", "1password", "keychain",
    "ssm", "doppler", "sops", "bitwarden",
}
WORD_ENDINGS = ("tion", "tions", "ment", "ments", "ness", "able", "ible", "ity", "ance", "ence", "ings", "ized", "ised", "ers")
LOGIN_NAMES = r"(?:login|user(?:name)?|admin|credentials?|password|account)"
QUOTED = r"\"[^\"\n]*\"|'[^'\n]*'"
PLACEHOLDER = re.compile(r"(?i)<[^<>]*>?|\$\{?\w+\}?|\.{3,}|\*{3,}|x{3,}|changeme|your[-_][\w-]+")
CREDENTIAL_NOUNS = (
    r"(?:api|access|secret|private|wi-?fi|deploy|signing|license)[ _-]?keys?|pass(?:words?|wd|phrase|code)|pwd?|credentials?|creds"
)
SECRET_NOUN = (
    r"(?<![\w-])(?:" + CREDENTIAL_NOUNS + r"|pass|pin|tokens?|secrets?|keys?|logins?|dsn|webhook(?:\s+url)?|"
    r"(?:connection|conn)\s+string|database\s+url)(?![\w-])"
)
STRONG_NOUN = re.compile(r"(?i)password|pw|pin|secret|passphrase")
CONNECTOR = r"(?:\s+(?:is|was|are)\s+|\s*[-=]>\s*|\s*[:=]\s*|\s+set\s+to\s+)"
CREDENTIAL_REASON = "this looks like it contains a credential value; record only where it lives (e.g. 'in 1Password' or 'env DB_URL')"
VERB_BEFORE = re.compile(r"(?i)\b(?:must|should|to|will|can|cannot|can['’]t|don['’]t|doesn['’]t|did|didn['’]t|we|they|you|i|always|never)\s+$")
NOUN_VALUE = r"(" + QUOTED + r"|(?=[^\s\"'`,;]*[A-Za-z0-9])[^\s\"'`,;]+)"
STOPWORDS = {
    "is", "the", "a", "required", "missing", "set", "unset", "stored", "rotated", "managed", "configured", "needed", "empty",
    "expired", "invalid", "in", "from", "via", "env", "environment", "variable", "file", "vault", "manager", "below", "above",
    "here", "there", "same", "an", "to", "of", "for", "and", "or", "with", "at", "on", "by", "as", "it", "its", "was", "are",
    "be", "has", "have", "never", "not", "no", "value", "values", "name", "names", "field",
}
CLI_SECRET_FLAGS = (
    r"\bsshpass\b[^\n|;&]*?\s-[pP]\s*",
    r"\bredis-cli\b[^\n|;&]*?\s-a\s*",
    r"\b(?:docker|podman|helm|nerdctl)\b[^\n|;&]*?\blogin\b[^\n|;&]*?\s-p\s*",
    r"\bl?ftp\b[^\n|;&]*?\s-u\s*[^\s,]+,",
    r"\bzip\b[^\n|;&]*?\s-P\s*",
    r"\b7za?\b[^\n|;&]*?\s-p(?=\S)",
    r"\s-(?:src|dest)?(?:store|key)pass\s+",
)
ENV_SKIP_DIRS = {"node_modules", ".git"}
ENV_MAX_DEPTH = 3


def _redact_value(prefix: str, value: str) -> str:
    quoted = value[:1] in "\"'" and len(value) > 1
    inner = value[1:-1] if quoted else value
    if not inner or inner.startswith("[REDACTED") or PLACEHOLDER.fullmatch(inner):
        return prefix + value
    return prefix + (value[0] + R + value[0] if quoted else R)


def _secretish(value: str) -> bool:
    return (
        len(value) >= 6
        and bool(re.search(r"[0-9!@#$%^&*+=/~|\\<>{}]", value))
        and not re.fullmatch(r"[A-Z][A-Z0-9_]*|(?:~|\.|\$)?/.*|\$.*", value)
    )


def _prose(match: "re.Match[str]") -> str:
    prefix, value = match.group(1), match.group(2)
    if value[:1] in "\"'":
        return _redact_value(prefix, value)
    core = value.rstrip(".!?:)")
    return prefix + R + value[len(core) :] if _secretish(core) and not core.startswith("[REDACTED") else match.group(0)


def _letters(match: "re.Match[str]") -> str:
    word = match.group(2).lower()
    if word in COMMON_WORDS or word.endswith(("ed", "ing", "ly")):
        return match.group(0)
    return _redact_value(match.group(1), match.group(2))


def _random(value: str) -> bool:
    vowels = sum(letter in "aeiou" for letter in value.lower())
    random = re.search(r"[^aeiou]{5}", value.lower()) or vowels * 5 < len(value) or re.search(r"[a-z][A-Z]", value)
    word = value.lower()
    return bool(random) and not word.endswith(WORD_ENDINGS + ("ly",)) and word not in COMMON_WORDS


def _verb(match: "re.Match[str]") -> bool:
    return bool(re.match(r"(?i)(?:pass|pin)\b", match.group(1)) and VERB_BEFORE.search(match.string, 0, match.start()))


def _bare_letters(match: "re.Match[str]") -> str:
    value = match.group(2)
    if (value.isalpha() and len(value) < 12) or not re.search(r"[A-Za-z]", value) or _verb(match):
        return match.group(0)
    return _letters(match) if _random(value) else match.group(0)


def _noun_value(match: "re.Match[str]") -> str:
    prefix, value = match.group(1), match.group(2)
    if _verb(match):
        return match.group(0)
    if value[:1] in "\"'":
        return _redact_value(prefix, value)
    core = value.rstrip(".!?:)")
    word = re.fullmatch(r"[a-z]+(?:ed|ing|ly)", core) and not _random(core)
    opaque = _high_entropy(core) or any(
        len(part) > 16 and re.search(r"[a-z]", part) and re.search(r"[A-Z]", part) and re.search(r"\d", part)
        for part in core.split("/")
    )
    location = not opaque and re.fullmatch(r"[A-Za-z]{1,3}|\d{1,3}|[A-Z][A-Z0-9]*_[A-Z0-9_]*|[~.]?/[\w./-]*|\.[\w.-]+", core)
    if core.lower() in STOPWORDS | COMMON_WORDS or word or location or core.startswith("[REDACTED") or PLACEHOLDER.fullmatch(core):
        return match.group(0)
    return prefix + R + value[len(core) :]


def _shaped_noun_value(match: "re.Match[str]") -> str:
    value = match.group(2).strip("\"'").rstrip(".!?:)")
    if re.match(r"\s+(?:is|are|was|were)\b", match.string[match.end() :]):
        return match.group(0)
    strong = STRONG_NOUN.fullmatch(match.group(1).strip()) and re.fullmatch(r"[A-Z][a-z]+\w*", value)
    shaped = re.fullmatch(r"\d{4,}|[a-z]+(?:-[a-z]+){2,}", value) or re.search(r"[!@#$%^&*+=~|\\<>{}]", value) or strong
    if shaped or (len(value) >= 6 and (re.search(r"\d", value) and re.search(r"[A-Za-z]", value) or _random(value))):
        return _noun_value(match)
    return match.group(0)


def _always(match: "re.Match[str]") -> str:
    return _redact_value(match.group(1), match.group(2))


GATE = tuple(
    re.compile(pattern)
    for pattern in (
        r"(?i)(" + SECRET_NOUN + r"\s+for\b[^.\n]{0,40}?\s(?:is|=|:)\s*)" + NOUN_VALUE,
        r"(?i)(" + SECRET_NOUN + CONNECTOR + ")" + NOUN_VALUE,
        r"(?i)(\b(?:with|use)\s+)" + NOUN_VALUE
        + r"(?=\s+(?:as|for)\s+(?:(?:the|a|an|my|our|your)\s+)?(?:\w+\s+)?" + SECRET_NOUN + ")",
    )
)
BARE_GATE = re.compile(
    r"(?i)(" + SECRET_NOUN + r"\s+)([^\s\"'`,;:.!?()]{6,})(?=\s*(?:[.,;:!?()]|$)|\s+(?:so|and|but|then|please|thanks)\b)"
)
KNOWN_WORDS = {
    "header", "handler", "payload", "button", "screen", "expiry", "prefix", "format", "policy", "values", "storage", "string",
    "provider", "endpoint", "refresh", "server", "service", "config", "parser", "schema", "prompt", "cache", "tokens", "secrets",
    "github", "gitlab", "docker", "postgres", "google", "amazon", "safari", "chrome", "firefox", "stripe", "heroku", "vercel",
    "jenkins", "python", "windows", "oauth2", "sha256", "base64", "andrew", "robert", "michael", "daniel", "thomas", "sophie",
}
PATTERNS: Tuple[Tuple["re.Pattern[str]", Union[str, Callable[["re.Match[str]"], str]]], ...] = tuple(
    (re.compile(pattern), replacement)
    for pattern, replacement in (
        (r"-----BEGIN[A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END[A-Z ]*PRIVATE KEY-----|\Z)", R),
        (r"\b([a-z][a-z0-9+.-]*://)[^/\s:@]+:[^/\s@]+@", r"\1" + R + "@"),
        (r"sk-(?:ant-)?[A-Za-z0-9_-]{20,}", R),
        (r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|npm_[A-Za-z0-9]{30,}|glpat-[A-Za-z0-9_-]{20,})", R),
        (r"\bSG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}", R),
        (r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b", R),
        (r"\bxox[abprs]-[A-Za-z0-9-]{10,}", R),
        (r"https://hooks\.slack\.com/services/[A-Za-z0-9/]+", R),
        (r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*", R),
        (r"\b[rsp]k_(?:live|test)_[A-Za-z0-9]{10,}", R),
        (r"\bAIza[0-9A-Za-z_-]{35}", R),
        (r"(?i)(\bbearer\s+)" + NOT_REDACTED + r"[A-Za-z0-9._~+/=-]{16,}", r"\1" + R),
        (
            r"(?i)(\baws[^\n]{0,60}?(?:key|secret)[^\n]{0,40}?)(?<![A-Za-z0-9/+])[A-Za-z0-9/+]{40}(?![A-Za-z0-9/+=])",
            r"\1" + R,
        ),
        (r"(?i)(--(?:[a-z]+-)?(?:password|passwd|pass|token|secret|api[_-]?key)(?:=|\s+))(" + QUOTED + r"|[^\s\"']+)", _always),
        *((r"(" + flag + r")(" + QUOTED + r"|[^\s\"']+)", _always) for flag in CLI_SECRET_FLAGS),
        (r"(\bhtpasswd\b[^\n|;&]*?\s-[A-Za-z]*b[A-Za-z]*\s[^\n|;&]*\s)([^\s|;&]+)(?=\s*(?:[|;&\n]|$))", _always),
        (r"(?i)(\bmysql(?:dump|admin)?\b[^\n|;&]*?\s-p\s*)(?![-\s])([^\s\"']+)", _always),
        (r"(?i)(\b(?:curl|wget|http)\b[^\n|;&]*?\s(?:-u\s*|--(?:proxy-)?user(?:=|\s+)))(" + QUOTED + r"|[^\s\"']+)", _always),
        (r"(?i)(\b(?:proxy-)?authorization[\"']?\s*[:=]\s*(?:[A-Za-z]+\s+)?)(" + QUOTED + r"|[^\s\"',;]+)", _always),
        (r"(?i)(\b[A-Za-z0-9_.-]*" + KV_NAMES + r"[\"']?\s*[:=]\s*)(" + QUOTED + r"|[^\s\"',;]+)", _always),
        (
            r"(?i)(\b" + PROSE_NAMES + r"\b\W{0,3}(?:\w+\W+){0,4}?(?:is|=|:)\s+)(" + QUOTED + r"|[^\s\"'`,;]{6,})",
            _prose,
        ),
        (
            r"(?i)(\b" + LETTER_NAMES + r"(?:\s+is|\s*[:=])\s*)([A-Za-z]{8,})(?![\w-])(?!\s+(?:via|by|from|in|through)\b)",
            _letters,
        ),
        (r"(?i)(\b(?:pass|password|passwd|passphrase)\s+)([A-Za-z0-9!@#$%^&*]{8,})(?![\w-])", _bare_letters),
        (
            r"(?i)(\b" + LOGIN_NAMES + r"\b[^\n/:]{0,40}?(?<![\w.@-])[A-Za-z][\w.@-]*(?:\s+/\s+|\s*:\s*))"
            r"((?=[^\s/:]*[A-Za-z])(?=[^\s/:]*\d)[^\s\"'`,;/:]{8,})(?![/:])",
            _always,
        ),
        (
            r"(?i)(\b" + LOGIN_NAMES + r":)((?=[^\s/:]*(?:[A-Za-z]\d+[A-Za-z]|[!@#$%^&*+=~]))[^\s\"'`,;/:]{8,})(?![/:])",
            _always,
        ),
        (r"(?<![A-Za-z0-9])(?=[a-z0-9]*[0-9])[a-z0-9]{32,}(?![A-Za-z0-9])", R),
        (r"(?<![A-Za-z0-9])(?=[A-F0-9]*[0-9])[A-F0-9]{32,}(?![A-Za-z0-9])", R),
        *((pattern, _noun_value) for pattern in GATE),
        (r"(?i)(" + SECRET_NOUN + r"\s+)" + NOUN_VALUE, _shaped_noun_value),
        (r"(?i)(\blogins?\b[\s:=]*(?:is\s+)?[\w.@-]+\s*[/:]\s*)" + NOUN_VALUE, _noun_value),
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
    env_files = []
    for folder, subdirs, files in os.walk(project_root) if project_root else ():
        depth = len(Path(folder).relative_to(project_root).parts)
        subdirs[:] = [d for d in subdirs if d not in ENV_SKIP_DIRS] if depth < ENV_MAX_DEPTH else []
        env_files += [Path(folder, name) for name in files if name.startswith(".env")]
    for env_file in sorted(env_files):
        if env_file.suffix in (".example", ".sample", ".template") or not env_file.is_file():
            continue
        try:
            lines = env_file.read_text(errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            name, sep, value = line.strip().removeprefix("export ").partition("=")
            name, value = name.strip(), value.strip()
            if not sep or name.startswith("#"):
                continue
            if value[:1] in ("'", '"'):
                value = value[1:].split(value[0], 1)[0]
            else:
                value = value.split(" #", 1)[0].strip()
            if SECRET_NAME.search(name.upper()) or not PLAIN_VALUE.fullmatch(value):
                values[name] = value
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
        return {scrub_obj(key, project_root): scrub_obj(value, project_root) for key, value in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [scrub_obj(value, project_root) for value in obj]
    return obj


def _bare_value(match: "re.Match[str]") -> bool:
    value = match.group(2)
    if _verb(match) or value.lower() in STOPWORDS | COMMON_WORDS | KNOWN_WORDS:
        return False
    if re.search(r"\d", value) and re.search(r"[A-Za-z]", value):
        return True
    return bool(re.fullmatch(r"[A-Z]?[a-z]+", value)) and not value.endswith(WORD_ENDINGS + ("ed", "ing", "ly", "er"))


def looks_like_credential(text: str) -> bool:
    gated = any(_noun_value(match) != match.group(0) for pattern in GATE for match in pattern.finditer(text))
    return gated or any(_bare_value(match) for match in BARE_GATE.finditer(text))


def contains_secret(text: str, project_root: Optional[str] = None) -> bool:
    return scrub(text, project_root) != text
