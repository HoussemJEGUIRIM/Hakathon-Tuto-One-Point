"""Multi-file context for the agents (idea taken from vulnhuntr). A 150-line excerpt is often not enough
to judge a flaw, because validation or access control is defined in another file.

Two bounded mechanisms:
1. deterministic: attach the definitions of the functions the excerpt calls but that live elsewhere
   (local imports, module methods, functions further down the same file) and, for security,
   the application's global middlewares (app.use...);
2. on request: the model may ask for up to 3 symbols it cannot see ("need_context" field),
   and gets ONE more call with those definitions instead of guessing.
No model call here, only regular expressions and an index of the definitions in the repo.
"""
from __future__ import annotations

import posixpath
import re

from .inventory import FileInfo, Inventory
from .util import redact_line

CODE_KINDS = {"script", "jsx", "python", "backend"}
MAX_CHARS = 2500
MAX_DEF_LINES = 25

_IDENT = r"[A-Za-z_$][\w$]*"
# JavaScript / TypeScript definitions (functions, arrows, "this.x =" methods, prototypes, exports)
JS_DEF = re.compile(
    rf"^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?function\s*\*?\s*(?P<a>{_IDENT})\s*\("
    rf"|^\s*(?:export\s+)?(?:const|let|var)\s+(?P<b>{_IDENT})\s*=\s*(?:async\s+)?(?:function\b|\([^)]*\)\s*=>|{_IDENT}\s*=>)"
    rf"|^\s*(?:this|exports|module\.exports|{_IDENT}\.prototype)\.(?P<c>{_IDENT})\s*=\s*(?:async\s+)?(?:function\b|\([^)]*\)\s*=>|{_IDENT}\s*=>)"
    rf"|^\s*(?:export\s+(?:default\s+)?)?class\s+(?P<d>{_IDENT})"
    rf"|^\s{{2,}}(?:async\s+|static\s+)*(?P<e>{_IDENT})\s*\([^)]*\)\s*\{{\s*$"
)
PY_DEF = re.compile(r"^\s*(?:async\s+)?def\s+(?P<a>\w+)\s*\(|^\s*class\s+(?P<d>\w+)")
JS_KEYWORDS = {"if", "for", "while", "switch", "catch", "function", "return", "constructor", "else", "do", "try"}

# imports locaux
JS_REQUIRE = re.compile(
    r"(?:const|let|var)\s+(?:\{(?P<names>[^}]*)\}|(?P<obj>" + _IDENT + r"))\s*=\s*require\(\s*['\"](?P<src>\.[^'\"]+)['\"]\s*\)"
    r"(?:\.(?P<attr>" + _IDENT + r"))?")
JS_IMPORT = re.compile(
    r"import\s+(?:(?P<default>" + _IDENT + r")\s*,?\s*)?(?:\{(?P<names>[^}]*)\}|\*\s+as\s+(?P<ns>" + _IDENT + r"))?"
    r"\s*from\s*['\"](?P<src>\.[^'\"]+)['\"]")
PY_FROM = re.compile(r"^\s*from\s+(?P<src>[.\w]+)\s+import\s+(?P<names>[\w ,]+)", re.M)

# global middlewares (security): headers, sessions, CSRF, authentication, rate limiting, CORS...
MIDDLEWARE = re.compile(r"\b(app|router|server)\.use\s*\(|\bhelmet\b|\bcsrf|\bcsurf\b|express-session|cookie-?[Ss]ession"
                        r"|rateLimit|passport\.(use|authenticate)|\bcors\s*\(|@login_required|before_request")


def _def_end_js(lines: list[str], i: int) -> int:
    """End of a JS definition: balance braces from line i (0-based), bounded."""
    depth, opened = 0, False
    for j in range(i, min(len(lines), i + MAX_DEF_LINES)):
        s = re.sub(r"(['\"`])(?:\\.|(?!\1).)*\1", "", lines[j])  # skip braces inside strings
        depth += s.count("{") - s.count("}")
        opened = opened or "{" in s
        if opened and depth <= 0:
            return j
        if not opened and j > i and s.rstrip().endswith(";"):
            return j
    return min(len(lines), i + MAX_DEF_LINES) - 1


def _def_end_py(lines: list[str], i: int) -> int:
    indent = len(lines[i]) - len(lines[i].lstrip())
    end = i
    for j in range(i + 1, min(len(lines), i + MAX_DEF_LINES)):
        if lines[j].strip() and len(lines[j]) - len(lines[j].lstrip()) <= indent:
            break
        end = j
    return end


