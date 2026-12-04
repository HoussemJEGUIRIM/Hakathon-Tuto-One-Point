"""Deterministic rules: no LLM, always a file and a line."""
from __future__ import annotations

from .. import references
from ..findings import Finding
from ..inventory import FileInfo
from ..util import line_text, redact_line


def mk(rid: str, fi: FileInfo | str, line: int | None, detail: str = "", *, snippet: str | None = None,
       severity: str | None = None, title: str | None = None, source: str = "rule",
       confidence: str = "high", refs_extra: list[str] | None = None, fix: str | None = None) -> Finding:
    ref = references.get(rid)
    path = fi if isinstance(fi, str) else fi.path
    if snippet is None and not isinstance(fi, str) and fi.is_text:
        snippet = line_text(fi.lines(), line)
    return Finding(
        axis=ref["axis"],
        rule=rid,
        title=title or ref["title"],
        file=path,
        line=line,
        snippet=redact_line(snippet or ""),
        severity=severity or ref["severity"],
        fix=fix or ref["fix"],
        references=list(ref["refs"]) + list(refs_extra or []),
        source=source,
        confidence=confidence,
        detail=detail,
    )
