"""Finding data model shared by every stage."""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field

AXES = ("accessibility", "security", "green")
AXIS_LABEL = {
    "accessibility": "Accessibility",
    "security": "Security",
    "green": "Green IT",
}
SEVERITIES = ("critical", "major", "minor")
SEV_RANK = {"critical": 0, "major": 1, "minor": 2}
CONFIDENCES = ("high", "medium", "low")


@dataclass
class Finding:
    axis: str               # accessibility | security | green
    rule: str               # rule id, e.g. "a11y.img-alt"
    title: str
    file: str               # POSIX path relative to the repo root
    line: int | None        # 1-based, None for whole-file findings
    snippet: str            # the offending line, secrets already masked
    severity: str           # critical | major | minor
    fix: str
    references: list[str] = field(default_factory=list)
    source: str = "rule"    # rule | gitleaks | semgrep | osv-scanner | html-validate | eslint | llm:<model>
    confidence: str = "high"
    detail: str = ""
    patch: str = ""         # corrected code suggested by the fixer
    patch_explanation: str = ""
    status: str = "kept"    # kept | to_confirm | rejected
    reject_reason: str = ""
    severity_note: str = ""   # why the threat model raised or lowered the severity
    patch_status: str = ""    # proven (the rule no longer fires on the patched copy) | proposed
    patch_file: str = ""      # patches/<id>.diff, relative to the report folder
    patch_diff: str = ""      # unified diff of the patch against the audited file

    @property
    def id(self) -> str:
        base = f"{self.axis}|{self.rule}|{self.file}|{self.line}|{self.snippet.strip()[:80]}"
        return hashlib.sha1(base.encode("utf-8", "replace")).hexdigest()[:10]

    def key(self) -> tuple:
        """Same axis, same rule family, same place."""
        family = self.rule.split(".")[1] if "." in self.rule else self.rule
        return (self.axis, family, self.file, self.line)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["id"] = self.id
        return d

    @staticmethod
    def from_dict(d: dict) -> "Finding":
        d = dict(d)
        d.pop("id", None)
        return Finding(**d)


def sort_key(f: Finding):
    return (SEV_RANK.get(f.severity, 9), AXES.index(f.axis) if f.axis in AXES else 9, f.file, f.line or 0)


# Rule pairs describing the same problem at the same place: keep the first one.
EQUIVALENT = [("a11y.heading-h1", "a11y.heading-order"), ("a11y.link-name", "a11y.img-alt"),
              ("a11y.button-name", "a11y.img-alt")]


def dedupe(findings: list[Finding]) -> list[Finding]:
    """Merge duplicates, keeping the most severe finding and the union of sources.

    Findings from different sources one line apart (one statement split over two lines) are merged too.
    """
    best: dict[tuple, Finding] = {}
    for f in sorted(findings, key=lambda x: (x.file, x.line or 0)):
        k = f.key()
        if k not in best and f.line and f.axis != "accessibility":
            src = f.source.split("+")[0]
            for dl in (-1, 1):
                k2 = (k[0], k[1], k[2], f.line + dl)
                if k2 in best and src not in best[k2].source:
                    k = k2
                    break
        cur = best.get(k)
        if cur is None:
            best[k] = f
            continue
        keep, other = (f, cur) if SEV_RANK[f.severity] < SEV_RANK[cur.severity] else (cur, f)
        if other.source not in keep.source:
            keep.source = f"{keep.source}+{other.source}"
        if not keep.patch and other.patch:
            keep.patch = other.patch
            keep.patch_explanation = other.patch_explanation
        for r in other.references:
            if r not in keep.references:
                keep.references.append(r)
        best[k] = keep
    out = list(best.values())
    at = {(f.file, f.line, f.rule) for f in out}
    out = [f for f in out if not any(f.rule == drop and (f.file, f.line, keep) in at for keep, drop in EQUIVALENT)]
    return sorted(out, key=sort_key)