# method names too common to link without an explicit import (libraries, ORM, Express, DOM)
COMMON = {"insert", "insertone", "insertmany", "find", "findone", "update", "updateone", "delete", "remove", "save",
          "get", "set", "post", "put", "patch", "send", "json", "render", "redirect", "query", "exec", "execute",
          "then", "catch", "map", "filter", "reduce", "foreach", "push", "join", "split", "replace", "trim", "log",
          "error", "next", "use", "listen", "connect", "close", "open", "read", "write", "parse", "stringify",
          "create", "init", "start", "stop", "run", "call", "apply", "bind", "toarray", "count", "sort", "limit"}


class Index:
    """Index of the definitions in the repo: name -> [(file, first line, last line)] (1-based)."""

    def __init__(self, inv: Inventory):
        self.inv = inv
        self.defs: dict[str, list[tuple[str, int, int]]] = {}
        self.by_file: dict[str, dict[str, tuple[int, int]]] = {}
        self.middlewares: list[tuple[str, int, str]] = []
        for f in inv.files:
            if f.kind not in CODE_KINDS or f.minified or not f.text() or "test" in f.path.lower().split("/")[0]:
                continue
            lines = f.lines()
            py = f.ext == ".py"
            rx = PY_DEF if py else JS_DEF
            for i, line in enumerate(lines):
                if len(line) > 300:
                    continue
                m = rx.match(line)
                if m:
                    name = next((g for g in m.groups() if g), None) if py else (
                        m.group("a") or m.group("b") or m.group("c") or m.group("d") or m.group("e"))
                    if name and name not in JS_KEYWORDS:
                        end = _def_end_py(lines, i) if py else _def_end_js(lines, i)
                        self.defs.setdefault(name, []).append((f.path, i + 1, end + 1))
                        self.by_file.setdefault(f.path, {}).setdefault(name, (i + 1, end + 1))
                if MIDDLEWARE.search(line) and not line.lstrip().startswith(("//", "#", "*", "/*")) \
                        and len(self.middlewares) < 200:  # a commented-out protection protects nothing
                    self.middlewares.append((f.path, i + 1, line.strip()[:160]))

    def snippet(self, path: str, a: int, b: int) -> str:
        fi = self.inv.get(path)
        if not fi:
            return ""
        lines = fi.lines()
        return "\n".join(f"{n:>4}| {redact_line(lines[n - 1])}" for n in range(a, min(b, len(lines)) + 1))

    def resolve(self, src: str, frm: FileInfo) -> str | None:
        """Local path of a relative import ("./x", "../data/y") or of a Python module."""
        if frm.ext == ".py":
            mod = src.lstrip(".").replace(".", "/")
            base = posixpath.dirname(frm.path) if src.startswith(".") else ""
            for c in (posixpath.join(base, mod + ".py"), posixpath.join(base, mod, "__init__.py"), mod + ".py"):
                if self.inv.get(posixpath.normpath(c)):
                    return posixpath.normpath(c)
            return None
        base = posixpath.normpath(posixpath.join(posixpath.dirname(frm.path), src))
        for c in (base, *(base + e for e in (".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs")),
                  *(base + "/index" + e for e in (".js", ".ts", ".jsx", ".tsx"))):
            if self.inv.get(c):
                return c
        return None

    def lookup(self, name: str, prefer: str | None = None) -> tuple[str, int, int] | None:
        if prefer and name in self.by_file.get(prefer, {}):
            a, b = self.by_file[prefer][name]
            return prefer, a, b
        if name.lower() in COMMON:  # insert(), find(), render() usually come from a library
            return None
        cands = self.defs.get(name, [])
        return cands[0] if len(cands) == 1 else None  # ambiguous name: attach nothing rather than the wrong one


def _used(chunk: str) -> list[str]:
    """Names called, read as a property or passed as an argument in the excerpt, in order of appearance."""
    rx = re.compile(rf"\.?({_IDENT})\s*\(|\.({_IDENT})\b|[,(]\s*({_IDENT})\s*(?=[,)])")
    seen: dict[str, None] = {}
    for m in rx.finditer(chunk):
        seen.setdefault(next(g for g in m.groups() if g), None)
    return list(seen)


SENSIBLE = re.compile(r"auth|login|logged|admin|session|valid|saniti|escape|check|verify|permission|role|guard|middleware"
                      r"|csrf|token|password|hash|crypt|query|exec|eval|render|redirect|upload|file|sql|find|insert|update", re.I)


