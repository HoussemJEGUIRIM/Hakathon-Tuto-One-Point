"""Lenient tag scanner (HTML, templates, JSX/Vue) that keeps line numbers.

A real HTML parser would choke on templates (JSX, Vue, Twig...). The scanner reads lowercase tags
(capitalised JSX components are ignored), quoted attributes and JSX values in braces.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..util import line_of

_TAG = re.compile(
    r"<(/?)([a-z][a-z0-9-]*)"                       # tag name (lowercase)
    r"((?:\s+(?:[^\s\"'>/={}]+)"                    # attribute name
    r"(?:\s*=\s*(?:\"[^\"]*\"|'[^']*'|\{(?:[^{}]|\{[^{}]*\})*\}|[^\s\"'=<>`]+))?)*)"
    r"\s*(/?)>",
    re.S,
)
_ATTR = re.compile(
    r"([^\s\"'>/={}]+)(?:\s*=\s*(\"[^\"]*\"|'[^']*'|\{(?:[^{}]|\{[^{}]*\})*\}|[^\s\"'=<>`]+))?", re.S)
_COMMENT = re.compile(r"<!--.*?-->", re.S)
_SCRIPT_STYLE = re.compile(r"(<(script|style)\b[^>]*>)(.*?)(</\2\s*>)", re.S | re.I)


@dataclass
class Tag:
    name: str
    attrs: dict[str, str]
    start: int
    end: int
    line: int
    closing: bool
    selfclosing: bool
    raw: str

    def has(self, *names: str) -> bool:
        return any(n in self.attrs for n in names)

    def get(self, name: str, default: str = "") -> str:
        return self.attrs.get(name, default)


def _blank(m: re.Match) -> str:
    return re.sub(r"[^\n]", " ", m.group(0))


def strip_comments(text: str) -> str:
    """Replace comments with spaces, keeping newlines so line numbers do not move."""
    return _COMMENT.sub(_blank, text)


def blank_script_style(text: str) -> str:
    def repl(m: re.Match) -> str:
        return m.group(1) + re.sub(r"[^\n]", " ", m.group(3)) + m.group(4)
    return _SCRIPT_STYLE.sub(repl, text)


def parse_attrs(s: str) -> dict[str, str]:
    attrs: dict[str, str] = {}
    for m in _ATTR.finditer(s or ""):
        name = m.group(1)
        val = m.group(2)
        if val is None:
            v = ""
        elif val[0] in "\"'":
            v = val[1:-1]
        else:
            v = val
        attrs[name.lower() if not name.startswith(("on", "@", ":", "v-")) else name] = v
    return attrs


def scan_tags(text: str) -> list[Tag]:
    clean = blank_script_style(strip_comments(text))
    tags = []
    for m in _TAG.finditer(clean):
        tags.append(Tag(
            name=m.group(2),
            attrs=parse_attrs(m.group(3)),
            start=m.start(),
            end=m.end(),
            line=line_of(clean, m.start()),
            closing=bool(m.group(1)),
            selfclosing=bool(m.group(4)),
            raw=m.group(0),
        ))
    return tags


def inner_html(text: str, tag: Tag, tags: list[Tag]) -> str:
    """Content between <tag ...> and its closing tag (approximate, no nesting of the same tag)."""
    for t in tags:
        if t.start > tag.start and t.closing and t.name == tag.name:
            return text[tag.end:t.start]
    return ""


def text_content(html: str) -> str:
    t = re.sub(r"<[^>]+>", " ", html)
    t = re.sub(r"\{[^{}]*\}", " x ", t)  # a JSX/Vue expression is assumed to render text
    t = re.sub(r"&nbsp;|&#160;", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def style_blocks(text: str) -> list[tuple[int, str]]:
    """(offset, content) of the <style> blocks of a markup file."""
    out = []
    for m in re.finditer(r"<style\b[^>]*>(.*?)</style\s*>", text, re.S | re.I):
        out.append((m.start(1), m.group(1)))
    return out


def script_blocks(text: str) -> list[tuple[int, str]]:
    out = []
    for m in re.finditer(r"<script\b([^>]*)>(.*?)</script\s*>", text, re.S | re.I):
        if "src=" not in m.group(1):
            out.append((m.start(2), m.group(2)))
    return out
