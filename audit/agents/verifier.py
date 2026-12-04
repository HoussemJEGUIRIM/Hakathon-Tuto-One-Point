"""Verifier and fixer agents.

1. Anchoring (deterministic): the snippet quoted by the model must be at the given line (+/-3),
   otherwise it is moved if it appears once in the file, otherwise the finding is rejected.
2. Second opinion (model): each model finding gets another call that answers valid/invalid/uncertain.
   A weak model (not in [review] trusted_verifiers) cannot reject a critical or major finding: it goes
   to "to confirm" instead.
3. Exclusions: topics set aside by configuration (e.g. DoS), matched on the title in whole words; the
   finding goes to "to confirm", a person decides.
4. Severity: kept within one level of the rule's default (references.py).
"""
from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor

from .. import context, proof, prompts, references
from ..findings import SEV_RANK, SEVERITIES, Finding
from ..inventory import Inventory
from ..util import log, norm_ws, numbered


def anchor(f: Finding, inv: Inventory) -> bool:
    fi = inv.get(f.file)
    if not fi or not fi.is_text:
        f.status, f.reject_reason = "rejected", "file not found"
        return False
    lines = fi.lines()
    target = norm_ws(f.snippet).strip(" .;,")
    if len(target) < 4:
        f.status, f.reject_reason = "rejected", "snippet missing or too short"
        return False

    def match(line: str) -> bool:
        l = norm_ws(line)
        return bool(l) and (target in l or (len(l) >= 12 and l in target))

    n = f.line or 0
    for cand in [n, n - 1, n + 1, n - 2, n + 2, n - 3, n + 3]:
        if 1 <= cand <= len(lines) and match(lines[cand - 1]):
            f.line = cand
            return True
    hits = [i for i, l in enumerate(lines, 1) if match(l)]
    if len(hits) == 1:
        f.detail = (f.detail + f" (line moved: {n} -> {hits[0]})").strip()
        f.line = hits[0]
        return True
    f.status, f.reject_reason = "rejected", "snippet not found in the file (probably made up)"
    return False


def clamp_severity(f: Finding) -> None:
    default = references.get(f.rule)["severity"]
    if f.severity not in SEVERITIES:
        f.severity = default
        return
    d, s = SEV_RANK[default], SEV_RANK[f.severity]
    if abs(d - s) > 1:
        f.severity = SEVERITIES[d + (1 if s > d else -1)]


_NEGATION = r"(?:missing|no|without|lacks?|lacking|lack\s+of|absent|absence\s+of)"


def excluded(f: Finding, exclusions: list[str]) -> str | None:
    """Exclusion matched on the title only, in whole words ("rate limit" no longer matches a detail that
    merely mentions a limit). "missing X" also matches "no X", "without X", "lack of X"."""
    title = norm_ws(f.title).lower()
    for e in exclusions:
        words = norm_ws(e).lower()
        neg = re.match(_NEGATION + r"\s+(.+)", words)
        body = re.escape(neg.group(1) if neg else words).replace("\\ ", r"[\s-]+")
        pat = (_NEGATION + r"\s+(?:\w+\s+){0,2}?" if neg else "") + body + r"(?:s|ing|ed)?\b"
        if re.search(r"\b" + pat, title):
            return e
    return None


def trusted(llm, cfg: dict) -> bool:
    """The model giving the second opinion may reject a serious finding on its own (lot V1). By default
    only the claude backend; [review] trusted_verifiers in config.toml (backend or model names)."""
    names = {str(x).lower() for x in cfg.get("trusted_verifiers", ["claude"])}
    src = llm.source_label() if hasattr(llm, "source_label") else ""
    return str(getattr(llm, "name", "")).lower() in names or str(src).lower() in names


def apply_verdict(f: Finding, d: dict | None, llm, cfg: dict) -> None:
    """Apply a second opinion. A weak model cannot reject a critical or major finding: it goes to
    to_confirm, with the reason, for a person to decide. Minor findings stay rejectable by every model."""
    if not d:
        f.detail = (f.detail + " No second opinion (the model did not answer).").strip()
        return
    reason = str(d.get("reason", ""))
    if d["verdict"] == "invalid":
        if f.severity in ("critical", "major") and not trusted(llm, cfg):
            who = llm.source_label() if hasattr(llm, "source_label") else getattr(llm, "name", "model")
            f.status, f.confidence = "to_confirm", "low"
            f.detail = (f.detail + f" Second opinion ({who}) says invalid, not trusted to reject a "
                        f"{f.severity} finding: {reason[:200]}").strip()
        else:
            f.status, f.reject_reason = "rejected", f"second opinion: {reason[:200]}"
    elif d["verdict"] == "uncertain":
        f.status, f.confidence = "to_confirm", "low"
        f.detail = (f.detail + f" To confirm: {reason[:160]}").strip()
    else:
        f.confidence = "high" if f.confidence != "low" else "medium"


def _workers(llm, cfg: dict) -> int:
    return max(1, int(cfg.get("workers") or getattr(llm, "max_concurrency", 1) or 1))


def _map(fn, items: list, workers: int) -> None:
    """fn over items, in parallel when the backend allows it (several providers, Meta...)."""
    if workers <= 1 or len(items) <= 1:
        for x in items:
            fn(x)
        return
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="auditor") as ex:
        list(ex.map(fn, items))


def _not_reviewed(f: Finding) -> None:
    if f.status == "kept":  # no time left for a second opinion: a person decides
        f.status, f.confidence = "to_confirm", "low"
        f.detail = (f.detail + " Not reviewed: deadline reached.").strip()


