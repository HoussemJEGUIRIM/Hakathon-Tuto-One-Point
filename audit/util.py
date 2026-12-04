"""Shared helpers: console output, secret masking, numbered lines."""
from __future__ import annotations

import math
import re
import sys
from collections import Counter

SECRET_HINT = re.compile(r"(?i)(pass(word|wd)?|secret|token|api[_-]?key|private[_-]?key|access[_-]?key|auth)")


def log(msg: str) -> None:
    try:
        print(msg, flush=True)
    except UnicodeEncodeError:
        print(msg.encode("ascii", "replace").decode(), flush=True)


def setup_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def line_text(lines: list[str], n: int | None) -> str:
    if not n or n < 1 or n > len(lines):
        return ""
    return lines[n - 1].strip()[:240]


def entropy(s: str) -> float:
    if not s:
        return 0.0
    c = Counter(s)
    return -sum(v / len(s) * math.log2(v / len(s)) for v in c.values())


def mask(value: str) -> str:
    """Keep the first 4 characters so the value can still be recognised."""
    v = value.strip()
    if len(v) <= 6:
        return "****"
    return v[:4] + "*" * min(12, len(v) - 4)


_QUOTED = re.compile(r"""(['"`])([^'"`\s]{6,})\1""")
_ASSIGN = re.compile(r"""(?i)((?:pass(?:word|wd)?|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|auth)\w*\s*[:=]\s*)([^\s'"`,;]{6,})""")
_URLCRED = re.compile(r"(\w+://[^:/\s]+:)([^@\s]+)(@)")
_TOKENS = re.compile(r"\b(AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk_(?:live|test)_[A-Za-z0-9]{10,}|xox[baprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_\-]{30,}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{5,})")


def redact_line(line: str) -> str:
    """Mask likely secrets before a line goes into a report or a prompt."""
    out = _TOKENS.sub(lambda m: mask(m.group(1)), line)
    out = _URLCRED.sub(lambda m: m.group(1) + "****" + m.group(3), out)
    if SECRET_HINT.search(out):
        out = _QUOTED.sub(lambda m: m.group(1) + mask(m.group(2)) + m.group(1), out)
        out = _ASSIGN.sub(lambda m: m.group(1) + mask(m.group(2)), out)
    if "PRIVATE KEY" in out:
        out = re.sub(r"[A-Za-z0-9+/=]{20,}", "****", out)
    return out


def redact_text(text: str) -> str:
    return "\n".join(redact_line(l) for l in text.split("\n"))


def numbered(lines: list[str], start: int, end: int) -> str:
    """Lines start..end (1-based, inclusive), each prefixed with its number."""
    width = len(str(end))
    return "\n".join(f"{i:>{width}}| {redact_line(lines[i - 1])}" for i in range(start, min(end, len(lines)) + 1))


def norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def closing_paren(text: str, open_at: int, limit: int = 4000) -> int:
    """Offset just after the parenthesis that closes the one at open_at (quotes are skipped).
    Falls back to the end of the line when the call is not closed within `limit` characters."""
    depth, quote, i = 0, "", open_at
    end = min(len(text), open_at + limit)
    while i < end:
        ch = text[i]
        if quote:
            if ch == "\\":
                i += 1
            elif ch == quote:
                quote = ""
        elif ch in "'\"`":
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    nl = text.find("\n", open_at)
    return len(text) if nl < 0 else nl
