"""Tests of the shared data models."""

import pickle

import pytest
from pydantic import ValidationError

from auditor.models import Axis, Finding, Location, Severity, Source


def make_finding(**overrides):
    """Return a security finding, with optional field overrides."""
    values = dict(
        axis=Axis.SECURITY,
        rule_id="SEC-XSS",
        title="innerHTML avec donnée utilisateur",
        severity=Severity.MAJOR,
        location=Location(file="src/app.js", line=42),
        sources={Source.STATIC},
        confidence=0.9,
    )
    values.update(overrides)
    return Finding(**values)


def test_id_is_stable_and_prefixed():
    a, b = make_finding(), make_finding(title="autre titre", confidence=0.3)
    assert a.id == b.id
    assert a.id.startswith("SEC-") and len(a.id) == len("SEC-") + 8


def test_id_changes_with_location_or_rule():
    base = make_finding()
    assert base.id != make_finding(location=Location(file="src/app.js", line=43)).id
    assert base.id != make_finding(rule_id="SEC-SQL-INJECTION").id


@pytest.mark.parametrize("axis, prefix", [(Axis.ACCESSIBILITY, "A11Y-"), (Axis.GREEN_IT, "GREEN-")])
def test_id_prefix_per_axis(axis, prefix):
    assert make_finding(axis=axis).id.startswith(prefix)


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("critical", Severity.CRITICAL),
        (" Critique ", Severity.CRITICAL),
        ("high", Severity.CRITICAL),
        ("majeure", Severity.MAJOR),
        ("MEDIUM", Severity.MAJOR),
        ("mineure", Severity.MINOR),
        ("n'importe quoi", Severity.MINOR),
    ],
)
def test_severity_parse(raw, expected):
    assert Severity.parse(raw) is expected


def test_severity_rank_order():
    assert Severity.CRITICAL.rank > Severity.MAJOR.rank > Severity.MINOR.rank


def test_location_validation():
    Location(file="a.html")  # niveau fichier, sans ligne
    with pytest.raises(ValidationError):
        Location(file="a.html", line=0)
    with pytest.raises(ValidationError):
        Location(file="a.html", line=10, end_line=5)
    with pytest.raises(ValidationError):
        Location(file="a.html", end_line=5)


def test_confidence_bounds():
    with pytest.raises(ValidationError):
        make_finding(confidence=1.5)


def test_json_roundtrip_keeps_id():
    finding = make_finding(occurrences=[Location(file="src/app.js", line=50)])
    data = finding.model_dump(mode="json")
    assert data["id"] == finding.id
    data.pop("id")
    assert Finding.model_validate(data) == finding


def test_picklable_for_process_pool():
    finding = make_finding()
    assert pickle.loads(pickle.dumps(finding)) == finding


def test_key():
    assert make_finding().key() == (Axis.SECURITY, "SEC-XSS", "src/app.js")
