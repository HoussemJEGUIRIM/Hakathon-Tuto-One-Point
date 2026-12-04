"""Express rules (lot B): classic weaknesses of a Node/Express application that a model may or may not see.

They run only when a package.json declares express, and read the JavaScript with regular expressions
(no parser). Each one is a detection: the remediation shown is the rule's static text (references.py).

- sec.static-root     express.static(__dirname) serves the project folder (.env, server code, database)
- sec.secret-fallback process.env.SESSION_SECRET || "literal": the literal is used whenever the variable is unset
- sec.csrf            POST forms, a cookie session, and no CSRF token nor sameSite
- sec.headers         express() without helmet nor a Content-Security-Policy header
- sec.weak-random     Math.random() used for a token, a reset code, a password
"""
from __future__ import annotations

import json
import re
from fnmatch import fnmatch
from pathlib import Path

from ..findings import Finding
from ..inventory import FileInfo, Inventory
from ..util import line_of
from ..zones import is_test
from . import mk
from .markup import scan_tags

STATIC_ROOT = re.compile(r"""express\.static\(\s*(__dirname|(['"`])\.\/?\2|process\.cwd\(\)|path\.(?:join|resolve)\(\s*__dirname\s*\))\s*[,)]""")
SECRET_FALLBACK = re.compile(r"""process\.env\.(\w+)\s*(?:\|\||\?\?)\s*(['"`])([^'"`]+)\2""")
SECRET_WORD = re.compile(r"(?i)secret|key|token|pass(word|wd)?|pwd|mdp|salt")
CSRF_LIB = re.compile(r"""\bcsurf\b|csrf-csrf|\blusca\b|csrfToken|_csrf|csrf-sync|tiny-csrf""")
SAMESITE = re.compile(r"""(?i)sameSite\s*:\s*(['"`]?)(strict|lax)\1|sameSite\s*:\s*true""")
COOKIE_SESSION = re.compile(r"""require\(\s*['"](express-session|cookie-session)['"]|from\s+['"](express-session|cookie-session)['"]|\bres\.cookie\(""")
APP = re.compile(r"""^[ \t]*(?:const|let|var)\s+(\w+)\s*=\s*express\(\s*\)""", re.M)
HEADERS_SET = re.compile(r"""\bhelmet\b|Content-Security-Policy""", re.I)
RANDOM = re.compile(r"""\bMath\.random\(\)""")
RANDOM_USE = re.compile(r"(?i)token|jeton|reset|reinit|otp|secret|passw|mot_?de_?passe|mdp|nonce|salt|session|api_?key|\bcode\b")
POST_ROUTE = re.compile(r"""\b(?:app|router|\w+Router)\.post\(\s*(['"`])([^'"`]+)\1""")


def uses_express(inv: Inventory) -> bool:
    for fi in inv.files:
        if Path(fi.path).name == "package.json" and fi.is_text:
            try:
                data = json.loads(fi.text() or "{}")
            except json.JSONDecodeError:
                continue
            deps = {**(data.get("dependencies") or {}), **(data.get("devDependencies") or {})}
            if "express" in deps:
                return True
    return False


def _server_js(inv: Inventory) -> list[FileInfo]:
    return [f for f in inv.by_kind("script") if not f.minified and f.text() and not is_test(f.path)
            and not re.search(r"(^|/)(public|static|assets|dist|build|www)/", f.path)]


def _parent(path: str) -> str:
    p = Path(path).parent.as_posix()
    return "" if p == "." else p


def _static_root(inv: Inventory, files: list[FileInfo]) -> list[Finding]:
    out = []
    for fi in files:
        text = fi.text()
        for m in STATIC_ROOT.finditer(text):
            folder = "" if m.group(1).startswith(("process", "'", '"', "`")) else _parent(fi.path)
            exposed = sorted(f.path for f in inv.files if _parent(f.path) == folder
                             and re.search(r"(^|/)\.env$|\.(db|sqlite3?)$", f.path))
            what = "the project folder" if not folder else f"the folder {folder}/"
            det = f"express.static serves {what}: every file in it can be downloaded, including the server code"
            det += f" and {', '.join(exposed)}." if exposed else "."
            out.append(mk("sec.static-root", fi, line_of(text, m.start()), det,
                          severity="critical" if exposed else None))
    return out


def _secret_fallback(files: list[FileInfo]) -> list[Finding]:
    out = []
    for fi in files:
        for n, line in enumerate(fi.lines(), 1):
            for m in SECRET_FALLBACK.finditer(line):
                key = re.search(r"(\w+)\s*[:=]\s*$", line[:m.start()])
                if SECRET_WORD.search(m.group(1)) or (key and SECRET_WORD.search(key.group(1))):
                    out.append(mk("sec.secret-fallback", fi, n,
                                  f"When {m.group(1)} is not set, the secret written in the code is used: anyone "
                                  "who reads the repository can sign or forge the values it protects (value masked)."))
    return out


def _csrf(inv: Inventory, files: list[FileInfo]) -> list[Finding]:
    code = "\n".join(f.text() for f in files)
    if not COOKIE_SESSION.search(code) or CSRF_LIB.search(code) or SAMESITE.search(code):
        return []
    forms: list[tuple[FileInfo, int, str]] = []
    for fi in inv.by_kind("markup"):
        if fi.minified or not fi.text() or CSRF_LIB.search(fi.text()):
            continue
        for t in scan_tags(fi.text()):
            if t.name == "form" and not t.closing and t.attrs.get("method", "").lower() == "post":
                forms.append((fi, t.line, t.attrs.get("action", "")))
    if not forms:
        return []
    fi, line, action = forms[0]
    others = [f"{f.path}:{ln}" for f, ln, _ in forms[1:]]
    det = (f"POST form{f' to {action}' if action else ''} with a cookie session, no CSRF token and no sameSite "
           "cookie: another site can submit it in the name of a logged-in user.")
    if others:
        det += f" Other POST forms without a token: {', '.join(others[:8])}."
    return [mk("sec.csrf", fi, line, det)]


