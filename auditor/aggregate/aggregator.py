"""Deduplicate, merge and group findings from every source into a deterministic snapshot."""

from __future__ import annotations

import re
from itertools import groupby

from pydantic import BaseModel, Field

from auditor.aggregate.severity import SeverityPolicy
from auditor.models import Axis, Finding, Location, Severity, Source

LINE_TOLERANCE = 2
AGREEMENT_BONUS = 0.15
CONFIDENCE_CAP = 0.98
#: Rules whose findings are distinct by nature (one per package): never collapsed into one finding.
NEVER_GROUPED = frozenset({"SEC-VULN-DEP", "SEC-UNPINNED-DEP", "GREEN-HEAVY-DEP"})
_WORD_RE = re.compile(r"\w+")


class AggregatedFindings(BaseModel):
    """A snapshot of the aggregated findings.

    Attributes:
        reported: Findings above the confidence threshold, sorted by severity then location.
        low_confidence: Findings below the threshold (report appendix « À vérifier »).
        counts: Reported findings per axis and severity.
    """

    reported: list[Finding] = Field(default_factory=list)
    low_confidence: list[Finding] = Field(default_factory=list)
    counts: dict[str, dict[str, int]] = Field(default_factory=dict)

    def by_axis(self, axis: Axis) -> list[Finding]:
        """Return the reported findings of one axis."""
        return [f for f in self.reported if f.axis is axis]

    def top(self, count: int = 10) -> list[Finding]:
        """Return the most important findings: severity first, then number of occurrences."""

        def importance(finding: Finding) -> tuple:
            """Sort key: severity, occurrences, confidence, then path."""
            return (
                -finding.severity.rank,
                -len(finding.occurrences),
                -finding.confidence,
                finding.location.file,
            )

        return sorted(self.reported, key=importance)[:count]

    @property
    def total(self) -> int:
        """Number of reported findings."""
        return len(self.reported)


def _sort_key(finding: Finding) -> tuple:
    """Total order on findings, so that the result never depends on arrival order."""
    return (
        finding.axis.value,
        finding.rule_id,
        finding.location.file,
        finding.location.line or 0,
        -finding.confidence,
        sorted(s.value for s in finding.sources),
        finding.title,
        finding.evidence,
        finding.recommendation,
        finding.severity.value,
    )


def _jaccard(first: str, second: str) -> float:
    """Word-level Jaccard similarity of two titles."""
    a, b = set(_WORD_RE.findall(first.lower())), set(_WORD_RE.findall(second.lower()))
    return len(a & b) / len(a | b) if a | b else 1.0


