"""Lot F2: the client calls a route or opens a page that the project does not declare.

The server side is read from Express (app.get/post..., routers mounted with app.use("/prefix", router),
express.static folders) and Flask (@app.route). The client side is read from fetch(), axios.<verb>(),
location.href / location.assign(), form actions, and links to /api/... or to .html pages.

A call is compared with every route, path parameters (:id, <int:id>) and dynamic parts of the call
("/api/x/" + id) matching any segment. A call that matches nothing is reported "to confirm": it can be a
route built in a way these regular expressions do not follow. Nothing is executed.
"""
from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass
from pathlib import Path

from ..findings import Finding
from ..inventory import FileInfo, Inventory
from ..util import closing_paren, line_of
from ..zones import is_test
from . import mk
from .markup import scan_tags, script_blocks

DYN = "\x00"   # a dynamic part of a client path (variable, template expression)
METHODS = ("get", "post", "put", "patch", "delete", "all")

REQUIRE = re.compile(r"""(?:const|let|var)\s+(\w+)\s*=\s*require\(\s*(['"`])(\.{1,2}/[^'"`]+)\2\s*\)""")
IMPORT = re.compile(r"""import\s+(\w+)\s+from\s+(['"`])(\.{1,2}/[^'"`]+)\2""")
ROUTER_DEF = re.compile(r"""(?:const|let|var)\s+(\w+)\s*=\s*[^;\n]*?\b(?:express\(\s*\)|Router\(\s*\))""")
FLASK_ROUTE = re.compile(r"""@(\w+)\.(route|get|post|put|patch|delete)\(\s*(['"])([^'"]*)\3([^)]*)\)""")
CONST_STR = re.compile(r"""(?:const|let|var)\s+(\w+)\s*=\s*(['"`])([^'"`$]*)\2\s*;?\s*$""", re.M)

CALLS = [  # (regex whose match ends at the opening parenthesis or at "=", kind)
    (re.compile(r"""(?<![\w.])fetch\s*\("""), "fetch"),
    (re.compile(r"""\baxios\.(get|post|put|patch|delete)\s*\("""), "axios"),
    (re.compile(r"""\b(?:window\.)?location(?:\.href)?\s*=(?!=)"""), "nav"),
    (re.compile(r"""\b(?:window\.)?location\.(?:assign|replace)\s*\("""), "nav"),
]


@dataclass
class Call:
    fi: FileInfo
    line: int
    path: str       # with DYN for the dynamic parts, query string and hash removed
    method: str
    kind: str       # fetch | axios | nav | form | link


# ------------------------------------------------------------------ server side
def _resolve(base: str, rel: str, inv: Inventory) -> str | None:
    p = posixpath.normpath(posixpath.join(posixpath.dirname(base), rel))
    for cand in (p, p + ".js", p + ".mjs", p + ".cjs", p + ".ts", p + "/index.js"):
        if inv.get(cand):
            return cand
    return None


def _args(text: str, open_at: int) -> list[str]:
    """Top-level arguments of the call whose parenthesis is at open_at."""
    end = closing_paren(text, open_at)
    body = text[open_at + 1:end - 1]
    out, depth, cur, quote = [], 0, "", ""
    for ch in body:
        if quote:
            cur += ch
            if ch == quote:
                quote = ""
            continue
        if ch in "'\"`":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
            continue
        cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def _literal(arg: str) -> str | None:
    m = re.fullmatch(r"""(['"`])([^'"`]*)\1""", arg.strip())
    return m.group(2) if m and "${" not in m.group(2) else None


