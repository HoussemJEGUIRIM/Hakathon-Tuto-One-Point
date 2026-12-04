"""Which findings open the report (lot G1): a Top 10 that shows the three axes, and a Top 3 per axis.

- At most 2 findings of the same rule (model findings are all different, even under one rule id).
- Every axis that has a critical or major finding gets at least 2 places.
- All vulnerable dependencies make one line ("N vulnerable dependencies, worst: ..."), placed after the
  problems in the project's own code of the same severity: a transitive package (form-data, tar) must not
  push a stored XSS or an IDOR out of the list.
"""
from __future__ import annotations

from dataclasses import dataclass

from .findings import AXES, SEV_RANK, Finding

DEPENDENCY = "sec.dependency"


@dataclass
class Item:
    finding: Finding
    title: str          # what the line says (the finding's title, or the dependency summary)
    more: int = 0       # other findings of the same rule not shown in the list


def kind(f: Finding) -> str:
    return f.id if f.source.startswith("llm") else f.rule


def _package(f: Finding) -> str:
    if "@" in f.snippet:
        return f.snippet.replace("@", " ", 1)
    return f.title.split(":", 1)[-1].strip() or f.title


# within one severity, what an attacker can use directly comes first (injection, broken access control)
DIRECT_IMPACT = ("sec.sqli", "sec.nosqli", "sec.cmdi", "sec.xss", "sec.eval", "sec.path", "sec.ssrf", "sec.xxe",
                 "sec.deserial", "sec.secret", "sec.static-root")
ACCESS_REFS = ("CWE-862", "CWE-863", "CWE-639", "CWE-284", "CWE-89", "CWE-79", "A01:2025")


def _impact(f: Finding) -> int:
    if f.rule.startswith(DIRECT_IMPACT):
        return 0
    if f.source.startswith("llm") and any(r.startswith(ACCESS_REFS) or r.endswith(ACCESS_REFS) for r in f.references):
        return 0
    return 1


def _priority(f: Finding) -> tuple:
    return (SEV_RANK.get(f.severity, 9), 1 if f.rule == DEPENDENCY else 0, _impact(f),
            AXES.index(f.axis) if f.axis in AXES else 9, f.file, f.line or 0)


def _dependency_item(deps: list[Finding]) -> Item:
    worst = min(deps, key=lambda f: (SEV_RANK.get(f.severity, 9), "transitive" in f.detail.lower(), f.file,
                                     f.line or 0))
    if len(deps) == 1:
        return Item(worst, worst.title)
    return Item(worst, f"{len(deps)} vulnerable dependencies, worst: {_package(worst)}")


def top(kept: list[Finding], n: int = 10, per_axis: int = 2, per_rule: int = 2) -> list[Item]:
    deps = [f for f in kept if f.rule == DEPENDENCY]
    pool = sorted([f for f in kept if f.rule != DEPENDENCY] + ([_dependency_item(deps).finding] if deps else []),
                  key=_priority)
    chosen: list[Finding] = []
    count: dict[str, int] = {}

    def take(f: Finding) -> bool:
        if f in chosen or count.get(kind(f), 0) >= per_rule or len(chosen) >= n:
            return False
        chosen.append(f)
        count[kind(f)] = count.get(kind(f), 0) + 1
        return True

    for axis in AXES:  # reserved places
        mine = [f for f in pool if f.axis == axis]
        if any(f.severity in ("critical", "major") for f in mine):
            got = 0
            for f in mine:
                if got >= per_axis:
                    break
                got += take(f)
    # remaining places: severity first, then the axes take turns (no axis wins a tie just by its rank)
    for sev in sorted({SEV_RANK.get(f.severity, 9) for f in pool}):
        queues = [[f for f in pool if SEV_RANK.get(f.severity, 9) == sev and f.axis == a] for a in AXES]
        queues.append([f for f in pool if SEV_RANK.get(f.severity, 9) == sev and f.axis not in AXES])
        while any(queues) and len(chosen) < n:
            for q in queues:
                while q and not take(q.pop(0)) and len(chosen) < n:
                    pass
    chosen.sort(key=_priority)
    out = []
    for f in chosen:
        if f.rule == DEPENDENCY and deps:
            out.append(_dependency_item(deps))
            continue
        same = [x for x in kept if kind(x) == kind(f)]
        shown = sum(1 for x in chosen if kind(x) == kind(f))
        last = [x for x in chosen if kind(x) == kind(f)][-1] is f
        out.append(Item(f, f.title, len(same) - shown if last else 0))
    return out


def top_per_axis(kept: list[Finding], n: int = 3) -> dict[str, list[Item]]:
    out = {}
    for axis in AXES:
        mine = [f for f in kept if f.axis == axis]
        if mine:
            out[axis] = top(mine, n=n, per_axis=0, per_rule=1)
    return out