def for_chunk(idx: Index, fi: FileInfo, a: int, b: int, axis: str, budget: int = MAX_CHARS) -> tuple[str, list[str]]:
    """Context to attach to the excerpt [a, b] of fi. Returns (text, attached symbols). Deterministic."""
    if fi.kind not in CODE_KINDS and fi.kind != "markup":
        return "", []
    lines = fi.lines()
    chunk = "\n".join(lines[a - 1:b])
    text = fi.text()
    used = _used(chunk)
    used_set = set(used)
    wanted: list[tuple[str, str | None]] = []   # (name, file to search first)
    # 1. local imports of the file
    if fi.ext == ".py":
        for m in PY_FROM.finditer(text):
            target = idx.resolve(m.group("src"), fi)
            for n in (x.strip().split(" as ")[-1] for x in m.group("names").split(",")):
                if n in used_set:
                    wanted.append((n, target))
    else:
        for m in JS_REQUIRE.finditer(text):
            target = idx.resolve(m.group("src"), fi)
            if not target:
                continue
            if m.group("names"):
                for n in (x.strip().split(":")[-1].strip() for x in m.group("names").split(",")):
                    if n in used_set:
                        wanted.append((n, target))
            elif m.group("obj"):
                obj = m.group("obj")
                for meth in re.findall(rf"\b{re.escape(obj)}\.({_IDENT})", chunk):
                    wanted.append((meth, target))
                if m.group("attr") and obj in used_set:
                    wanted.append((m.group("attr"), target))
        for m in JS_IMPORT.finditer(text):
            target = idx.resolve(m.group("src"), fi)
            if not target:
                continue
            for n in [m.group("default") or ""] + [x.strip().split(" as ")[-1] for x in (m.group("names") or "").split(",")]:
                if n and n in used_set:
                    wanted.append((n, target))
            if m.group("ns"):
                for meth in re.findall(rf"\b{re.escape(m.group('ns'))}\.({_IDENT})", chunk):
                    wanted.append((meth, target))
    # 2. object methods (handler.method, dao.method) and functions of the same file outside the excerpt
    wanted += [(n, fi.path) for n in used]
    hits: list[tuple[int, int, str, str, int, int]] = []
    seen: set[str] = set()
    for order, (name, prefer) in enumerate(wanted):
        if name in seen or name in JS_KEYWORDS or len(name) < 3:
            continue
        seen.add(name)
        hit = idx.lookup(name, prefer)
        if not hit:
            continue
        path, da, db = hit
        if path == fi.path and a <= da <= b:  # already visible in the excerpt
            continue
        if name[0].isupper() and db - da > 8:  # constructor or whole class: too long, not useful
            continue
        prio = 0 if axis == "security" and SENSIBLE.search(name) else 1
        hits.append((prio, order, name, path, da, db))
    hits.sort()
    out: list[str] = []
    names: list[str] = []
    ranges: list[tuple[str, int, int]] = []
    size = 0
    mw_block = ""
    # 3. security: global middlewares, if the excerpt declares routes
    if axis == "security" and re.search(r"\.(get|post|put|patch|delete|all|use)\s*\(\s*['\"`/]|@\w+\.route", chunk):
        mws = [m for m in idx.middlewares if not (m[0] == fi.path and a <= m[1] <= b)][:12]
        if mws:
            mw_block = "// Middlewares and protections declared in the application:\n" + "\n".join(
                f"{p}:{n}: {redact_line(t)}" for p, n, t in mws)
            size += len(mw_block)
    for prio, _, name, path, da, db in hits:
        if any(p == path and ra <= da and db <= rb for p, ra, rb in ranges):  # already inside a larger block
            continue
        snip = f"// {path}, lines {da}-{db}: definition of {name}\n{idx.snippet(path, da, db)}"
        if size + len(snip) > budget:
            continue
        ranges.append((path, da, db))
        out.append(snip)
        names.append(name)
        size += len(snip)
    if mw_block:
        out.append(mw_block)
        names.append("middlewares")
    return "\n\n".join(out), names


def for_request(idx: Index, fi: FileInfo, asked: list[str], already: list[str], a: int = 0, b: int = 0
                ) -> tuple[str, list[str]]:
    """Definitions the model asked for (3 at most: those we can find and that it cannot see)."""
    out, names = [], []
    for raw in asked[:3]:
        name = re.sub(r"[^\w$]", "", str(raw).split(".")[-1].split("(")[0])
        if not name or name in already:
            continue
        hit = idx.lookup(name, fi.path)
        if not hit:
            continue
        path, da, db = hit
        if path == fi.path and a <= da <= b:  # already in the excerpt
            continue
        out.append(f"// {path}, lines {da}-{db}: definition of {name}\n{idx.snippet(path, da, db)}")
        names.append(name)
    return "\n\n".join(out), names
