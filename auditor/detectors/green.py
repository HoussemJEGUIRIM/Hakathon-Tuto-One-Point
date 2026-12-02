"""Green IT detectors (CNUMR best practices, RGESN): markup, stylesheets and code."""

from __future__ import annotations

import re
from dataclasses import dataclass

from auditor.detectors.accessibility import strip_css_comments
from auditor.detectors.base import CODE_KINDS, HINT, POSSIBLE, Detector, LineIndex
from auditor.detectors.html import HTML_LIKE_LANGUAGES, parse_tags
from auditor.explore.models import FileKind, SourceFile
from auditor.models import Axis, Finding, Severity


class ImgLazyDetector(Detector):
    """Image loaded eagerly, without ``loading="lazy"``."""

    rule_id = "GREEN-IMG-LAZY"
    axis = Axis.GREEN_IT
    default_severity = Severity.MINOR
    kinds = frozenset({FileKind.MARKUP})
    title = "Image chargée sans lazy loading"
    recommendation = (
        "Ajouter loading=\"lazy\" aux images hors du premier écran et préciser width/height pour éviter "
        "les recalculs de mise en page (CNUMR, bonne pratique n°34)."
    )

    def applies_to(self, file: SourceFile) -> bool:
        """Only HTML-like templates, where ``<img>`` is the real element."""
        return super().applies_to(file) and file.language in HTML_LIKE_LANGUAGES

    def detect(self, file: SourceFile) -> list[Finding]:
        """Report ``<img>`` tags without a ``loading`` attribute."""
        return [
            self.finding(file, tag.line, tag.raw, confidence=POSSIBLE)
            for tag in parse_tags(file.content or "")
            if tag.name == "img" and not tag.has("loading") and not tag.has_spread
        ]


_FONT_HOSTS = ("fonts.googleapis.com", "fonts.gstatic.com", "use.typekit.net", "fonts.bunny.net",
               "use.fontawesome.com", "kit.fontawesome.com")
_TRACKER_HOSTS = ("google-analytics.com", "googletagmanager.com", "doubleclick.net", "facebook.net",
                  "hotjar.com", "connect.facebook", "segment.com", "mixpanel.com", "clarity.ms")
_ABSOLUTE_URL_RE = re.compile(r"^(?:https?:)?//([^/\s'\"]+)", re.I)
_CSS_IMPORT_RE = re.compile(r"""(?i)@import\s+(?:url\()?\s*['"]?((?:https?:)?//[^'")\s]+)""")


def _third_party_title(host: str) -> str:
    """Return the finding title for a resource served by ``host``."""
    host = host.lower()
    if any(t in host for t in _TRACKER_HOSTS):
        return f"Script de suivi tiers ({host})"
    if any(f in host for f in _FONT_HOSTS):
        return f"Police chargée depuis un service tiers ({host})"
    return f"Ressource chargée depuis un domaine tiers ({host})"


class ThirdPartyResourceDetector(Detector):
    """Scripts, stylesheets and fonts loaded from third-party domains."""

    rule_id = "GREEN-THIRD-PARTY"
    axis = Axis.GREEN_IT
    default_severity = Severity.MINOR
    kinds = frozenset({FileKind.MARKUP, FileKind.STYLE})
    title = "Ressource chargée depuis un domaine tiers"
    recommendation = (
        "Limiter les ressources tierces : héberger les polices localement (WOFF2, sous-ensemble), "
        "supprimer les trackers non indispensables (CNUMR n°4, RGESN 6.x)."
    )

    def detect(self, file: SourceFile) -> list[Finding]:
        """Report absolute ``<script src>``, ``<link href>`` and CSS ``@import`` URLs."""
        if file.kind is FileKind.STYLE:
            css = strip_css_comments(file.content or "")
            index = LineIndex(css)
            findings = []
            for match in _CSS_IMPORT_RE.finditer(css):
                host_match = _ABSOLUTE_URL_RE.match(match.group(1))
                if host_match:
                    line = index.line_of(match.start())
                    findings.append(self.finding(file, line, index.line_text(line), confidence=0.85,
                                                 title=_third_party_title(host_match.group(1))))
            return findings

        findings = []
        for tag in parse_tags(file.content or ""):
            url = {"script": tag.value("src"), "link": tag.value("href")}.get(tag.name, "")
            host_match = _ABSOLUTE_URL_RE.match(url)
            if host_match:
                findings.append(self.finding(file, tag.line, tag.raw, confidence=0.85,
                                             title=_third_party_title(host_match.group(1))))
        return findings


# --------------------------------------------------------------------------- loops

