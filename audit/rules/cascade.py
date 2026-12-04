"""Static cascade for the contrast check: which background sits behind a piece of text.

A rule such as `.mentions { color: #555 }` sets no background, so the colour behind the text comes from
an ancestor. We rebuild the element tree of the repo's HTML pages, match the selector against it, and walk
up to the nearest ancestor that has a background (CSS rule or inline style). CSS custom properties
(var(--x)) are resolved from the stylesheets. Text that is positioned over something else (absolute or
fixed position, or an ancestor with a background image or gradient) is skipped: its background is unknown.

Only simple selectors are supported (tag, .class, #id, descendant and child combinators). Anything else
(sibling combinators, :not(), attributes on the subject) is left out rather than guessed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import css as csslib
from .markup import scan_tags, style_blocks

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
UNKNOWN = "unknown"
_PSEUDO = re.compile(r"::?[\w-]+(\((?:[^()]|\([^()]*\))*\))?")
_COMPOUND = re.compile(r"([a-zA-Z][\w-]*|\*)?((?:[.#][\w-]+)*)")
_VAR = re.compile(r"var\(\s*(--[\w-]+)\s*(?:,\s*([^()]*(?:\([^()]*\))?[^()]*))?\)")


@dataclass
class Node:
    tag: str
    classes: set
    id: str
    parent: int
    style: dict = field(default_factory=dict)
    label: str = ""


def _compound(s: str):
    s = _PSEUDO.sub("", s.strip())
    if "[" in s or not s:
        return None
    m = _COMPOUND.fullmatch(s)
    if not m or not (m.group(1) or m.group(2)):
        return None
    ids = re.findall(r"#([\w-]+)", m.group(2))
    return ((m.group(1) or "*").lower(), set(re.findall(r"\.([\w-]+)", m.group(2))), ids[0] if ids else "")


def parse_selector(sel: str):
    """List of compounds (ancestor first), or None if the selector is not supported."""
    sel = sel.strip()
    if not sel or re.search(r"[+~]", _PSEUDO.sub("", sel)) or ":not(" in sel:
        return None
    parts = [p for p in re.split(r"\s*>\s*|\s+", sel) if p]
    comps = [_compound(p) for p in parts]
    return None if any(c is None for c in comps) else comps


def _matches(c, n: Node) -> bool:
    tag, classes, ident = c
    return (tag == "*" or tag == n.tag) and classes <= n.classes and (not ident or ident == n.id)


def specificity(comps) -> tuple[int, int, int]:
    """CSS specificity (ids, classes, tags) of a parsed selector."""
    return (sum(1 for _, _, i in comps if i), sum(len(c) for _, c, _ in comps),
            sum(1 for t, _, _ in comps if t != "*"))


class Cascade:
    def __init__(self, inv, page_bg=None):
        self.page_bg = page_bg
        self.vars: dict[str, str] = {}
        self.nodes: list[Node] = []
        self.bg_rules: list[tuple[list, object]] = []   # (compounds, rgb or UNKNOWN)
        self.overlay_rules: list[list] = []             # compounds of rules with position absolute/fixed
        self.color_rules: list[tuple[list, tuple, int, str]] = []  # (compounds, specificity, order, selector)
        sheets = [fi.text() for fi in inv.by_kind("style") if not fi.minified and fi.text()]
        for fi in inv.by_kind("markup"):
            if not fi.minified and fi.text():
                sheets.extend(css for _, css in style_blocks(fi.text()))
        for css in sheets:
            for sel, body, _ in csslib.rules(css):
                for k, v in csslib.decls(body).items():
                    if k.startswith("--") and (k not in self.vars or re.search(r":root|html", sel)):
                        self.vars[k] = v
        for css in sheets:
            for sel, body, _ in csslib.rules(css):
                d = csslib.decls(body)
                bg = self.background(d)
                overlay = d.get("position", "").split(" ")[0] in ("absolute", "fixed")
                for part in sel.split(","):
                    comps = parse_selector(part)
                    if not comps:
                        continue
                    # a state rule (a:hover, :focus) does not set the colour the text has at rest
                    if "color" in d and ":" not in part:
                        self.color_rules.append((comps, specificity(comps), len(self.color_rules), part.strip()))
                    if bg is not None:
                        self.bg_rules.append((comps, bg))
                    if overlay:
                        self.overlay_rules.append(comps)
        for fi in inv.by_kind("markup"):
            if not fi.minified and fi.text():
                self._build(fi)
        self._memo: dict[str, tuple[list[int], set[int]]] = {}
        self._own: dict[int, object] = {}
        self._over: dict[int, bool] = {}

    # --- values
    def resolve(self, value: str, depth: int = 0) -> str:
        if "var(" not in value or depth > 5:
            return value
        def repl(m):
            return self.vars.get(m.group(1)) or (m.group(2) or "").strip()
        return self.resolve(_VAR.sub(repl, value), depth + 1)

    def background(self, d: dict):
        """rgb, UNKNOWN (image, gradient, unresolved), or None when no background is declared."""
        raw = d.get("background-color") or d.get("background") or d.get("background-image") or ""
        if not raw:
            return None
        raw = self.resolve(raw)
        low = raw.lower()
        if low.strip() in ("none", "transparent", "inherit", "initial", "unset"):
            return None
        if "url(" in low or "gradient" in low:
            return UNKNOWN
        return csslib.parse_color(raw) or UNKNOWN

    # --- element tree
    def _build(self, fi):
        stack: list[int] = []
        for t in scan_tags(fi.text()):
            if t.closing:
                if t.name in [self.nodes[i].tag for i in stack]:
                    while stack:
                        if self.nodes[stack.pop()].tag == t.name:
                            break
                continue
            a = t.attrs
            cls = set((a.get("class") or a.get("classname") or "").split())
            node = Node(t.name, cls, a.get("id", ""), stack[-1] if stack else -1,
                        csslib.decls(a.get("style", "")) if a.get("style") else {},
                        t.name + "".join("." + c for c in sorted(cls))[:40] + (f"#{a['id']}" if a.get("id") else ""))
            self.nodes.append(node)
            if t.name not in VOID and not t.selfclosing:
                stack.append(len(self.nodes) - 1)

    def match(self, comps) -> list[int]:
        key = repr(comps)
        if key in self._memo:
            return self._memo[key][0]
        out = []
        for i, n in enumerate(self.nodes):
            if not _matches(comps[-1], n):
                continue
            p, ok = n.parent, True
            for c in reversed(comps[:-1]):
                while p != -1 and not _matches(c, self.nodes[p]):
                    p = self.nodes[p].parent
                if p == -1:
                    ok = False
                    break
                p = self.nodes[p].parent
            if ok:
                out.append(i)
        self._memo[key] = (out, set(out))
        return out

    def _node_matches(self, comps, i: int) -> bool:
        self.match(comps)
        return i in self._memo[repr(comps)][1]

    def _own_background(self, i: int):
        if i in self._own:
            return self._own[i]
        self._own[i] = found = self._own_background_uncached(i)
        return found

    def _own_background_uncached(self, i: int):
        n = self.nodes[i]
        if n.style:
            bg = self.background(n.style)
            if bg is not None:
                return bg
        found = None
        for comps, bg in self.bg_rules:  # later rules win
            if _matches(comps[-1], n) and self._node_matches(comps, i):
                found = bg
        return found

    def _overlaid(self, i: int) -> bool:
        if i not in self._over:
            self._over[i] = self._overlaid_uncached(i)
        return self._over[i]

    def _overlaid_uncached(self, i: int) -> bool:
        n = self.nodes[i]
        if n.style.get("position", "").split(" ")[0] in ("absolute", "fixed"):
            return True
        return any(_matches(c[-1], n) and self._node_matches(c, i) for c in self.overlay_rules)

    def overridden(self, part: str, comps, i: int) -> bool:
        """Another rule gives element i its text colour: a more specific selector, the same specificity
        declared later, or an inline style. Then the colour of `part` never shows on that element."""
        if "color" in self.nodes[i].style:
            return True
        if ":" in part:  # a state rule (a:hover) applies on top of the others: keep checking it
            return False
        spec = specificity(comps)
        mine = max((o for _, _, o, s in self.color_rules if s == part.strip()), default=-1)
        for c2, spec2, order2, _ in self.color_rules:
            if (spec2 > spec or (spec2 == spec and order2 > mine)) and _matches(c2[-1], self.nodes[i]) \
                    and self._node_matches(c2, i):
                return True
        return False

    def behind(self, sel: str, d: dict, fg):
        """(rgb, description) of the background giving the lowest contrast with fg, among the elements the
        selector matches and whose colour it really sets; None if no element matches or every background is
        unknown."""
        if d.get("position", "").split(" ")[0] in ("absolute", "fixed"):
            return None
        worst = None
        for part in sel.split(","):
            comps = parse_selector(part)
            if not comps:
                continue
            for i in self.match(comps)[:200]:
                if self.overridden(part, comps, i):
                    continue
                bg, where, j = None, "", i
                while j != -1:
                    own = self._own_background(j)
                    if own is not None:
                        if own != UNKNOWN:
                            bg, where = own, f"background of {self.nodes[j].label}"
                        else:
                            bg = UNKNOWN
                        break
                    if self._overlaid(j):  # positioned over an image, a video or another block
                        bg = UNKNOWN
                        break
                    j = self.nodes[j].parent
                if bg is None and self.page_bg:
                    bg, where = self.page_bg, "page background from html/body"
                if bg is None or bg == UNKNOWN:
                    continue
                if worst is None or csslib.contrast(fg, bg) < csslib.contrast(fg, worst[0]):
                    worst = (bg, where)
        return worst
