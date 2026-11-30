"""Data models shared by every step of the audit pipeline."""

from __future__ import annotations

import hashlib
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator


class Axis(StrEnum):
    """The three audit axes required by the hackathon."""

    ACCESSIBILITY = "accessibility"
    SECURITY = "security"
    GREEN_IT = "green_it"

    @property
    def prefix(self) -> str:
        """Short prefix used in rule and finding identifiers (e.g. ``SEC``)."""
        return _AXIS_PREFIX[self]


_AXIS_PREFIX = {
    Axis.ACCESSIBILITY: "A11Y",
    Axis.SECURITY: "SEC",
    Axis.GREEN_IT: "GREEN",
}


class Severity(StrEnum):
    """Severity of a finding, from most to least serious."""

    CRITICAL = "critical"
    MAJOR = "major"
    MINOR = "minor"

    @property
    def rank(self) -> int:
        """Numeric rank used for sorting and comparison; higher means more serious."""
        return _SEVERITY_RANK[self]

    @classmethod
    def parse(cls, value: str) -> Severity:
        """Normalise a free-form severity (French or English, e.g. from an LLM).

        Args:
            value: Raw severity label such as ``"critique"`` or ``"High"``.

        Returns:
            The matching severity, or ``MINOR`` when the label is unknown.
        """
        return _SEVERITY_SYNONYMS.get(value.strip().lower(), cls.MINOR)


_SEVERITY_RANK = {Severity.CRITICAL: 3, Severity.MAJOR: 2, Severity.MINOR: 1}

_SEVERITY_SYNONYMS = {
    "critical": Severity.CRITICAL,
    "critique": Severity.CRITICAL,
    "high": Severity.CRITICAL,
    "haute": Severity.CRITICAL,
    "blocker": Severity.CRITICAL,
    "major": Severity.MAJOR,
    "majeure": Severity.MAJOR,
    "majeur": Severity.MAJOR,
    "medium": Severity.MAJOR,
    "moyenne": Severity.MAJOR,
    "minor": Severity.MINOR,
    "mineure": Severity.MINOR,
    "mineur": Severity.MINOR,
    "low": Severity.MINOR,
    "basse": Severity.MINOR,
}


class Source(StrEnum):
    """Origin of a finding."""

    STATIC = "static"
    LLM = "llm"
    EXTERNAL = "external"


class Location(BaseModel):
    """Position in the audited repository.

    Attributes:
        file: POSIX path relative to the repository root.
        line: First line, 1-based; ``None`` for file-level findings.
        end_line: Last line, 1-based and inclusive; requires ``line``.
    """

    model_config = ConfigDict(frozen=True)

    file: str
    line: int | None = Field(default=None, ge=1)
    end_line: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def _check_range(self) -> Location:
        """Reject an ``end_line`` without ``line`` or before ``line``."""
        if self.end_line is not None:
            if self.line is None:
                raise ValueError("end_line sans line")
            if self.end_line < self.line:
                raise ValueError("end_line doit être >= line")
        return self


class Finding(BaseModel):
    """A detected problem, whatever its source (static analysis, LLM or external tool).

    Attributes:
        axis: Audit axis the finding belongs to.
        rule_id: Rule identifier shared by static detectors and LLM checklists.
        title: Short human-readable title.
        severity: Normalised severity.
        location: Main location of the problem.
        evidence: Code excerpt proving the problem (secrets must be masked).
        recommendation: Suggested fix.
        sources: Every source that reported this finding.
        confidence: Confidence between 0 and 1.
        occurrences: Additional locations of the same problem.
    """

    axis: Axis
    rule_id: str
    title: str
    severity: Severity
    location: Location
    evidence: str = ""
    recommendation: str = ""
    sources: set[Source] = Field(default_factory=set)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    occurrences: list[Location] = Field(default_factory=list)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def id(self) -> str:
        """Stable identifier such as ``SEC-3f2a91c0``, used in reports and for resuming."""
        raw = f"{self.axis.value}|{self.rule_id}|{self.location.file}|{self.location.line}"
        digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:8]
        return f"{self.axis.prefix}-{digest}"

    def key(self) -> tuple[Axis, str, str]:
        """Return the coarse grouping key used by the aggregator (step 05)."""
        return (self.axis, self.rule_id, self.location.file)
