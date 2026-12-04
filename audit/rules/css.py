"""CSS helpers: split into rules, parse colours, WCAG contrast ratio."""
from __future__ import annotations

import re

from ..util import line_of

NAMED = {
    "black": (0, 0, 0), "white": (255, 255, 255), "gray": (128, 128, 128), "grey": (128, 128, 128),
    "silver": (192, 192, 192), "lightgray": (211, 211, 211), "lightgrey": (211, 211, 211),
    "darkgray": (169, 169, 169), "darkgrey": (169, 169, 169), "gainsboro": (220, 220, 220),
    "whitesmoke": (245, 245, 245), "red": (255, 0, 0), "yellow": (255, 255, 0), "lime": (0, 255, 0),
    "green": (0, 128, 0), "blue": (0, 0, 255), "navy": (0, 0, 128), "orange": (255, 165, 0),
    "pink": (255, 192, 203), "lightyellow": (255, 255, 224), "beige": (245, 245, 220),
    "ivory": (255, 255, 240), "aqua": (0, 255, 255), "cyan": (0, 255, 255), "lightblue": (173, 216, 230),
    "lightgreen": (144, 238, 144), "khaki": (240, 230, 140), "gold": (255, 215, 0),
}
_RULE = re.compile(r"([^{}]+)\{([^{}]*)\}", re.S)
_COLOR = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\([^)]*\)|\b[a-zA-Z]+\b")


def rules(css: str):
    """Yield (selector, declarations, offset) for each leaf rule."""
    for m in _RULE.finditer(css):
        sel = m.group(1).strip().split(";")[-1].strip()
        yield sel, m.group(2), m.start(2)


def decls(body: str) -> dict[str, str]:
    out = {}
    for part in body.split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip().lower()] = v.strip()
    return out


def parse_color(value: str):
    """(r, g, b), or None if the colour is missing, transparent or dynamic."""
    if not value or "var(" in value or "gradient" in value or "url(" in value:
        return None
    for m in _COLOR.finditer(value):
        tok = m.group(0)
        if tok.startswith("#"):
            h = tok[1:]
            if len(h) in (3, 4):
                if len(h) == 4 and h[3].lower() != "f":
                    return None
                return tuple(int(c * 2, 16) for c in h[:3])
            if len(h) in (6, 8):
                if len(h) == 8 and h[6:].lower() != "ff":
                    return None
                return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
            return None
        if tok.lower().startswith("rgb"):
            nums = re.findall(r"[\d.]+%?", tok)
            if len(nums) >= 4 and float(nums[3].rstrip("%")) < (100 if nums[3].endswith("%") else 1):
                return None
            try:
                vals = [float(n.rstrip("%")) * (2.55 if n.endswith("%") else 1) for n in nums[:3]]
                return tuple(int(v) for v in vals)
            except ValueError:
                return None
        if tok.lower() in NAMED:
            return NAMED[tok.lower()]
    return None


def _lum(rgb) -> float:
    def ch(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(x) for x in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(fg, bg) -> float:
    l1, l2 = sorted((_lum(fg), _lum(bg)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def is_large_text(d: dict[str, str]) -> bool:
    size = d.get("font-size", "")
    weight = d.get("font-weight", "")
    m = re.match(r"([\d.]+)(px|rem|em|pt)", size)
    if not m:
        return False
    v, unit = float(m.group(1)), m.group(2)
    px = v * {"px": 1, "rem": 16, "em": 16, "pt": 4 / 3}[unit]
    bold = weight in ("bold", "bolder") or (weight.isdigit() and int(weight) >= 700)
    return px >= 24 or (bold and px >= 18.66)


_ROOT_SEL = re.compile(r"^(html|body|:root)$", re.I)


def page_background(css: str):
    """Background colour declared on html, body or :root in this CSS, or None."""
    for sel, body, _ in rules(css):
        if any(_ROOT_SEL.match(part.strip()) for part in sel.split(",")):
            d = decls(body)
            bg = parse_color(d.get("background-color", "") or d.get("background", ""))
            if bg:
                return bg
    return None


def low_contrast_rules(css: str, base_offset: int, full_text: str, page_bg=None):
    """Yield (line, selector, ratio, threshold, fg, bg, inherited) for rules below the WCAG threshold.

    When a rule sets a text colour but no background, the page background (html/body) is used if known;
    inherited is then True, since another element in between may set its own background.
    """
    for sel, body, off in rules(css):
        d = decls(body)
        fg = parse_color(d.get("color", ""))
        bg = parse_color(d.get("background-color", "") or d.get("background", ""))
        inherited = False
        if fg and not bg and page_bg and "background" not in body \
                and not any(_ROOT_SEL.match(part.strip()) for part in sel.split(",")):
            bg, inherited = page_bg, True
        if not fg or not bg:
            continue
        ratio = contrast(fg, bg)
        threshold = 3.0 if is_large_text(d) else 4.5
        if ratio < threshold:
            line = line_of(full_text, base_offset + off + (body.find("color") if "color" in body else 0))
            yield line, sel, ratio, threshold, fg, bg, inherited