def _ask(f: Finding, inv: Inventory, llm, idx, cfg: dict) -> None:
    fi = inv.get(f.file)
    a, b = max(1, (f.line or 1) - 6), (f.line or 1) + 6
    ctx = numbered(fi.lines(), a, b)
    # the reviewer also sees definitions from other files (fewer "uncertain" answers for lack of context)
    other = context.for_chunk(idx, fi, a, min(b, len(fi.lines())), f.axis, budget=1500)[0] if idx else ""
    d = llm.complete_json(prompts.SYSTEM_VERIF, prompts.verif_user(f, ctx, other), prompts.VERIF_SCHEMA,
                          task=f"verifier/{f.file}:{f.line}")
    apply_verdict(f, d, llm, cfg)


DEMO_PATH = re.compile(r"(^|/)(examples?|samples?|demos?|scripts?|seeds?)/|(^|/)(seed|demo|example)[\w.-]*\.\w+$", re.I)


def review_tool_secrets(findings: list[Finding], inv: Inventory, llm, cfg: dict) -> int:
    """Lot V3: secrets found by gitleaks or the rules in an example file, a test or a demo script get a
    second opinion, with the same trust rule as the model findings. A safety net: the deterministic
    filter (rules.security.dummy_secret) removes most of them first."""
    if not (llm.enabled() and cfg.get("verify_with_llm", True)):
        return 0
    from ..rules.security import EXAMPLE_FILE
    from ..zones import is_test
    todo = [f for f in findings if f.rule == "sec.secret" and not f.source.startswith("llm:") and f.line
            and f.status == "kept" and (EXAMPLE_FILE.search(f.file) or is_test(f.file) or DEMO_PATH.search(f.file))
            and inv.get(f.file) and inv.get(f.file).is_text]
    idx = context.Index(inv) if cfg.get("context", True) and todo else None
    _map(lambda f: _ask(f, inv, llm, idx, cfg), todo, _workers(llm, cfg))
    if todo:
        log(f"   tool secrets in example or test files reviewed: {len(todo)}")
    return len(todo)


def verify(findings: list[Finding], inv: Inventory, llm, cfg: dict) -> list[Finding]:
    exclusions = cfg.get("exclusions", [])
    max_llm = int(cfg.get("verify_max", 40))
    idx = context.Index(inv) if cfg.get("context", True) else None
    stop_at = cfg.get("deadline_ts", 0) - 60 if cfg.get("deadline_ts") else None
    to_review: list[Finding] = []
    for f in findings:
        if not f.source.startswith("llm:"):
            continue
        if not anchor(f, inv):
            continue
        ex = excluded(f, exclusions)
        if ex:  # a person decides: an exclusion never rejects on its own (lot V2)
            f.status, f.confidence = "to_confirm", "low"
            f.detail = (f.detail + f" Topic excluded by configuration ({ex}).").strip()
            continue
        clamp_severity(f)
        if llm.enabled() and cfg.get("verify_with_llm", True):
            if len(to_review) < max_llm:
                to_review.append(f)
            else:
                f.detail = (f.detail + f" No second opinion (more than verify_max = {max_llm} findings).").strip()
    done = [0]

    def second_opinion(f: Finding) -> None:
        if stop_at and time.time() > stop_at:
            _not_reviewed(f)
            return
        _ask(f, inv, llm, idx, cfg)
        done[0] += 1

    _map(second_opinion, to_review, _workers(llm, cfg))
    kept = sum(1 for f in findings if f.source.startswith("llm:") and f.status != "rejected")
    rej = sum(1 for f in findings if f.status == "rejected")
    log(f"   model findings kept: {kept}, rejected: {rej}, second opinions: {done[0]}")
    return findings


def add_fixes(findings: list[Finding], inv: Inventory, llm, cfg: dict) -> None:
    """Fixer agent: proposes corrected code for the most serious findings."""
    if not llm.enabled():
        return
    stop_at = cfg.get("deadline_ts", 0) - 30 if cfg.get("deadline_ts") else None
    todo = []
    for f in findings:
        if len(todo) >= int(cfg.get("fix_max", 15)):
            break
        if f.status != "kept" or f.severity == "minor" or not f.line or f.patch or f.rule == "sec.secret":
            continue
        fi = inv.get(f.file)
        if fi and fi.is_text:
            todo.append(f)

    def fix(f: Finding) -> None:
        if stop_at and time.time() > stop_at:
            return
        fi = inv.get(f.file)
        window = (max(1, f.line - 4), min(len(fi.lines()), f.line + 4))
        ctx = numbered(fi.lines(), *window)
        d = llm.complete_json(prompts.SYSTEM_FIX, prompts.fix_user(f, ctx), prompts.FIX_SCHEMA,
                              task=f"fixer/{f.file}:{f.line}")
        if d and d["fixed_code"].strip() and norm_ws(d["fixed_code"]) != norm_ws(f.snippet):
            f.patch = d["fixed_code"].rstrip()[:1500]
            f.patch_explanation = str(d.get("explanation", ""))[:1200]
            if not proof.attach_diff(f, fi, int(d.get("first_line") or 0), int(d.get("last_line") or 0),
                                     d["fixed_code"], window):
                f.patch_status = "proposed: the line range given by the fixer does not fit, no diff"

    _map(fix, todo, _workers(llm, cfg))
    log(f"   patches proposed: {sum(1 for f in findings if f.patch)}")