class FindingAggregator:
    """Collect raw findings and compute merged snapshots.

    Raw findings are kept as received; :meth:`snapshot` recomputes the merge from a sorted copy,
    so the result is identical whatever the arrival order (which makes resuming exact).

    Args:
        policy: Severity policy.
        report_threshold: Minimum confidence to appear in the report body.
        group_after: Clusters of one rule in one file beyond which they become a single finding.
    """

    def __init__(
        self, policy: SeverityPolicy | None = None, report_threshold: float = 0.5, group_after: int = 3
    ) -> None:
        """Start empty."""
        self.policy = policy or SeverityPolicy()
        self.report_threshold = report_threshold
        self.group_after = group_after
        self._raw: list[Finding] = []

    def __len__(self) -> int:
        """Number of raw findings received."""
        return len(self._raw)

    def add(self, finding: Finding) -> None:
        """Record one raw finding."""
        self._raw.append(finding)

    def add_many(self, findings: list[Finding]) -> None:
        """Record raw findings."""
        self._raw.extend(findings)

    def snapshot(self) -> AggregatedFindings:
        """Return the merged, grouped and policy-checked findings."""
        merged: list[Finding] = []
        ordered = sorted(self._raw, key=_sort_key)
        for (_, rule_id, _), group in groupby(ordered, key=lambda f: (f.axis, f.rule_id, f.location.file)):
            clusters = self._cluster(list(group))
            findings = [self._merge(cluster) for cluster in clusters]
            if len(findings) > self.group_after and rule_id not in NEVER_GROUPED:
                findings = [self._group(findings)]
            merged.extend(findings)

        final = []
        for finding in merged:
            severity = self.policy.apply(finding)
            final.append(
                finding.model_copy(update={"severity": severity}) if severity != finding.severity else finding
            )
        final.sort(
            key=lambda f: (-f.severity.rank, f.axis.value, f.location.file, f.location.line or 0, f.rule_id)
        )
        reported = [f for f in final if f.confidence >= self.report_threshold]
        low = [f for f in final if f.confidence < self.report_threshold]
        # every axis appears, even without findings
        counts = {axis.value: {severity.value: 0 for severity in Severity} for axis in Axis}
        for finding in reported:
            counts[finding.axis.value][finding.severity.value] += 1
        return AggregatedFindings(reported=reported, low_confidence=low, counts=counts)

    @staticmethod
    def _same_problem(first: Finding, second: Finding) -> bool:
        """Return whether two findings of one (axis, rule, file) describe the same problem.

        Line tolerance only applies when the LLM is involved (it often misses the line by one or
        two, and chunks overlap): two static findings on different lines are distinct problems.
        """
        a, b = first.location.line, second.location.line
        if (a is None) != (b is None):
            return False
        if a != b:
            llm_involved = Source.LLM in first.sources or Source.LLM in second.sources
            if not llm_involved or abs(a - b) > LINE_TOLERANCE:  # type: ignore[operator]
                return False
        elif (
            first.sources == second.sources
            and Source.LLM not in first.sources
            and first.title != second.title
        ):
            return False  # e.g. two advisories reported by the same static rule on one line
        if first.rule_id.endswith("-OTHER"):
            return _jaccard(first.title, second.title) >= 0.5
        return True

    @classmethod
    def _cluster(cls, findings: list[Finding]) -> list[list[Finding]]:
        """Group the findings of one (axis, rule, file) that describe the same problem."""
        clusters: list[list[Finding]] = []
        for finding in findings:
            for cluster in clusters:
                if any(cls._same_problem(member, finding) for member in cluster):
                    cluster.append(finding)
                    break
            else:
                clusters.append([finding])
        return clusters

    @staticmethod
    def _merge(cluster: list[Finding]) -> Finding:
        """Merge findings describing the same problem."""
        if len(cluster) == 1:
            return cluster[0]
        sources = set().union(*(f.sources for f in cluster))
        confidence = max(f.confidence for f in cluster)
        if len(sources) > 1:  # independent sources agree
            confidence = min(CONFIDENCE_CAP, confidence + AGREEMENT_BONUS)
        exact = [f for f in cluster if f.sources & {Source.STATIC, Source.EXTERNAL} and f.evidence]
        evidence_source = (
            exact[0]
            if exact
            else min((f for f in cluster if f.evidence), key=lambda f: len(f.evidence), default=cluster[0])
        )
        llm_advice = [f.recommendation for f in cluster if Source.LLM in f.sources and f.recommendation]
        recommendation = (
            llm_advice[0] if llm_advice else next((f.recommendation for f in cluster if f.recommendation), "")
        )
        main = min(cluster, key=lambda f: f.location.line or 0)
        title_source = exact[0] if exact else max(cluster, key=lambda f: f.confidence)
        lines = sorted({f.location.line for f in cluster if f.location.line is not None})
        occurrences = [Location(file=main.location.file, line=n) for n in lines if n != main.location.line]
        return main.model_copy(
            update={
                "title": title_source.title,
                "severity": max((f.severity for f in cluster), key=lambda s: s.rank),
                "evidence": evidence_source.evidence,
                "recommendation": recommendation,
                "sources": sources,
                "confidence": confidence,
                "occurrences": occurrences,
            }
        )

    @staticmethod
    def _group(findings: list[Finding]) -> Finding:
        """Collapse many findings of one rule in one file into a single finding with occurrences."""
        main = min(findings, key=lambda f: f.location.line or 0)
        lines = sorted(
            {loc.line for f in findings for loc in (f.location, *f.occurrences) if loc.line is not None}
        )
        return main.model_copy(
            update={
                "title": f"{main.title} ({len(lines)} occurrences)",
                "severity": max((f.severity for f in findings), key=lambda s: s.rank),
                "sources": set().union(*(f.sources for f in findings)),
                "confidence": max(f.confidence for f in findings),
                "occurrences": [
                    Location(file=main.location.file, line=n) for n in lines if n != main.location.line
                ],
            }
        )
