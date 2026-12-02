"""Tolerant HTML/template tag extraction with line numbers, shared by markup detectors."""

from __future__ import annotations

from dataclasses import dataclass, field
from html.parser import HTMLParser

from auditor.explore.models import SourceFile

#: Template languages whose markup is close enough to HTML for confident findings.
HTML_LIKE_LANGUAGES = frozenset({"html", "php", "twig", "handlebars", "ejs", "erb", "jinja", "vue", "svelte"})


@dataclass(frozen=True)
class Tag:
    """A start tag found in a markup file.

    Attributes:
        name: Lower-case tag name.
        attrs: Attributes, names lower-cased and framework binding prefixes removed
            (``:alt`` and ``v-bind:alt`` become ``alt``).
        line: 1-based line of the tag.
        raw: Original text of the start tag.
        in_label: Whether the tag is nested in a ``<label>``.
        has_spread: Whether the tag spreads unknown attributes (JSX ``{...props}``).
    """

    name: str
    attrs: dict[str, str | None] = field(default_factory=dict)
    line: int = 1
    raw: str = ""
    in_label: bool = False
    has_spread: bool = False

    def has(self, name: str) -> bool:
        """Return whether the attribute is present."""
        return name in self.attrs

    def value(self, name: str) -> str:
        """Return the attribute value, ``""`` when absent or valueless."""
        return (self.attrs.get(name) or "").strip()


def _normalise_attr(name: str) -> str:
    """Strip framework binding syntax from an attribute name."""
    name = name.lower()
    if name.startswith("v-bind:"):
        name = name[len("v-bind:"):]
    name = name.lstrip(":")
    if name.startswith("[") and name.endswith("]"):  # Angular property binding
        name = name[1:-1]
    return name


class _TagCollector(HTMLParser):
    """HTMLParser subclass recording every start tag."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tags: list[Tag] = []
        self._label_depth = 0

    def _record(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        normalised = {_normalise_attr(k): v for k, v in attrs}
        self.tags.append(Tag(
            name=tag.lower(),
            attrs=normalised,
            line=self.getpos()[0],
            raw=self.get_starttag_text() or "",
            in_label=self._label_depth > 0,
            has_spread=any(k.startswith("{") for k in normalised),
        ))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._record(tag, attrs)
        if tag.lower() == "label":
            self._label_depth += 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._record(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "label" and self._label_depth:
            self._label_depth -= 1


def parse_tags(content: str) -> list[Tag]:
    """Return the start tags of a markup text; malformed markup never raises.

    Args:
        content: Markup text.

    Returns:
        The tags in document order (possibly partial on malformed input).
    """
    collector = _TagCollector()
    try:
        collector.feed(content)
        collector.close()
    except Exception:  # noqa: BLE001 - tolerant by design, keep what was parsed
        pass
    return collector.tags


def markup_confidence(file: SourceFile, confident: float = 0.9, uncertain: float = 0.6) -> float:
    """Return the confidence of a markup finding: lower for JSX/TSX, whose syntax is parsed loosely."""
    return confident if file.language in HTML_LIKE_LANGUAGES else uncertain