class Routes:
    def __init__(self, inv: Inventory):
        self.inv = inv
        self.routes: list[tuple[str, str]] = []      # (method, path pattern), method "all" for any
        self.suffix_routes: list[tuple[str, str]] = []  # routes of routers whose mount prefix is unknown
        self.static: list[tuple[str, str]] = []      # (url prefix, folder relative to the repo root)
        self.frameworks: set[str] = set()
        files = [f for f in inv.by_kind("script", "python") if not f.minified and f.text() and not is_test(f.path)
                 and not re.search(r"(^|/)(public|static|assets|dist|build|www|client|frontend)/", f.path)]
        local: dict[str, list[tuple[str, str]]] = {}
        mounts: dict[str, list[tuple[str, str]]] = {}
        entries = []
        for fi in files:
            text = fi.text()
            if fi.ext == ".py":
                for m in FLASK_ROUTE.finditer(text):
                    self.frameworks.add("flask")
                    meths = re.findall(r"['\"](\w+)['\"]", m.group(5)) if "methods" in m.group(5) else []
                    verb = m.group(2) if m.group(2) != "route" else None
                    for meth in ([verb] if verb else meths or ["GET"]):
                        self.routes.append((meth.lower(), m.group(4)))
                continue
            names = {m.group(1) for m in ROUTER_DEF.finditer(text)} | {"app"}
            mods = {m.group(1): _resolve(fi.path, m.group(3), inv)
                    for rx in (REQUIRE, IMPORT) for m in rx.finditer(text)}
            if re.search(r"\bexpress\(\s*\)", text):
                entries.append(fi.path)
                self.frameworks.add("express")
            for name in names:
                for m in re.finditer(rf"""\b{re.escape(name)}\.({'|'.join(METHODS)}|use)\s*\(""", text):
                    args = _args(text, m.end() - 1)
                    prefix = _literal(args[0]) if args else None
                    if m.group(1) == "use":
                        rest = args[1:] if prefix is not None else args
                        for a in rest:
                            if a in mods and mods[a]:
                                mounts.setdefault(fi.path, []).append((prefix or "", mods[a]))
                            st = re.match(r"express\.static\((.*)\)$", a, re.S)
                            if st:
                                folder = self._static_folder(fi.path, st.group(1))
                                if folder is not None:
                                    self.static.append((prefix or "/", folder))
                        continue
                    if prefix is not None and prefix.startswith("/") or prefix == "*":
                        local.setdefault(fi.path, []).append((m.group(1), prefix))
        reached: set[str] = set()

        def walk(path: str, prefix: str, depth: int = 0) -> None:
            if depth > 6:
                return
            reached.add(path)
            for meth, p in local.get(path, []):
                self.routes.append((meth, _join(prefix, p)))
            for sub_prefix, target in mounts.get(path, []):
                walk(target, _join(prefix, sub_prefix), depth + 1)

        for e in entries:
            walk(e, "")
        for path, rs in local.items():
            if path not in reached:
                self.suffix_routes.extend(rs)

    def _static_folder(self, base: str, expr: str) -> str | None:
        first = _args("(" + expr + ")", 0)
        e = first[0] if first else ""
        here = posixpath.dirname(base)
        if e == "__dirname":
            return here
        lit = _literal(e)
        if lit is not None:
            return posixpath.normpath(lit).lstrip("./") if lit not in (".", "./") else ""
        m = re.fullmatch(r"""path\.(?:join|resolve)\(\s*__dirname\s*((?:,\s*(['"`])[^'"`]*\2\s*)*)\)""", e)
        if m:
            parts = re.findall(r"""['"`]([^'"`]*)['"`]""", m.group(1))
            p = posixpath.normpath(posixpath.join(here, *parts))
            return "" if p == "." else p
        return None

    def known(self) -> bool:
        return bool(self.routes or self.suffix_routes)

    def match(self, path: str, method: str) -> str:
        """"ok", "method" (the path exists with other methods) or "missing"."""
        found_path = False
        for meth, pattern in self.routes:
            if _matches(path, pattern):
                found_path = True
                if meth in ("all", "use") or meth == method:
                    return "ok"
        for meth, pattern in self.suffix_routes:
            if _matches(path, pattern, suffix=True):
                found_path = True
                if meth == "all" or meth == method:
                    return "ok"
        if method == "get" and self._static_file(path):
            return "ok"
        return "method" if found_path else "missing"

    def _static_file(self, path: str) -> bool:
        if DYN in path:  # /img/ + name: some file must exist under the literal part
            head = path.split(DYN, 1)[0]
            for pre, folder in self.static:
                if head.startswith(pre):
                    rel = posixpath.join(folder, head[len(pre):].lstrip("/")).lstrip("/")
                    if any(f.path.startswith(rel) for f in self.inv.files):
                        return True
            return False
        for pre, folder in self.static:
            if path.startswith(pre):
                rel = posixpath.join(folder, path[len(pre):].lstrip("/")).lstrip("/")
                if self.inv.get(rel) or self.inv.get(posixpath.join(rel, "index.html")):
                    return True
        return False


def _join(a: str, b: str) -> str:
    out = "/" + "/".join(x for x in (a.strip("/"), b.strip("/")) if x)
    return out


def _route_regex(pattern: str) -> str:
    out = ""
    for part in re.split(r"(:\w+\??|<[^>]+>|\*)", pattern):
        if not part:
            continue
        if part.startswith(":") or part.startswith("<"):
            out += r"[^/]+" if not part.endswith("?") else r"[^/]*"
        elif part == "*":
            out += ".*"
        else:
            out += re.escape(part)
    return out.rstrip("/") or "/"


def _norm(path: str) -> str:
    p = re.split(r"[?#]", path, maxsplit=1)[0]
    return (p.rstrip("/") or "/") if p else ""


def _matches(client: str, pattern: str, suffix: bool = False) -> bool:
    rx = _route_regex(pattern)
    sample = client.replace(DYN, "1")
    if re.fullmatch(rx, sample) or (suffix and re.search(rx + "$", sample)):
        return True
    # the dynamic tail of the call ("/api/" + path) may span several segments of the route
    crx = "".join(".+" if (part == DYN and i == len(client) - 1) else "[^/]+" if part == DYN else re.escape(part)
                  for i, part in enumerate(client))
    route_sample = re.sub(r":\w+\??|<[^>]+>", "1", pattern).replace("*", "x").rstrip("/") or "/"
    return re.fullmatch(crx, route_sample) is not None or (suffix and re.search(crx + "$", route_sample) is not None)