def _headers(files: list[FileInfo]) -> list[Finding]:
    if any(HEADERS_SET.search(f.text()) for f in files):
        return []
    for fi in files:
        m = APP.search(fi.text())
        if m:
            return [mk("sec.headers", fi, line_of(fi.text(), m.start()),
                       "Express application without helmet nor any security header (Content-Security-Policy, "
                       "X-Content-Type-Options, frame-ancestors).")]
    return []


def _weak_random(files: list[FileInfo]) -> list[Finding]:
    out = []
    for fi in files:
        lines = fi.lines()
        for n, line in enumerate(lines, 1):
            if not RANDOM.search(line) or line.strip().startswith("//"):
                continue
            around = line
            if line.strip().startswith("return"):  # return Math.random()...: the function name says what for
                around += " " + next((l for l in reversed(lines[max(0, n - 6):n - 1])
                                      if re.search(r"\bfunction\b|=>|\b\w+\s*\([^)]*\)\s*\{", l)), "")
            if RANDOM_USE.search(around):
                out.append(mk("sec.weak-random", fi, n,
                              "Math.random() is predictable: a token, a reset code or a password drawn with it can "
                              "be guessed."))
    return out


RATE_LIB = re.compile(r"express-rate-limit|rate-limiter-flexible|\bslowDown\b|express-slow-down|\brateLimit\s*\(")
SENSITIVE_ROUTE = re.compile(r"(?i)login|connexion|signin|sign-in|auth|password|passe|mdp|reset|otp")
PASSWORD_CHECK = re.compile(r"(?i)password|passwd|mot_?de_?passe|motdepasse|\bmdp\b|bcrypt\.compare|argon2\.verify")
SESSION_WRITE = re.compile(r"\breq\.session\.\w+\s*=(?!=)")


def _rate_limit(files: list[FileInfo]) -> list[Finding]:
    """B8: a login or password route that nothing limits (no rate-limit library in the project)."""
    if any(RATE_LIB.search(f.text()) for f in files):
        return []
    out = []
    for fi in files:
        for m in POST_ROUTE.finditer(fi.text()):
            if SENSITIVE_ROUTE.search(m.group(2)):
                out.append(mk("sec.rate-limit", fi, line_of(fi.text(), m.start()),
                              f"POST {m.group(2)} accepts unlimited attempts: passwords or codes can be guessed by "
                              "trying them all.", confidence="medium"))
    return out


def _session_fixation(files: list[FileInfo]) -> list[Finding]:
    """B5: the session is filled after a password check without being regenerated."""
    out = []
    for fi in files:
        lines = fi.lines()
        for n, line in enumerate(lines, 1):
            if not SESSION_WRITE.search(line):
                continue
            before = "\n".join(lines[max(0, n - 15):n - 1])
            window = "\n".join(lines[max(0, n - 15):n + 5])
            if PASSWORD_CHECK.search(before) and "regenerate(" not in window:
                out.append(mk("sec.session-fixation", fi, n,
                              "The user is logged in by writing to the existing session: a session id planted "
                              "before the login stays valid after it.", confidence="medium"))
    return out


def env_not_ignored(inv: Inventory) -> list[Finding]:
    """Lot E5: a committed .env that no .gitignore pattern excludes. The finding goes on the .gitignore."""
    envs = [f.path for f in inv.files if re.search(r"(^|/)\.env$", f.path)]
    if not envs:
        return []
    ignore = inv.get(".gitignore")
    patterns = []
    if ignore:  # the inventory does not classify .gitignore as text: read it here
        try:
            text = ignore.abs.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        patterns = [p.strip() for p in text.splitlines() if p.strip() and not p.strip().startswith(("#", "!"))]

    def covered(path: str) -> bool:
        for p in patterns:
            p2 = p.lstrip("/").rstrip("/")
            if fnmatch(Path(path).name, p2) or fnmatch(path, p2) or fnmatch(path, "**/" + p2):
                return True
        return False

    missing = [e for e in envs if not covered(e)]
    if not missing:
        return []
    det = (f"{', '.join(missing)} is committed and .gitignore does not exclude it: the next secret written "
           "there will be committed too.")
    fix = ("Add .env to .gitignore, run git rm --cached .env, then rotate the secrets it held (they stay in the "
           "git history).")
    if ignore:
        first = next((l.strip() for l in text.splitlines() if l.strip()), "(empty .gitignore)")
        return [mk("sec.env-not-ignored", ignore, 1, det, fix=fix, snippet=first)]
    return [mk("sec.env-not-ignored", ".gitignore", None, det + " The repository has no .gitignore.",
               snippet="(no .gitignore)", fix=fix)]


def run(inv: Inventory) -> list[Finding]:
    if not uses_express(inv):
        return []
    files = _server_js(inv)
    return (_static_root(inv, files) + _secret_fallback(files) + _csrf(inv, files) + _headers(files)
            + _weak_random(files) + _session_fixation(files) + _rate_limit(files))
