"""Auditor agents: one file chunk x one axis x a short checklist, JSON answer enforced by a schema."""
from __future__ import annotations

import time

from .. import context, prompts, references
from ..findings import AXIS_LABEL, Finding
from ..inventory import FileInfo, Inventory
from ..util import log, numbered, redact_line
from ..zones import is_test

# File kinds each auditor reads
AXIS_KINDS = {
    "accessibility": {"markup", "jsx"},
    "security": {"script", "jsx", "python", "backend", "markup", "config"},
    "green": {"script", "jsx", "python", "backend", "markup"},
}
CONFIG_SKIP = ("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "composer.lock", "Cargo.lock")


def plan_tasks(inv: Inventory, priority: list[str], axes: list[str], chunk: int, max_chunks: int) -> list[tuple[FileInfo, str, int, int]]:
    """Ordered tasks (file, axis, first line, last line)."""
    order = {p: i for i, p in enumerate(priority)}
    files = sorted((f for f in inv.files if f.is_text and not f.minified and f.text()),
                   key=lambda f: (order.get(f.path, 10_000), f.path))
    tasks = []
    for f in files:
        if f.path.endswith(CONFIG_SKIP) or f.kind == "doc" or is_test(f.path):  # tests: rules and tools are enough
            continue
        n = len(f.lines())
        for axis in axes:
            if f.kind not in AXIS_KINDS[axis]:
                continue
            for i, start in enumerate(range(1, n + 1, chunk)):
                if i >= max_chunks:
                    break
                tasks.append((f, axis, start, min(n, start + chunk - 1)))
    return tasks


def _short(text: str, n: int = 90) -> str:
    """Short title from the model's description (first sentence, cut on a word)."""
    t = " ".join(str(text).split())
    first = t.split(". ")[0].rstrip(".")
    if len(first) <= n:
        return first
    cut = first[:n].rsplit(" ", 1)[0]
    return cut + "..."


# Coverage of the last run (used by the report): what the model read, what it did not, and why
COVERAGE: dict = {}


def run(inv: Inventory, llm, priority: list[str], axes: list[str], tool_findings: list[Finding], cfg: dict,
        sink: list | None = None, on_progress=None) -> list[Finding]:
    """Model auditors over the planned chunks. Findings go into sink (if given) as they arrive, so a partial
    report can be written at any time; on_progress is called every report_every_minutes."""
    COVERAGE.clear()
    if not llm.enabled():
        return []
    chunk = int(cfg.get("chunk_lines", 150))
    tasks = plan_tasks(inv, priority, axes, chunk, int(cfg.get("max_chunks_per_file", 3)))
    max_tasks = int(cfg.get("max_tasks", 80))
    budget = float(cfg.get("budget_minutes", 60)) * 60
    t0 = time.time()
    by_file: dict[str, list[Finding]] = {}
    for f in tool_findings:
        by_file.setdefault(f.file, []).append(f)
    # packages already reported by osv-scanner: no need for the model to repeat them in manifests
    osv_pkgs = {f.snippet.split("@")[0].lower() for f in tool_findings if f.source == "osv-scanner" and "@" in f.snippet}
    manifests = {m.path for m in inv.manifests()}
    use_ctx = bool(cfg.get("context", True))
    ask_ctx = use_ctx and bool(cfg.get("context_requests", True))
    idx = context.Index(inv) if use_ctx else None
    n_ctx = n_asked = 0
    out: list[Finding] = sink if sink is not None else []
    deadline = cfg.get("deadline_ts")
    stop_at = deadline - float(cfg.get("deadline_reserve_minutes", 4)) * 60 if deadline else None
    every = float(cfg.get("report_every_minutes", 5)) * 60
    last_report = time.time()
    log(f"   {len(tasks)} possible tasks, cap {max_tasks}, budget {budget / 60:.0f} min"
        + (f", deadline {cfg.get('deadline')}" if deadline else ""))
    done: list[tuple[str, str, int, int]] = []
    stop_reason = "call cap (max_tasks)" if len(tasks) > max_tasks else ""
    for i, (fi, axis, a, b) in enumerate(tasks[:max_tasks], 1):
        if time.time() - t0 > budget:
            log("   ! time budget reached, stopping the auditors (remaining files keep the tool findings)")
            stop_reason = "time budget"
            break
        if stop_at and time.time() > stop_at:
            log(f"   ! deadline {cfg.get('deadline')} close, stopping the auditors (time kept for review and report)")
            stop_reason = f"deadline {cfg.get('deadline')} reached"
            break
        if on_progress and every > 0 and time.time() - last_report > every:
            last_report = time.time()
            _coverage(inv, tasks, done, chunk, cfg, stop_reason or "running", n_ctx, n_asked)
            try:
                on_progress()
            except OSError as e:
                log(f"   ! partial report not written: {e}")
        done.append((fi.path, axis, a, b))
        lines = fi.lines()
        already = [f"line {x.line}: {x.title}" for x in by_file.get(fi.path, []) if x.axis == axis and x.line and a <= x.line <= b]
        ctx, ctx_names = context.for_chunk(idx, fi, a, b, axis) if idx else ("", [])
        n_ctx += bool(ctx)
        user = prompts.audit_user(fi.path, fi.kind, axis, numbered(lines, a, b), a, b, already, ctx, ask_ctx)
        system = prompts.SYSTEM_AUDIT.format(axis_label=AXIS_LABEL[axis].lower())
        log(f"   [{i}/{min(len(tasks), max_tasks)}] {axis:<13} {fi.path}:{a}-{b}"
            + (f"  (+ context: {', '.join(ctx_names[:4])}{'...' if len(ctx_names) > 4 else ''})" if ctx_names else ""))
        d = llm.complete_json(system, user, prompts.audit_schema(axis), task=f"auditor/{axis}/{fi.path}:{a}-{b}")
        if not d:
            continue
        # context on request: the model asked for definitions it could not see, one more call
        asked = [x for x in (d.get("need_context") or []) if isinstance(x, str)] if ask_ctx else []
        extra, extra_names = context.for_request(idx, fi, asked, ctx_names, a, b) if asked else ("", [])
        if extra:
            n_asked += 1
            log(f"      model asked for: {', '.join(extra_names)}, reviewing again with them")
            user2 = prompts.audit_user(fi.path, fi.kind, axis, numbered(lines, a, b), a, b, already,
                                       (ctx + "\n\n" + extra).strip(), False)
            d2 = llm.complete_json(system, user2, prompts.audit_schema(axis), task=f"auditor+context/{axis}/{fi.path}:{a}-{b}")
            if d2:
                d = d2
        for c in d.get("findings", [])[:5]:
            if (fi.path in manifests or fi.path.endswith(("package.json", "requirements.txt", "pyproject.toml"))) and any(
                    p and p in (str(c.get("snippet", "")) + " " + str(c.get("problem", ""))).lower() for p in osv_pkgs):
                continue
            rid = (prompts.CATEGORIES[axis].get(c.get("category"))
                   or {"accessibility": "a11y.llm", "security": "sec.llm", "green": "green.llm"}[axis])
            ref = references.get(rid)
            title = _short(c.get("title") or "", 80) or _short(c.get("problem", "")) or ref["title"]
            out.append(Finding(
                axis=axis, rule=rid, title=title, file=fi.path, line=int(c.get("line") or 0) or None,
                snippet=redact_line(str(c.get("snippet", ""))[:240]), severity=c.get("severity", ref["severity"]),
                fix=c.get("fix") or ref["fix"],
                references=list(ref["refs"]) or list(prompts.CATEGORY_REFS.get(c.get("category"), [])),
                source=f"llm:{llm.model or llm.name}", confidence="medium", detail=c.get("problem", ""),
            ))
    _coverage(inv, tasks, done, chunk, cfg, stop_reason, n_ctx, n_asked)
    return out


def _coverage(inv, tasks, done, chunk, cfg, stop_reason, n_ctx, n_asked) -> None:
    """Coverage: tasks done / possible, files read fully or partly, files not read."""
    eligible = {}
    for f, axis, a, b in tasks:
        eligible.setdefault(f.path, len(f.lines()))
    read_lines: dict[str, set] = {}
    for path, axis, a, b in done:
        read_lines.setdefault(path, set()).update(range(a, b + 1))
    partial = {p: (len(r), eligible[p]) for p, r in read_lines.items() if len(r) < eligible[p]}
    truncated = sorted({f.path for f in inv.files if f.is_text and not f.minified and f.text()
                        and f.path in eligible and len(f.lines()) > chunk * int(cfg.get("max_chunks_per_file", 3))})
    COVERAGE.update({
        "tasks_possible": len(tasks), "tasks_done": len(done),
        "files_eligible": len(eligible), "files_read": len(read_lines),
        "files_partly_read": partial, "truncated_files": truncated,
        "files_unread": [p for p in eligible if p not in read_lines], "stopped": stop_reason,
        "chunk_size": chunk,
        "chunks_with_context": n_ctx, "context_requested": n_asked,
    })

