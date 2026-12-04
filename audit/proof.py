"""Proven fixes: a patch is applied to a copy of the repo and the rule that raised the finding runs again.

- "proven": the patched file still parses, and the rule no longer fires there.
- "proposed": the patch could not be checked that way (model finding, external tool, or the rule still fires),
  so a person has to review it. The reason is written next to it.

Each patch is also written as a unified diff (reports/<repo>/patches/<id>.diff) that applies with `git apply`.
"""
from __future__ import annotations

import difflib
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from .findings import Finding
from .inventory import build_inventory
from .util import log

MAX_COPY_BYTES = 2_000_000


def apply_fix(lines: list[str], first: int, last: int, fixed: str, window: tuple[int, int]) -> list[str] | None:
    """New file lines with lines first..last (1-based) replaced, or None if the range is not usable."""
    a, b = window
    if not (a <= first <= last <= b) or last > len(lines):
        return None
    new = fixed.rstrip("\n").split("\n")
    indent = lines[first - 1][: len(lines[first - 1]) - len(lines[first - 1].lstrip())]
    if indent and all(not x[:1].isspace() for x in new if x.strip()):
        new = [indent + x if x.strip() else x for x in new]  # the model dropped the indentation
    return lines[: first - 1] + new + lines[last:]


def unified(path: str, old_text: str, new_text: str) -> str:
    """git-style diff, including the marker for a file without a final newline."""
    out = []
    for line in difflib.unified_diff(old_text.splitlines(keepends=True), new_text.splitlines(keepends=True),
                                     f"a/{path}", f"b/{path}", n=2):
        out.append(line)
        if not line.endswith("\n"):
            out.append("\n\\ No newline at end of file\n")
    return "".join(out)


def parses(path: str, text: str) -> str | None:
    """None if the patched file parses (when we know how to check), else the error."""
    if path.endswith(".py"):
        try:
            compile(text, path, "exec")
        except SyntaxError as e:
            return f"Python syntax error line {e.lineno}"
    elif path.endswith(".json"):
        try:
            json.loads(text)
        except json.JSONDecodeError as e:
            return f"invalid JSON line {e.lineno}"
    elif path.endswith((".js", ".mjs", ".cjs")) and shutil.which("node"):
        with tempfile.NamedTemporaryFile("w", suffix=Path(path).suffix, delete=False, encoding="utf-8") as t:
            t.write(text)
        try:
            r = subprocess.run(["node", "--check", t.name], capture_output=True, text=True, timeout=20)
            if r.returncode:
                return "JavaScript syntax error: " + (r.stderr.strip().splitlines() or ["?"])[-1][:120]
        except (OSError, subprocess.TimeoutExpired):
            return None
        finally:
            Path(t.name).unlink(missing_ok=True)
    return None


def _modules():
    from .rules import a11y, green, security
    return {"accessibility": a11y.run, "security": security.run, "green": green.run}


def _fires(run, root: Path, f: Finding, lo: int, hi: int) -> bool:
    inv = build_inventory(root)
    return any(x.rule == f.rule and x.file == f.file and x.line and lo <= x.line <= hi for x in run(inv))


def prove(findings: list[Finding], inv, budget_s: float = 90, deadline_ts: float | None = None) -> dict:
    """Check every finding that has a diff. Returns counts."""
    todo = [f for f in findings if f.patch_diff and f.status != "rejected"]
    stats = {"proven": 0, "proposed": 0}
    if not todo:
        return stats
    t0 = time.time()
    tmp = Path(tempfile.mkdtemp(prefix="prisme-proof-"))
    try:
        for fi in inv.files:  # text files only: the rules do not read the rest
            if fi.is_text and fi.size <= MAX_COPY_BYTES:
                dst = tmp / fi.path
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(inv.root / fi.path, dst)
        runs = _modules()
        for f in todo:
            fi = inv.get(f.file)
            new_text = getattr(f, "_patched_text", None)  # set by attach_diff
            err = parses(f.file, new_text) if new_text is not None else None
            if new_text is None or fi is None:
                f.patch_status = "proposed: not re-checked"
            elif err:
                f.patch_status = f"proposed: the patched file does not parse ({err})"
            elif f.source.startswith("llm") or f.axis not in runs:
                f.patch_status = "proposed: model finding, no rule to run again; review it"
            elif time.time() - t0 > budget_s or (deadline_ts and time.time() > deadline_ts):
                f.patch_status = "proposed: not re-checked (time budget)"
            else:
                lo, hi = getattr(f, "_patched_range", (f.line, f.line))  # the replaced lines only: a
                # neighbour with the same problem must not hide that this one is fixed
                if not _fires(runs[f.axis], tmp, f, f.line - 1, f.line + 1):
                    f.patch_status = "proposed: the rule cannot be re-run on this file alone"
                else:
                    (tmp / f.file).write_text(new_text, encoding="utf-8")
                    try:
                        still = _fires(runs[f.axis], tmp, f, lo, max(lo, hi))
                    finally:
                        shutil.copyfile(inv.root / f.file, tmp / f.file)
                    f.patch_status = ("proposed: the rule still fires on the patched copy" if still else
                                      "proven: the rule no longer fires on the patched copy")
            stats["proven" if f.patch_status.startswith("proven") else "proposed"] += 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    log(f"   patches checked: {stats['proven']} proven, {stats['proposed']} to review")
    return stats


def attach_diff(f: Finding, fi, first: int, last: int, fixed: str, window: tuple[int, int]) -> bool:
    """Compute the diff of the fixer's answer; False if the line range it gave is not usable."""
    text = fi.text() or ""
    lines = text.split("\n")
    eol = text.endswith("\n")
    if eol:
        lines = lines[:-1]  # split() leaves an empty string after the final newline
    new = apply_fix(lines, first, last, fixed, window)
    if new is None or new == lines:
        return False
    f._patched_text = "\n".join(new) + ("\n" if eol else "")
    f._patched_range = (first, first + len(new) - len(lines) + last - first)
    f.patch_diff = unified(f.file, text, f._patched_text)
    return True
