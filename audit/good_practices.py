"""What the project does well (lot G1): good practices found in the code, deterministic, with their place.

On a clean site this is what shows that the audit can tell good code from bad. A practice is listed only
when nothing in the report contradicts it: "parameterised queries" disappears as soon as one SQL injection
is reported, "every page declares its language" as soon as one page does not (see `shown`).
"""
from __future__ import annotations

import re

from .inventory import Inventory
from .rules.markup import scan_tags
from .util import line_of
from .zones import is_test

# axis, practice, regex searched in code, kinds of files, rule prefixes that contradict it
PATTERNS = [
    ("security", "Security headers set with helmet", r"\bhelmet\s*\(", ("script",), ("sec.headers",)),
    ("security", "Login attempts limited (rate limiting)",
     r"express-rate-limit|rate-limiter-flexible|\brateLimit\s*\(|\bslowDown\s*\(|flask_limiter|\bLimiter\s*\(",
     ("script", "python"), ("sec.rate-limit",)),
    ("security", "Passwords hashed with a slow, salted algorithm (bcrypt, Argon2, scrypt)",
     r"\bbcrypt\w*\.(hash|compare)|\bargon2\b|\bscrypt\b|password_hash\s*\(|generate_password_hash",
     ("script", "python", "backend"), ("sec.weak-hash",)),
    ("security", "Parameterised SQL queries",
     r"""(?i)\.(query|execute|run|get|all|prepare)\s*\(\s*['"`][^'"`]*\b(select|insert|update|delete)\b[^'"`]*"""
     r"""(\?|\$\d|%s|:\w+)[^'"`]*['"`]\s*,""", ("script", "python", "backend"), ("sec.sqli",)),
    ("security", "Tokens verified with a fixed algorithm (JWT)", r"algorithms\s*:\s*\[", ("script",), ()),
    ("security", "CSRF tokens on forms", r"\bcsurf\b|csrf-csrf|csrf-sync|\blusca\b|csrfToken|CSRFProtect",
     ("script", "python", "markup"), ("sec.csrf",)),
    ("security", "Session cookie restricted to the site (sameSite)", r"""(?i)sameSite\s*:\s*['"`]?(strict|lax)""",
     ("script",), ("sec.cookie", "sec.csrf")),
    ("security", "CORS limited to a list of origins",
     r"""origine?s?\.includes\(\s*origine?\b|cors\(\s*\{\s*origin\s*:\s*(\[|['"]https?|function|\w+\s*[,}])""",
     ("script",), ("sec.cors",)),
    ("security", "Request body size limited", r"express\.(json|urlencoded)\(\s*\{[^}]*\blimit\b", ("script",), ()),
    ("accessibility", "Skip link to the main content",
     r"""(?i)<a\b[^>]*href=["']#[\w-]+["'][^>]*>\s*(skip|aller au contenu|acc[eé]der au contenu|passer au contenu)"""
     r"""|<a\b[^>]*class=["'][^"']*(skip|evitement|évitement)""", ("markup", "jsx"), ("a11y.skip",)),
    ("accessibility", "Visible focus style (:focus-visible)", r":focus-visible\s*\{[^}]*outline\s*:\s*(?!none|0)",
     ("style", "markup"), ("a11y.focus-visible",)),
    ("accessibility", "Live region announces updates (aria-live)", r"""aria-live=["'](polite|assertive)""",
     ("markup", "jsx"), ()),
    ("accessibility", "Data tables with header cells or a caption", r"<th\b[^>]*scope=|<caption\b", ("markup", "jsx"),
     ("a11y.table-headers",)),
    ("accessibility", "Form fields with associated labels", r"""<label\b[^>]*\bfor=["'][\w-]+""", ("markup", "jsx"),
     ("a11y.input-label",)),
    ("green", "Responses compressed (compression middleware or gzip)",
     r"\bcompression\s*\(\s*\)|^\s*gzip\s+on\b|GZipMiddleware|flask_compress", ("script", "python", "config"),
     ("green.compression",)),
    ("green", "Static files cached by the browser", r"express\.static\([^\n]*maxAge|Cache-Control['\"]?\s*[,:]\s*['\"][^'\"]*max-age",
     ("script", "config"), ("green.cache",)),
    ("green", "Images loaded lazily", r"""loading=["']lazy["']""", ("markup", "jsx"), ("green.lazy",)),
    ("green", "Scripts loaded without blocking the page (defer, async, module)",
     r"""<script\b[^>]*\bsrc=[^>]*\b(defer|async|type=["']module["'])""", ("markup",), ()),
    ("green", "Queries limited to the rows needed (LIMIT, pagination)", r"(?i)\bLIMIT\s+(\?|\d+|\$\d)",
     ("script", "python", "backend"), ()),
]
_COMPILED = [(a, p, re.compile(rx, re.M), kinds, contra) for a, p, rx, kinds, contra in PATTERNS]
LOCKFILES = ("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "Pipfile.lock", "composer.lock")


def detect(inv: Inventory) -> list[dict]:
    out: list[dict] = []
    found: set[str] = set()
    files = [f for f in inv.files if f.is_text and not f.minified and not is_test(f.path) and f.text()]
    for axis, practice, rx, kinds, contra in _COMPILED:
        for fi in files:
            if fi.kind not in kinds:
                continue
            m = rx.search(fi.text())
            if m:
                out.append({"axis": axis, "practice": practice, "where": f"{fi.path}:{line_of(fi.text(), m.start())}",
                            "contradicted_by": list(contra)})
                found.add(practice)
                break
    names = {f.path.rsplit("/", 1)[-1] for f in inv.files}
    lock = next((f.path for f in inv.files if f.path.rsplit("/", 1)[-1] in LOCKFILES), None)
    if lock:
        out.append({"axis": "security", "practice": "Dependency versions locked (lock file committed)", "where": lock,
                    "contradicted_by": ["sec.no-lockfile"]})
    example = next((f.path for f in inv.files if re.search(r"(^|/)\.env\.(example|sample|template)$", f.path)), None)
    if example and ".env" not in names:
        out.append({"axis": "security", "practice": "Secrets kept out of the repository (only an example .env file)",
                    "where": example, "contradicted_by": ["sec.secret", "sec.secret-file", "sec.env-not-ignored"]})
    pages = [f for f in inv.by_kind("markup") if f.ext in (".html", ".htm") and not f.minified and f.text()
             and re.search(r"<html\b", f.text(), re.I)]
    if pages and all(re.search(r"<html\b[^>]*\blang=", f.text(), re.I) for f in pages):
        out.append({"axis": "accessibility", "practice": f"Every page declares its language ({len(pages)} page(s))",
                    "where": pages[0].path, "contradicted_by": ["a11y.lang"]})
    imgs = [(f, t) for f in inv.by_kind("markup") if not f.minified and f.text() for t in scan_tags(f.text())
            if t.name == "img" and not t.closing]
    if imgs and all("alt" in t.attrs for _, t in imgs):
        out.append({"axis": "accessibility", "practice": f"Every image has a text alternative ({len(imgs)} image(s))",
                    "where": f"{imgs[0][0].path}:{imgs[0][1].line}", "contradicted_by": ["a11y.img-alt"]})
    sri = [(f, t) for f in inv.by_kind("markup") if not f.minified and f.text() for t in scan_tags(f.text())
           if t.name in ("script", "link") and re.match(r"^(https?:)?//", t.attrs.get("src") or t.attrs.get("href") or "")]
    if sri and all("integrity" in t.attrs for _, t in sri):
        out.append({"axis": "security", "practice": "Files from CDNs checked with Subresource Integrity",
                    "where": f"{sri[0][0].path}:{sri[0][1].line}", "contradicted_by": ["sec.sri"]})
    return out


def shown(practices: list[dict], kept: list) -> list[dict]:
    """Practices that no reported finding contradicts."""
    rules = {f.rule for f in kept}
    return [p for p in practices if not any(r.startswith(tuple(p.get("contradicted_by") or ())) for r in rules
                                            if p.get("contradicted_by"))]
