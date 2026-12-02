"""Accessibility detectors (RGAA / WCAG): markup and stylesheets."""

from __future__ import annotations

import re

from auditor.detectors.base import CONFIDENT, HINT, POSSIBLE, Detector, LineIndex
from auditor.detectors.html import HTML_LIKE_LANGUAGES, markup_confidence, parse_tags
from auditor.explore.models import FileKind, SourceFile
from auditor.models import Axis, Finding, Severity

MARKUP = frozenset({FileKind.MARKUP})
STYLE = frozenset({FileKind.STYLE})


class ImgAltDetector(Detector):
    """``<img>`` (or ``<input type=image>``) without an ``alt`` attribute."""

    rule_id = "A11Y-IMG-ALT"
    axis = Axis.ACCESSIBILITY
    default_severity = Severity.MAJOR
    kinds = MARKUP
    title = "Image sans texte alternatif"
    recommendation = (
        "Ajouter un attribut alt décrivant l'image, ou alt=\"\" si elle est purement décorative "
        "(RGAA 1.1, WCAG 1.1.1)."
    )

    def detect(self, file: SourceFile) -> list[Finding]:
        """Report images whose ``alt`` attribute is missing (``alt=""`` is accepted)."""
        findings = []
        for tag in parse_tags(file.content or ""):
            is_image = tag.name == "img" or (tag.name == "input" and tag.value("type").lower() == "image")
            if not is_image or tag.has("alt") or tag.has_spread:
                continue
            if tag.value("aria-hidden").lower() == "true" or tag.value("role") in {"presentation", "none"}:
                continue
            findings.append(self.finding(file, tag.line, tag.raw, confidence=markup_confidence(file)))
        return findings


class FormLabelDetector(Detector):
    """Form field without an accessible label."""

    rule_id = "A11Y-FORM-LABEL"
    axis = Axis.ACCESSIBILITY
    default_severity = Severity.MAJOR
    kinds = MARKUP
    title = "Champ de formulaire sans étiquette"
    recommendation = (
        "Associer une étiquette au champ : <label for=\"id\">, champ imbriqué dans <label>, ou "
        "aria-label / aria-labelledby. Un placeholder ne remplace pas une étiquette (RGAA 11.1)."
    )

    _UNLABELLED_TYPES = frozenset({"hidden", "submit", "button", "reset", "image"})

    def detect(self, file: SourceFile) -> list[Finding]:
        """Report ``input``, ``select`` and ``textarea`` fields that no label describes."""
        tags = parse_tags(file.content or "")
        labelled_ids = {
            tag.value("for") or tag.value("htmlfor") for tag in tags if tag.name == "label"
        } - {""}
        findings = []
        for tag in tags:
            if tag.name not in {"input", "select", "textarea"} or tag.has_spread:
                continue
            if tag.name == "input" and tag.value("type").lower() in self._UNLABELLED_TYPES:
                continue
            if (
                tag.in_label
                or tag.value("aria-label")
                or tag.value("aria-labelledby")
                or tag.value("title")
                or (tag.value("id") and tag.value("id") in labelled_ids)
            ):
                continue
            findings.append(self.finding(file, tag.line, tag.raw, confidence=markup_confidence(file)))
        return findings


class HeadingOrderDetector(Detector):
    """Skipped heading levels, missing or multiple ``<h1>`` in HTML documents."""

    rule_id = "A11Y-HEADINGS"
    axis = Axis.ACCESSIBILITY
    default_severity = Severity.MINOR
    kinds = MARKUP
    title = "Hiérarchie de titres incohérente"
    recommendation = (
        "Structurer les titres sans sauter de niveau (h1 puis h2 puis h3) avec un seul h1 par page "
        "(RGAA 9.1)."
    )

    def applies_to(self, file: SourceFile) -> bool:
        """Only full templates: components legitimately start at any heading level."""
        return super().applies_to(file) and file.language in HTML_LIKE_LANGUAGES - {"vue", "svelte"}

    def detect(self, file: SourceFile) -> list[Finding]:
        """Report heading jumps, and missing or duplicated ``h1`` in full documents."""
        tags = parse_tags(file.content or "")
        headings = [(int(t.name[1]), t) for t in tags if re.fullmatch(r"h[1-6]", t.name)]
        findings = []
        previous = 0
        for level, tag in headings:
            if previous and level > previous + 1:
                findings.append(self.finding(
                    file, tag.line, tag.raw, confidence=0.85,
                    title=f"Saut de niveau de titre : h{previous} suivi de h{level}",
                ))
            previous = level
        if any(t.name == "html" for t in tags):
            h1 = [tag for level, tag in headings if level == 1]
            if not h1:
                findings.append(self.finding(file, None, "", confidence=0.8, title="Page sans titre h1"))
            for extra in h1[1:]:
                findings.append(self.finding(file, extra.line, extra.raw, confidence=0.8,
                                             title="Plusieurs titres h1 dans la page"))
        return findings


