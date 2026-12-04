"""Variant hunt: once a model finding is confirmed, look for the same code elsewhere in the repo.

A developer who wrote `db.query("SELECT ... " + req.params.id)` once often wrote it in other files too, and
the model may not have read them all (chunk cap, budget). We compare the confirmed line with every line of the
same kind of file, after masking strings and numbers, and keep close matches that call the same function.
Each candidate then gets a second opinion from the verifier like any model finding.
"""
from __future__ import annotations

import re
from dataclasses import replace
from difflib import SequenceMatcher

from ..findings import Finding
from ..inventory import Inventory
from ..util import log, redact_line
from ..zones import is_test

_STR = re.compile(r"(\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'|`(?:[^`\\]|\\.)*`)")
_NUM = re.compile(r"\b\d+(\.\d+)?\b")
_CALL = re.compile(r"([A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*)\s*\(|\.(innerHTML|outerHTML|src|href)\s*=")
CODE_KINDS = {"script", "jsx", "python", "backend", "markup"}


def norm(line: str) -> str:
    return " ".join(_NUM.sub("N", _STR.sub("S", line)).split())


def anchor_token(snippet: str) -> str:
    """The call or sink the line is about (the last dotted call name, e.g. db.query, or innerHTML)."""
    calls = [m.group(1) or m.group(2) for m in _CALL.finditer(snippet)]
    calls = [c for c in calls if c and c.split(".")[-1] not in ("if", "for", "while", "function", "return", "catch")]
    return calls[-1].split(".")[-1] if calls else ""


def hunt(findings: list[Finding], inv: Inventory, cfg: dict) -> tuple[list[Finding], int]:
    seeds = [f for f in findings if f.source.startswith("llm") and f.status == "kept" and f.confidence == "high"
             and f.line and len(f.snippet.strip()) >= 15 and "variant of" not in f.detail]
    taken = {(f.file, f.line) for f in findings}
    out: list[Finding] = []
    per_seed = int(cfg.get("variants_per_finding", 5))
    total = int(cfg.get("variants_max", 20))
    files = [fi for fi in inv.files if fi.kind in CODE_KINDS and fi.is_text and not fi.minified and fi.text()
             and not is_test(fi.path)]
    for f in seeds:
        tok = anchor_token(f.snippet)
        if len(tok) < 3:
            continue
        target = norm(f.snippet)
        kind = (inv.get(f.file).kind if inv.get(f.file) else "")
        n = 0
        for fi in files:
            if fi.kind != kind and not {fi.kind, kind} <= {"script", "jsx"}:
                continue
            for i, line in enumerate(fi.lines(), 1):
                if tok not in line or (fi.path, i) in taken or any((fi.path, i + d) in taken for d in (-1, 1)):
                    continue
                if SequenceMatcher(None, norm(line), target).ratio() < 0.75:
                    continue
                out.append(replace(f, file=fi.path, line=i, snippet=redact_line(line.strip()[:240]),
                                   confidence="medium", patch="", patch_explanation="", patch_diff="",
                                   detail=f"Same code as {f.file}:{f.line} (variant of a confirmed finding). "
                                          + f.detail))
                taken.add((fi.path, i))
                n += 1
                if n >= per_seed or len(out) >= total:
                    break
            if n >= per_seed or len(out) >= total:
                break
        if len(out) >= total:
            break
    if out:
        log(f"   variant hunt: {len(out)} similar place(s) found from {len(seeds)} confirmed model finding(s)")
    return out, len(seeds)
