"""Severity policy: floors and ceilings per rule, downgrade in test code."""

from __future__ import annotations

import re

from auditor.models import Finding, Severity

DEFAULT_FLOORS: dict[str, Severity] = {
    "SEC-SECRET": Severity.CRITICAL,
    "SEC-ENV-COMMITTED": Severity.CRITICAL,
    "SEC-SQL-INJECTION": Severity.MAJOR,
    "SEC-CMD-INJECTION": Severity.MAJOR,
}
DEFAULT_CEILINGS: dict[str, Severity] = {
    "A11Y-HEADINGS": Severity.MINOR,
    "GREEN-IMG-FORMAT": Severity.MAJOR,
    "GREEN-THIRD-PARTY": Severity.MAJOR,
}
OTHER_CEILING = Severity.MAJOR
NEVER_DOWNGRADED = frozenset({"SEC-SECRET", "SEC-ENV-COMMITTED"})

_TEST_PATH_RE = re.compile(r"(?i)(^|/)(tests?|__tests__|spec|fixtures?|examples?)/")
_ORDER = [Severity.MINOR, Severity.MAJOR, Severity.CRITICAL]


def _bounded(severity: Severity, floor: Severity | None, ceiling: Severity | None) -> Severity:
    """Clamp a severity between a floor and a ceiling."""
    if floor is not None and severity.rank < floor.rank:
        severity = floor
    if ceiling is not None and severity.rank > ceiling.rank:
        severity = ceiling
    return severity


class SeverityPolicy:
    """Fixed rules applied to every finding so that the LLM can neither inflate nor hide severities.

    Args:
        floors: Minimum severity per rule.
        ceilings: Maximum severity per rule.
    """

    def __init__(
        self, floors: dict[str, Severity] | None = None, ceilings: dict[str, Severity] | None = None
    ) -> None:
        """Use the default tables when none are given."""
        self.floors = DEFAULT_FLOORS if floors is None else floors
        self.ceilings = DEFAULT_CEILINGS if ceilings is None else ceilings

    def apply(self, finding: Finding) -> Severity:
        """Return the policy severity of a finding.

        Findings in tests, fixtures or examples lose one level, except secrets, which stay
        critical wherever they are.
        """
        rule = finding.rule_id
        ceiling = self.ceilings.get(rule, OTHER_CEILING if rule.endswith("-OTHER") else None)
        severity = _bounded(finding.severity, self.floors.get(rule), ceiling)
        if rule not in NEVER_DOWNGRADED and _TEST_PATH_RE.search(finding.location.file):
            severity = _ORDER[max(0, _ORDER.index(severity) - 1)]
        return severity