class HtmlLangDetector(Detector):
    """``<html>`` element without a ``lang`` attribute."""

    rule_id = "A11Y-LANG"
    axis = Axis.ACCESSIBILITY
    default_severity = Severity.MAJOR
    kinds = MARKUP
    title = "Langue de la page non déclarée"
    recommendation = "Ajouter l'attribut lang sur <html>, par exemple <html lang=\"fr\"> (RGAA 8.3)."

    def detect(self, file: SourceFile) -> list[Finding]:
        """Report ``<html>`` tags with a missing or empty ``lang``."""
        return [
            self.finding(file, tag.line, tag.raw, confidence=CONFIDENT)
            for tag in parse_tags(file.content or "")
            if tag.name == "html" and not tag.value("lang")
        ]


class KeyboardDetector(Detector):
    """Click handler on a non-interactive element, unreachable with the keyboard (hint)."""

    rule_id = "A11Y-KEYBOARD"
    axis = Axis.ACCESSIBILITY
    default_severity = Severity.MAJOR
    kinds = MARKUP
    title = "Élément cliquable inaccessible au clavier"
    recommendation = (
        "Utiliser un <button> ou un lien, ou ajouter role, tabindex=\"0\" et un gestionnaire clavier "
        "(RGAA 7.3, WCAG 2.1.1)."
    )

    _NON_INTERACTIVE = frozenset({"div", "span", "li", "p", "img", "td", "tr", "section", "article"})
    _KEY_HANDLERS = ("onkeydown", "onkeyup", "onkeypress", "@keydown", "@keyup", "v-on:keydown")

    def detect(self, file: SourceFile) -> list[Finding]:
        """Report non-interactive elements with a click handler and no keyboard support."""
        findings = []
        for tag in parse_tags(file.content or ""):
            clickable = tag.has("onclick") or tag.has("@click") or tag.has("v-on:click")
            if tag.name not in self._NON_INTERACTIVE or not clickable:
                continue
            if tag.has("role") or tag.has("tabindex") or any(tag.has(h) for h in self._KEY_HANDLERS):
                continue
            findings.append(self.finding(file, tag.line, tag.raw, confidence=HINT))
        return findings


# --------------------------------------------------------------------------- stylesheets

_COMMENT_RE = re.compile(r"/\*.*?\*/", re.S)
_RULE_RE = re.compile(r"([^{}]+)\{([^{}]*)\}")
_DECL_RE = re.compile(r"(?i)(?<![\w-])(color|background-color|background)\s*:\s*([^;}]+)")
_COLOR_TOKEN_RE = re.compile(r"(?i)#[0-9a-f]{3,8}\b|rgba?\([^)]*\)|\b(?:white|black)\b")
_NAMED_COLORS = {
    "white": (255, 255, 255), "black": (0, 0, 0), "red": (255, 0, 0), "green": (0, 128, 0),
    "blue": (0, 0, 255), "yellow": (255, 255, 0), "orange": (255, 165, 0), "gray": (128, 128, 128),
    "grey": (128, 128, 128), "silver": (192, 192, 192), "lightgray": (211, 211, 211),
    "lightgrey": (211, 211, 211), "darkgray": (169, 169, 169), "darkgrey": (169, 169, 169),
}


def strip_css_comments(css: str) -> str:
    """Blank out comments while keeping every offset and line number unchanged."""
    return _COMMENT_RE.sub(lambda m: re.sub(r"[^\n]", " ", m.group()), css)


