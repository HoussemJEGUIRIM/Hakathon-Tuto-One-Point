"""Tests of step 05: deduplication, merging, grouping, severity policy and the queue consumer."""

import asyncio
import random

from auditor.aggregate import FindingAggregator, FindingsConsumer, SeverityPolicy
from auditor.detectors.base import make_finding
from auditor.models import Axis, Severity, Source


def finding(
    rule="SEC-SQL-INJECTION",
    file="server.js",
    line=11,
    *,
    source=Source.STATIC,
    confidence=0.9,
    severity=Severity.CRITICAL,
    title=None,
    recommendation="",
    axis=None,
):
    """Return a finding with sensible defaults."""
    axis = (
        axis or {"SEC": Axis.SECURITY, "A11Y": Axis.ACCESSIBILITY, "GREEN": Axis.GREEN_IT}[rule.split("-")[0]]
    )
    return make_finding(
        axis=axis,
        rule_id=rule,
        title=title or f"titre {rule}",
        severity=severity,
        file=file,
        line=line,
        evidence=f"preuve {source.value} {line}",
        recommendation=recommendation,
        confidence=confidence,
        source=source,
    )


def snapshot(*findings):
    """Aggregate findings and return the snapshot."""
    aggregator = FindingAggregator()
    aggregator.add_many(list(findings))
    return aggregator.snapshot()


def test_static_and_llm_on_nearby_lines_merge():
    (merged,) = snapshot(
        finding(line=42),
        finding(
            line=43, source=Source.LLM, confidence=0.6, recommendation="Utiliser des requêtes paramétrées"
        ),
    ).reported
    assert merged.sources == {Source.STATIC, Source.LLM}
    assert merged.confidence == 0.98  # max(0.9, 0.6) + 0.15, capped
    assert merged.evidence == "preuve static 42" and merged.location.line == 42
    assert merged.recommendation == "Utiliser des requêtes paramétrées"
    assert [o.line for o in merged.occurrences] == [43]


def test_distant_lines_stay_separate():
    assert len(snapshot(finding(line=42), finding(line=60, source=Source.LLM, confidence=0.6)).reported) == 2


def test_static_findings_on_adjacent_lines_are_distinct():
    rules = [
        finding("SEC-VULN-DEP", "package.json", n, severity=Severity.MAJOR, title=f"paquet {n}")
        for n in (5, 7, 8)
    ]
    assert len(snapshot(*rules).reported) == 3


def test_llm_duplicates_from_overlapping_chunks_merge():
    (merged,) = snapshot(
        finding(line=50, source=Source.LLM, confidence=0.6),
        finding(line=51, source=Source.LLM, confidence=0.6),
    ).reported
    assert merged.confidence == 0.6  # same source: no agreement bonus


def test_many_occurrences_are_grouped():
    findings = [finding("A11Y-IMG-ALT", "index.html", n, severity=Severity.MAJOR) for n in range(1, 81, 2)]
    (grouped,) = snapshot(*findings).reported
    assert len(grouped.occurrences) == 39 and grouped.title.endswith("(40 occurrences)")


def test_dependency_findings_are_never_grouped():
    findings = [
        finding("SEC-UNPINNED-DEP", "package.json", n, severity=Severity.MINOR, title=f"dep {n}")
        for n in range(1, 30, 3)
    ]
    assert len(snapshot(*findings).reported) == 10


def test_severity_floor_and_ceiling():
    raised = snapshot(finding(severity=Severity.MINOR, source=Source.LLM, confidence=0.6)).reported[0]
    assert raised.severity is Severity.MAJOR
    capped = snapshot(finding("A11Y-HEADINGS", "a.html", 3, severity=Severity.CRITICAL)).reported[0]
    assert capped.severity is Severity.MINOR
    other = snapshot(finding("SEC-OTHER", severity=Severity.CRITICAL, confidence=0.5)).reported[0]
    assert other.severity is Severity.MAJOR


def test_test_code_is_downgraded_except_secrets():
    xss = snapshot(finding("SEC-XSS", "tests/a.js", 1, severity=Severity.MAJOR)).reported[0]
    secret = snapshot(finding("SEC-SECRET", "tests/a.js", 1, severity=Severity.CRITICAL)).reported[0]
    assert xss.severity is Severity.MINOR and secret.severity is Severity.CRITICAL
    assert (
        SeverityPolicy().apply(finding("SEC-XSS", "src/a.js", 1, severity=Severity.MAJOR)) is Severity.MAJOR
    )


def test_low_confidence_goes_to_appendix_and_counts():
    result = snapshot(
        finding(),
        finding("SEC-XSS", "app.js", 6, source=Source.LLM, confidence=0.35, severity=Severity.MAJOR),
    )
    assert [f.rule_id for f in result.reported] == ["SEC-SQL-INJECTION"]
    assert [f.rule_id for f in result.low_confidence] == ["SEC-XSS"]
    assert result.counts["security"] == {"critical": 1, "major": 0, "minor": 0}
    assert result.counts["accessibility"] == {"critical": 0, "major": 0, "minor": 0}


def test_other_rules_merge_only_with_similar_titles():
    a = finding("SEC-OTHER", line=10, source=Source.LLM, confidence=0.5, title="Mot de passe en dur")
    b = finding("SEC-OTHER", line=11, source=Source.LLM, confidence=0.5, title="Mot de passe en dur ici")
    c = finding("SEC-OTHER", line=11, source=Source.LLM, confidence=0.5, title="Fuite de logs")
    assert len(snapshot(a, b, c).reported) == 2


def test_snapshot_does_not_depend_on_arrival_order():
    findings = [
        finding(line=42),
        finding(line=43, source=Source.LLM, confidence=0.6),
        finding("SEC-XSS", "app.js", 6, severity=Severity.MAJOR),
        *[finding("A11Y-IMG-ALT", "i.html", n, severity=Severity.MAJOR) for n in range(1, 20, 3)],
    ]
    reference = snapshot(*findings).model_dump()
    for seed in range(5):
        shuffled = findings[:]
        random.Random(seed).shuffle(shuffled)
        assert snapshot(*shuffled).model_dump() == reference


def test_top_orders_by_severity_then_occurrences():
    result = snapshot(
        finding("SEC-XSS", "a.js", 1, severity=Severity.MAJOR),
        finding(),
        *[finding("A11Y-IMG-ALT", "i.html", n, severity=Severity.MAJOR) for n in range(1, 30, 3)],
    )
    assert [f.rule_id for f in result.top(3)] == ["SEC-SQL-INJECTION", "A11Y-IMG-ALT", "SEC-XSS"]


async def test_consumer_persists_then_aggregates_until_sentinel():
    aggregator = FindingAggregator()
    persisted = []

    async def persist(batch):
        """Record what would be checkpointed."""
        persisted.extend(batch)

    queue = asyncio.Queue()
    consumer = FindingsConsumer(aggregator, persist=persist)
    task = asyncio.create_task(consumer.run(queue))
    await queue.put([finding()])
    await queue.put([finding("SEC-XSS", "a.js", 2, severity=Severity.MAJOR)])
    await queue.put(None)
    await asyncio.wait_for(task, 1)
    assert consumer.received == 2 and len(persisted) == 2 and len(aggregator) == 2
