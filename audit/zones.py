"""Test code is never deployed, and its "secrets" are usually fake credentials.

On real repos (e.g. OWASP Juice Shop), close to 40% of raw findings were in tests.
They are not hidden, but put in their place:
- accessibility, green IT and http:// links in tests: dropped (nothing is served to users);
- security in tests: severity lowered one level, one finding per rule and per file.
"""
from __future__ import annotations

import re

from .findings import SEVERITIES, Finding

TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|spec|specs|e2e|cypress|fixtures?|__mocks__|testdata)(/|$)"
                       r"|\.(spec|test|cy|e2e)\.[cm]?[jt]sx?$|(^|/)test_[^/]+\.py$|_test\.(py|go)$")
DROP_IN_TESTS = ("a11y.", "green.", "sec.http", "sec.dependency-pin")


def is_test(path: str) -> bool:
    return bool(TEST_PATH.search(path or ""))


def apply(findings: list[Finding]) -> tuple[list[Finding], dict]:
    out: list[Finding] = []
    groups: dict[tuple[str, str], Finding] = {}
    stats = {"test_findings_dropped": 0, "test_findings_grouped": 0, "test_files": set()}
    for f in findings:
        if not is_test(f.file) or f.rule.endswith(".llm"):
            out.append(f)
            continue
        stats["test_files"].add(f.file)
        if f.rule.startswith(DROP_IN_TESTS):
            stats["test_findings_dropped"] += 1
            continue
        key = (f.rule, f.file)
        if key in groups:
            g = groups[key]
            g.occurrences = getattr(g, "occurrences", 1) + 1
            stats["test_findings_grouped"] += 1
            continue
        i = SEVERITIES.index(f.severity) if f.severity in SEVERITIES else 0
        f.severity = SEVERITIES[min(i + 1, len(SEVERITIES) - 1)]
        f.detail = ("Test code (never deployed): severity lowered one level. " + (f.detail or "")).strip()
        groups[key] = f
        out.append(f)
    for g in groups.values():
        n = getattr(g, "occurrences", 1)
        if n > 1:
            g.detail += f" Same problem on {n - 1} other line(s) of this test file."
    stats["test_files"] = len(stats["test_files"])
    return out, stats
