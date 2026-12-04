"""Known vulnerable versions from a small offline table (audit/data/vulnerable_versions.json).

osv-scanner reads lock files and is the main source. This table covers what it does not see:
- package.json without a lock file (the declared range decides what gets installed),
- requirements.txt, composer.json when osv-scanner is not installed,
- libraries loaded from a CDN (<script src=".../jquery/3.4.1/...">) or copied into the repo (js/jquery-1.12.4.min.js).
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from . import mk
from .markup import scan_tags
from ..findings import Finding
from ..inventory import Inventory

DATA = Path(__file__).resolve().parent.parent / "data" / "vulnerable_versions.json"
LOCKS = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "npm-shrinkwrap.json", "bun.lockb"}


@lru_cache(maxsize=1)
def table() -> dict:
    try:
        return json.loads(DATA.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def vtuple(v: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3]) or (0,)


def advisories(eco: str, name: str, version: str) -> list[dict]:
    v = vtuple(version)
    return [a for a in table().get(eco, {}).get(name.lower(), [])
            if v < vtuple(a["below"]) and v >= vtuple(a.get("from", "0"))]


def _range_min(spec: str) -> tuple[str, str] | None:
    """(lowest version allowed by the spec, kind): exact, caret (^1.2.3), tilde (~1.2.3), or range (>=)."""
    s = str(spec).strip()
    m = re.fullmatch(r"(\^|~|>=|=)?\s*v?(\d+(?:\.\d+){0,2})(?:[-+][\w.]*)?", s)
    if not m:
        return None
    return m.group(2), {"^": "caret", "~": "tilde", ">=": "range"}.get(m.group(1) or "", "exact")


def _can_reach(kind: str, low: str, fixed: str) -> bool:
    """Whether the declared range also allows the fixed version (then the lock file decides)."""
    lo, fx = vtuple(low), vtuple(fixed)
    if kind == "exact":
        return False
    if kind == "range":
        return True
    if kind == "caret":
        return fx[:1] == lo[:1] if lo[0] != 0 else fx[:2] == lo[:2]
    return fx[:2] == lo[:2]  # tilde


def _finding(fi, line, eco, name, version, a, how, sev, conf, snippet=None, fix=None) -> Finding:
    detail = (f"{name} {version} is below {a['below']}: {a['id']}, {a['summary']}. {how} "
              "Source: Prisme's offline table, not exhaustive.")
    return mk("sec.dependency", fi, line, detail, severity=sev, confidence=conf, snippet=snippet,
              title=f"Vulnerable dependency: {name} {version}", refs_extra=[a["id"]],
              fix=fix or f"Upgrade {name} to {a['below']} or later, then commit the lock file.")


def _line_of(lines: list[str], needle: str) -> int | None:
    return next((i for i, l in enumerate(lines, 1) if needle in l), None)


def _manifests(inv: Inventory) -> list[Finding]:
    out = []
    for fi in inv.manifests():
        name = Path(fi.path).name
        lines = fi.lines()
        if name == "package.json":
            folder = str(Path(fi.path).parent)
            if {Path(f.path).name for f in inv.files if str(Path(f.path).parent) == folder} & LOCKS:
                continue  # osv-scanner reads the lock file
            try:
                data = json.loads(fi.text() or "{}")
            except json.JSONDecodeError:
                continue
            for section in ("dependencies", "devDependencies"):
                for dep, spec in (data.get(section) or {}).items():
                    r = _range_min(spec)
                    if not r:
                        continue
                    low, kind = r
                    for a in advisories("npm", dep, low):
                        reach = _can_reach(kind, low, a["below"])
                        how = ("The range also allows fixed versions, but with no lock file nothing says which one "
                               "is installed: raise the minimum." if reach else "The declared range excludes the fix.")
                        out.append(_finding(fi, _line_of(lines, f'"{dep}"'), "npm", dep, low, a, how,
                                            "minor" if reach else "major", "medium" if reach else "high"))
        elif name == "requirements.txt":
            for n, l in enumerate(lines, 1):
                m = re.match(r"\s*([A-Za-z0-9_.\-]+)\s*==\s*([\w.]+)", l)
                if m:
                    for a in advisories("pypi", m.group(1), m.group(2)):
                        out.append(_finding(fi, n, "pypi", m.group(1), m.group(2), a, "Pinned with ==.", "major", "high"))
        elif name == "composer.json":
            try:
                data = json.loads(fi.text() or "{}")
            except json.JSONDecodeError:
                continue
            for dep, spec in (data.get("require") or {}).items():
                r = _range_min(spec)
                if r and r[1] == "exact":
                    for a in advisories("composer", dep, r[0]):
                        out.append(_finding(fi, _line_of(lines, f'"{dep}"'), "composer", dep, r[0], a,
                                            "Exact version.", "major", "high"))
    return out


ALIASES = {"twitter-bootstrap": "bootstrap"}  # cdnjs names


def _lib_pattern() -> re.Pattern:
    names = sorted(list(table().get("npm", {})) + list(ALIASES), key=len, reverse=True)
    alt = "|".join(re.escape(n) for n in names) or "(?!)"
    # jquery-3.4.1.min.js, jquery/3.4.1/, jquery@3.4.1, moment.js/2.24.0, bootstrap/3.3.7/js/...
    return re.compile(rf"(?<![\w-])({alt})(?:\.js)?(?:[/@-]|/v)(\d+\.\d+(?:\.\d+)?)(?![\d])", re.I)


_BANNER = re.compile(r"(jQuery|Bootstrap|Lodash|Handlebars|Moment)(?:\.js)?\s+v?(\d+\.\d+(?:\.\d+)?)", re.I)


def _browser_libs(inv: Inventory) -> list[Finding]:
    """Libraries loaded from a CDN or copied into the repo, recognised by URL, file name or banner comment."""
    out, seen = [], set()
    pat = _lib_pattern()

    def add(fi, line, name, ver, where, snippet=None):
        name = ALIASES.get(name.lower(), name.lower())
        key = (fi.path, name, ver)
        if key in seen:
            return
        seen.add(key)
        for a in advisories("npm", name, ver):
            out.append(_finding(fi, line, "npm", name, ver, a, where, "major", "high", snippet,
                                fix=f"Load {name} {a['below']} or later (with its integrity hash), "
                                    "or install it with npm so that updates are tracked."))

    for fi in inv.by_kind("markup"):
        if not fi.text():
            continue
        for t in scan_tags(fi.text()):
            if t.closing or t.name != "script":  # the advisories are about the JavaScript, not the CSS
                continue
            url = t.attrs.get("src") or ""
            m = pat.search(url)
            if m:
                add(fi, t.line, m.group(1), m.group(2), "Loaded by this page.")
    for fi in inv.files:
        if not fi.path.endswith(".js"):
            continue
        m = pat.search(Path(fi.path).name)
        head = (fi.text() or "")[:400] if fi.is_text else ""
        b = _BANNER.search(head)
        if b:
            add(fi, 1, b.group(1), b.group(2), "Copy of the library committed in the repo.",
                snippet=f"(file {fi.path}, banner {b.group(0)})")
        elif m:
            add(fi, 1, m.group(1), m.group(2), "Copy of the library committed in the repo.",
                snippet=f"(file {fi.path})")
    return out


def run(inv: Inventory) -> list[Finding]:
    if not table():
        return []
    return _manifests(inv) + _browser_libs(inv)