# ------------------------------------------------------------------ client side
def _expr_path(expr: str, consts: dict[str, str]) -> str | None:
    """Client path of a JS expression ("/api/x/" + id, `${API}/x`, API + "?q="), or None when it does not
    start with something known."""
    expr = expr.strip()
    t = re.fullmatch(r"`([^`]*)`", expr)
    if t:
        parts = re.split(r"(\$\{[^}]*\})", t.group(1))
        out = ""
        for p in parts:
            if p.startswith("${"):
                name = p[2:-1].strip()
                out += consts.get(name, DYN)
            else:
                out += p
        return out if out and not out.startswith(DYN) else None
    out = ""
    for term in re.split(r"\s*\+\s*", expr):
        lit = _literal(term)
        if lit is not None:
            out += lit
        elif term in consts:
            out += consts[term]
        else:
            if not out:
                return None
            out += DYN
    return re.sub(DYN + "+", DYN, out) or None


def _template_path(value: str) -> str:
    return re.sub(r"<%.*?%>|\{\{.*?\}\}|\{%.*?%\}|<\?.*?\?>", DYN, value)


def _js_calls(fi: FileInfo, js: str, base_line: int) -> list[Call]:
    consts = {m.group(1): m.group(3) for m in CONST_STR.finditer(js)}
    out = []
    for rx, kind in CALLS:
        for m in rx.finditer(js):
            if kind == "nav" and m.group(0).rstrip().endswith("="):
                end = js.find("\n", m.end())
                expr = js[m.end(): end if end >= 0 else len(js)].strip().rstrip(";")
                args = [expr]
            else:
                args = _args(js, m.end() - 1)
            if not args:
                continue
            path = _expr_path(args[0], consts)
            if not path:
                continue
            method = "get"
            if kind == "axios":
                method = m.group(1)
            elif kind == "fetch" and len(args) > 1:
                mm = re.search(r"""method\s*:\s*(['"`])(\w+)\1""", args[1])
                method = mm.group(2).lower() if mm else "get"
            out.append(Call(fi, base_line + line_of(js, m.start()) - 1, path, method, kind))
    return out


def _markup_calls(fi: FileInfo) -> list[Call]:
    out = []
    text = fi.text()
    for t in scan_tags(text):
        if t.closing:
            continue
        if t.name == "form" and t.attrs.get("action"):
            out.append(Call(fi, t.line, _template_path(t.attrs["action"]), t.attrs.get("method", "get").lower(),
                            "form"))
        elif t.name == "a" and t.attrs.get("href"):
            href = _template_path(t.attrs["href"])
            p = _norm(href)
            if p.startswith("/api/") or re.search(r"\.html?$", p):
                out.append(Call(fi, t.line, href, "get", "link"))
    for off, js in script_blocks(text):
        out.extend(_js_calls(fi, js, line_of(text, off)))
    return out


def _client_calls(inv: Inventory) -> list[Call]:
    out = []
    for fi in inv.files:
        if fi.minified or not fi.is_text or is_test(fi.path) or not fi.text():
            continue
        if fi.kind in ("script", "jsx"):
            out.extend(_js_calls(fi, fi.text(), 1))
        elif fi.kind == "markup":
            out.extend(_markup_calls(fi))
    return out


def _page_exists(inv: Inventory, call: Call, path: str) -> bool:
    name = posixpath.basename(path)
    if DYN in name:
        return True
    if path.startswith("/"):
        return any(f.path == path.lstrip("/") or f.path.endswith(path) for f in inv.files)
    here = posixpath.dirname(call.fi.path)
    cands = {posixpath.normpath(posixpath.join(here, path)), posixpath.normpath(posixpath.join(here, "..", path))}
    return any(f.path in cands or Path(f.path).name == name for f in inv.files)


def run(inv: Inventory) -> list[Finding]:
    routes = Routes(inv)
    out: list[Finding] = []
    seen: set[tuple[str, int]] = set()
    for c in _client_calls(inv):
        if re.match(r"^[a-z][a-z0-9+.-]*:|^//|^#|^\s*$", c.path, re.I):
            continue  # another site, mailto:, javascript:, anchors
        path = _norm(c.path)
        if not path or (c.fi.path, c.line) in seen:
            continue
        shown = path.replace(DYN, "{…}")
        if re.search(r"\.html?$", path):  # a page: it must exist in the repository (or as a route)
            if _page_exists(inv, c, path) or (routes.known() and routes.match(path if path.startswith("/") else
                                                                                "/" + path, "get") == "ok"):
                continue
            det = f"The code sends the user to {shown}, and no such page exists in the repository."
        elif path.startswith("/") and routes.known():
            res = routes.match(path, c.method)
            if res == "ok":
                continue
            if res == "method":
                det = (f"{c.method.upper()} {shown} is called here, but the server declares this path only for "
                       "other methods.")
            else:
                det = f"{c.method.upper()} {shown} is called here, and the server declares no such route."
        else:
            continue
        seen.add((c.fi.path, c.line))
        f = mk("sec.missing-endpoint", c.fi, c.line, det + " The feature is broken for every user; check whether "
               "the route is built in a way Prisme does not follow.", confidence="medium")
        f.status = "to_confirm"
        out.append(f)
    return out