def parse_color(value: str) -> tuple[int, int, int] | None:
    """Parse an opaque CSS colour (hex, ``rgb()``, a few names); return ``None`` otherwise.

    Translucent colours are ignored: their contrast depends on what lies beneath.
    """
    value = value.replace("!important", "").strip().lower()
    if value in _NAMED_COLORS:
        return _NAMED_COLORS[value]
    if match := re.fullmatch(r"#([0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})", value):
        digits = match.group(1)
        if len(digits) in (3, 4):
            digits = "".join(c * 2 for c in digits)
        if len(digits) == 8 and digits[6:] != "ff":
            return None
        return int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16)
    if match := re.fullmatch(r"rgba?\(\s*([^)]*)\)", value):
        parts = [p for p in re.split(r"[\s,/]+", match.group(1)) if p]
        if len(parts) not in (3, 4):
            return None
        if len(parts) == 4 and parts[3] not in {"1", "1.0", "100%"}:
            return None
        try:
            channels = [
                round(float(p[:-1]) * 2.55) if p.endswith("%") else round(float(p)) for p in parts[:3]
            ]
        except ValueError:
            return None
        if all(0 <= c <= 255 for c in channels):
            return channels[0], channels[1], channels[2]
    return None


def contrast_ratio(first: tuple[int, int, int], second: tuple[int, int, int]) -> float:
    """Return the WCAG 2 contrast ratio between two colours (1 to 21)."""

    def luminance(rgb: tuple[int, int, int]) -> float:
        """Relative luminance as defined by WCAG 2."""
        channels = [c / 255 for c in rgb]
        linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


class ContrastDetector(Detector):
    """CSS rule whose text and background colours have a WCAG contrast ratio below 4.5:1."""

    rule_id = "A11Y-CONTRAST"
    axis = Axis.ACCESSIBILITY
    default_severity = Severity.MAJOR
    kinds = STYLE
    title = "Contraste de texte insuffisant"
    recommendation = (
        "Assurer un contraste d'au moins 4,5:1 entre le texte et son fond (3:1 pour le texte large) "
        "(RGAA 3.2, WCAG 1.4.3)."
    )

    MIN_RATIO = 4.5

    def detect(self, file: SourceFile) -> list[Finding]:
        """Report rules declaring both colours with an insufficient contrast."""
        css = strip_css_comments(file.content or "")
        index = LineIndex(css)
        findings = []
        for rule in _RULE_RE.finditer(css):
            text_color = background = None
            text_offset = 0
            for decl in _DECL_RE.finditer(rule.group(2)):
                prop, value = decl.group(1).lower(), decl.group(2)
                if prop == "color":
                    text_color, text_offset = parse_color(value), rule.start(2) + decl.start()
                else:
                    color = parse_color(value)
                    if color is None and (token := _COLOR_TOKEN_RE.search(value)):
                        color = parse_color(token.group())
                    background = color or background
            if text_color is None or background is None:
                continue
            ratio = contrast_ratio(text_color, background)
            if ratio < self.MIN_RATIO:
                line = index.line_of(text_offset)
                findings.append(self.finding(
                    file, line, f"{rule.group(1).strip()} {{ {index.line_text(line).strip()} … }}",
                    confidence=0.85, title=f"Contraste de texte insuffisant ({ratio:.1f}:1)",
                ))
        return findings


class FocusOutlineDetector(Detector):
    """Focus outline removed without a ``:focus-visible`` replacement."""

    rule_id = "A11Y-FOCUS"
    axis = Axis.ACCESSIBILITY
    default_severity = Severity.MAJOR
    kinds = STYLE
    title = "Indicateur de focus supprimé"
    recommendation = (
        "Ne pas supprimer outline sans le remplacer par un style :focus-visible bien visible "
        "(RGAA 10.7, WCAG 2.4.7)."
    )

    _OUTLINE_NONE_RE = re.compile(r"(?i)\boutline\s*:\s*(none|0)\s*(?:!important)?\s*[;}]")

    def detect(self, file: SourceFile) -> list[Finding]:
        """Report ``outline: none`` declarations in files without ``:focus-visible``."""
        css = strip_css_comments(file.content or "")
        if ":focus-visible" in css:
            return []
        index = LineIndex(css)
        findings = []
        for match in self._OUTLINE_NONE_RE.finditer(css):
            line = index.line_of(match.start())
            findings.append(self.finding(file, line, index.line_text(line), confidence=POSSIBLE + 0.15))
        return findings
