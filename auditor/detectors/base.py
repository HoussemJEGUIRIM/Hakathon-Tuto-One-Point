"""Base classes and helpers shared by the static detectors."""

from __future__ import annotations

import bisect
import math
import re
from abc import ABC, abstractmethod
from collections import Counter
from typing import ClassVar

from pydantic import BaseModel, Field

from auditor.explore.models import FileKind, RepoInventory, SourceFile
from auditor.models import Axis, Finding, Location, Severity, Source

#: Findings below this confidence are hints for the LLM, not report entries.
HINT_THRESHOLD = 0.5
#: Typical confidence levels used by the detectors.
CONFIDENT = 0.9
LIKELY = 0.7
POSSIBLE = 0.6
HINT = 0.45

EVIDENCE_MAX_CHARS = 200

#: Every kind that may hold readable text (SVG images included).
TEXT_KINDS = frozenset(FileKind) - {FileKind.LOCKFILE, FileKind.FONT, FileKind.MEDIA, FileKind.BINARY}
#: Kinds holding executable code.
CODE_KINDS = frozenset({FileKind.SCRIPT, FileKind.MARKUP})


class FileScanResult(BaseModel):
    """Outcome of the static analysis of one file.

    Attributes:
        path: Path of the analysed file.
        findings: Confident findings, sent to the aggregator.
        hints: Low-confidence findings, passed to the LLM to confirm or dismiss.
        errors: Detector failures, as ``"RULE: Error: message"``.
        duration_s: Analysis time of the file.
    """

    path: str
    findings: list[Finding] = Field(default_factory=list)
    hints: list[Finding] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    duration_s: float = 0.0


class RepoScanResult(BaseModel):
    """Outcome of the repository-level detectors.

    Attributes:
        findings: Confident findings.
        hints: Low-confidence findings.
        errors: Detector failures.
    """

    findings: list[Finding] = Field(default_factory=list)
    hints: list[Finding] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


def split_by_confidence(findings: list[Finding]) -> tuple[list[Finding], list[Finding]]:
    """Split findings into confident findings and hints, using :data:`HINT_THRESHOLD`."""
    confident = [f for f in findings if f.confidence >= HINT_THRESHOLD]
    hints = [f for f in findings if f.confidence < HINT_THRESHOLD]
    return confident, hints


class LineIndex:
    """Map character offsets of a text to 1-based line numbers.

    Args:
        text: Text with LF line endings.
    """

    def __init__(self, text: str) -> None:
        """Index the start offset of every line."""
        self._text = text
        self._starts = [0, *(m.end() for m in re.finditer("\n", text))]

    def line_of(self, offset: int) -> int:
        """Return the 1-based line containing ``offset``."""
        return bisect.bisect_right(self._starts, offset)

    def line_text(self, line: int) -> str:
        """Return the text of a 1-based line, without its line ending."""
        start = self._starts[line - 1]
        end = self._text.find("\n", start)
        return self._text[start:] if end == -1 else self._text[start:end]


def snippet(text: str) -> str:
    """Return ``text`` stripped and truncated to :data:`EVIDENCE_MAX_CHARS`."""
    text = text.strip()
    return text if len(text) <= EVIDENCE_MAX_CHARS else text[:EVIDENCE_MAX_CHARS] + "…"


def mask_secret(value: str) -> str:
    """Mask a secret, keeping its first 4 characters only when it is long enough to stay secret."""
    return f"{value[:4]}****" if len(value) > 8 else "****"


def shannon_entropy(value: str) -> float:
    """Return the Shannon entropy of a string, in bits per character."""
    if not value:
        return 0.0
    counts = Counter(value)
    total = len(value)
    return -sum(n / total * math.log2(n / total) for n in counts.values())


def make_finding(
    *,
    axis: Axis,
    rule_id: str,
    title: str,
    severity: Severity,
    file: str,
    line: int | None = None,
    evidence: str = "",
    recommendation: str = "",
    confidence: float,
    source: Source = Source.STATIC,
) -> Finding:
    """Build a finding with a masked-ready evidence snippet.

    Args:
        axis: Audit axis.
        rule_id: Rule identifier.
        title: Short title, in French.
        severity: Severity.
        file: File path, relative to the repository.
        line: 1-based line, or ``None`` for a file-level finding.
        evidence: Proof of the problem (secrets must already be masked).
        recommendation: Suggested fix, in French.
        confidence: Confidence between 0 and 1.
        source: Origin of the finding.

    Returns:
        The finding.
    """
    return Finding(
        axis=axis,
        rule_id=rule_id,
        title=title,
        severity=severity,
        location=Location(file=file, line=line),
        evidence=snippet(evidence),
        recommendation=recommendation,
        sources={source},
        confidence=confidence,
    )


class Detector(ABC):
    """A stateless file-level detector.

    Subclasses must be defined at module level and keep no state, so that they can run
    in worker processes.
    """

    rule_id: ClassVar[str]
    axis: ClassVar[Axis]
    default_severity: ClassVar[Severity]
    kinds: ClassVar[frozenset[FileKind]]
    title: ClassVar[str]
    recommendation: ClassVar[str]
    #: Minified files are skipped unless a detector opts in (secrets are still worth finding there).
    scan_minified: ClassVar[bool] = False

    def applies_to(self, file: SourceFile) -> bool:
        """Return whether the detector should analyse ``file``."""
        return (
            file.kind in self.kinds
            and bool(file.content)
            and (self.scan_minified or not file.is_minified)
        )

    @abstractmethod
    def detect(self, file: SourceFile) -> list[Finding]:
        """Return the findings of this detector on ``file``."""

    def finding(
        self,
        file: SourceFile,
        line: int | None,
        evidence: str,
        *,
        confidence: float,
        severity: Severity | None = None,
        title: str | None = None,
        recommendation: str | None = None,
        rule_id: str | None = None,
    ) -> Finding:
        """Build a finding using the detector's defaults for omitted fields."""
        return make_finding(
            axis=self.axis,
            rule_id=rule_id or self.rule_id,
            title=title or self.title,
            severity=severity or self.default_severity,
            file=file.path,
            line=line,
            evidence=evidence,
            recommendation=recommendation or self.recommendation,
            confidence=confidence,
        )


class RepoDetector(ABC):
    """A detector working on the whole inventory (metadata, manifests, skipped directories)."""

    name: ClassVar[str]

    @abstractmethod
    def detect(self, inventory: RepoInventory) -> list[Finding]:
        """Return the findings of this detector on the inventory."""