_LOOP_HEADER_RE = re.compile(r"^\s*(?:for\b|while\b|foreach\b|do\s*\{)|\.(?:forEach|map)\s*\(")
_ITERABLE_RE = re.compile(
    r"\b(?:of|in|as)\s+\$?([\w.]+)|\b([\w.]+)\.(?:forEach|map)\s*\(|foreach\s*\(\s*\$([\w]+)"
)
_REQUEST_RE = re.compile(
    r"\bfetch\s*\(|\baxios(?:\.\w+)?\s*\(|\$\.(?:ajax|get|post|getJSON)\s*\("
    r"|\brequests\.(?:get|post|put|patch|delete)\s*\(|\bhttpx\.\w+\s*\(|\burlopen\s*\("
    r"|\bnew\s+XMLHttpRequest\b|\bhttps?\.(?:get|request)\s*\(|\bcurl_exec\s*\("
    r"|file_get_contents\s*\(\s*['\"]https?:"
)
_DB_CALL_RE = re.compile(
    r"\.(?:query|execute|findOne|findById|findAll|findUnique|findFirst)\s*\(|\bmysqli_query\s*\("
    r"|\bcursor\.\w+\s*\("
    r"|\bDB::\w+\("
)
_POLLING_RE = re.compile(r"\bsetInterval\s*\(")
_MAX_BLOCK_LINES = 40


@dataclass(frozen=True)
class LoopBlock:
    """A loop found in source code.

    Attributes:
        header: 1-based line of the loop header.
        iterable: Name of the iterated collection, if recognised.
        body: ``(line number, text)`` pairs of the header and its indented body.
    """

    header: int
    iterable: str | None
    body: tuple[tuple[int, str], ...]


def find_loops(content: str) -> list[LoopBlock]:
    """Find loops and their bodies, delimited by indentation (works for braces and Python).

    Args:
        content: Source code.

    Returns:
        Every loop, nested ones included, in source order.
    """
    lines = content.split("\n")
    loops = []
    for index, line in enumerate(lines):
        if not _LOOP_HEADER_RE.search(line):
            continue
        indent = len(line) - len(line.lstrip())
        body = [(index + 1, line)]
        for offset in range(index + 1, min(len(lines), index + 1 + _MAX_BLOCK_LINES)):
            text = lines[offset]
            if text.strip() and len(text) - len(text.lstrip()) <= indent:
                break
            body.append((offset + 1, text))
        while len(body) > 1 and not body[-1][1].strip():
            body.pop()
        iterable_match = _ITERABLE_RE.search(line)
        iterable = next((g for g in iterable_match.groups() if g), None) if iterable_match else None
        loops.append(LoopBlock(header=index + 1, iterable=iterable, body=tuple(body)))
    return loops


class RequestInLoopDetector(Detector):
    """Network request repeated in a loop or by polling."""

    rule_id = "GREEN-REQUEST-IN-LOOP"
    axis = Axis.GREEN_IT
    default_severity = Severity.MAJOR
    kinds = CODE_KINDS
    title = "Requête réseau répétée dans une boucle"
    recommendation = (
        "Regrouper les appels (endpoint de lot, Promise.all borné), mettre en cache les réponses, et "
        "remplacer l'interrogation périodique par des notifications serveur (SSE, WebSocket)."
    )

    def detect(self, file: SourceFile) -> list[Finding]:
        """Report requests inside loop bodies (hints) and polling with ``setInterval`` (findings)."""
        content = file.content or ""
        found: dict[int, Finding] = {}
        for loop in find_loops(content):
            for number, text in loop.body:
                if number not in found and _REQUEST_RE.search(text):
                    found[number] = self.finding(file, number, text, confidence=HINT)
        lines = content.split("\n")
        for index, line in enumerate(lines):
            if _POLLING_RE.search(line) and any(_REQUEST_RE.search(t) for t in lines[index:index + 6]):
                found[index + 1] = self.finding(
                    file, index + 1, line, confidence=0.65,
                    title="Interrogation périodique du serveur (polling)",
                )
        return sorted(found.values(), key=lambda f: f.location.line or 0)


class CostlyLoopDetector(Detector):
    """Database call in a loop (N+1) or nested loops over the same collection (hints)."""

    rule_id = "GREEN-COSTLY-LOOP"
    axis = Axis.GREEN_IT
    default_severity = Severity.MINOR
    kinds = CODE_KINDS
    title = "Traitement coûteux dans une boucle"
    recommendation = (
        "Charger les données en une requête (jointure, IN (...), chargement groupé) et éviter les "
        "boucles imbriquées sur une même collection (index, dictionnaire)."
    )

    def detect(self, file: SourceFile) -> list[Finding]:
        """Report N+1 query candidates and quadratic nested loops, as hints."""
        loops = find_loops(file.content or "")
        found: dict[int, Finding] = {}
        for loop in loops:
            for number, text in loop.body[1:]:
                if number not in found and _DB_CALL_RE.search(text) and not _REQUEST_RE.search(text):
                    found[number] = self.finding(file, number, text, confidence=HINT,
                                                 title="Requête en base dans une boucle (N+1)")
        for outer in loops:
            inner_lines = {number for number, _ in outer.body[1:]}
            for inner in loops:
                if (inner.header in inner_lines and outer.iterable and inner.iterable == outer.iterable
                        and inner.header not in found):
                    found[inner.header] = self.finding(
                        file, inner.header, inner.body[0][1], confidence=0.4,
                        title=f"Boucles imbriquées sur la même collection ({outer.iterable})",
                    )
        return sorted(found.values(), key=lambda f: f.location.line or 0)
