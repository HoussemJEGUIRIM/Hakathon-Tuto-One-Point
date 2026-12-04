"""Reporter: REPORT.md (readable on GitHub), findings.json, findings.sarif."""
from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

from . import coverage, footprint, good_practices, html_report, priorities, references, statements
from .findings import AXIS_LABEL, AXES, Finding, sort_key

GRADE_TXT = {"A": "very good", "B": "good", "C": "needs work", "D": "poor", "E": "critical"}
QUICK_WIN_RULES = {"a11y.lang", "a11y.title", "a11y.img-alt", "a11y.img-alt-meaningless", "a11y.iframe-title", "a11y.zoom", "a11y.tabindex",
                   "green.lazy", "green.autoplay", "sec.debug", "sec.cors", "sec.cookie", "sec.tls",
                   "green.cache", "green.import-all", "a11y.focus-visible", "sec.dependency",
                   "sec.dir-listing", "sec.server-tokens", "green.compression", "a11y.autocomplete"}


def grade(counts: Counter) -> str:
    """Grade per axis (the scale is written in the report)."""
    c, m = counts.get("critical", 0), counts.get("major", 0)
    if c == 0 and m <= 2:
        return "A"
    if c == 0 and m <= 5:
        return "B"
    if c <= 1 and m <= 10:
        return "C"
    if c <= 3:
        return "D"
    return "E"


_TAG = re.compile(r"</?[A-Za-z][^<>`\n]{0,100}>")


def _md(s: str) -> str:
    """One-line Markdown cell. Tags outside code spans get backticks, or GitHub would render or drop them."""
    parts = (s or "").replace("\n", " ").split("`")
    parts = [_TAG.sub(lambda m: f"`{m.group(0)}`", p) if i % 2 == 0 else p for i, p in enumerate(parts)]
    return "`".join(parts).replace("|", "\\|").strip()


def _code(s: str) -> str:
    s = (s or "").replace("`", "'").strip()
    return f"`{s[:160]}`" if s else ""


def link(f: Finding, meta: dict) -> str:
    loc = f"{f.file}:{f.line}" if f.line else f.file
    base = meta.get("base_link")
    if base:
        return f"[`{loc}`]({base}/{f.file}{'#L' + str(f.line) if f.line else ''})"
    return f"`{loc}`"


def _occurrences(items: list[Finding], limit: int = 3):
    """(finding, others): more than `limit` findings of the same rule in the same file are shown once, with the
    other line numbers. Model findings and findings with a patch stay separate. findings.json keeps them all."""
    groups: dict[tuple, list[Finding]] = {}
    for f in items:
        if not f.source.startswith("llm") and not f.patch:
            groups.setdefault((f.rule, f.file, f.severity), []).append(f)
    shown: set[str] = set()
    for f in items:
        g = groups.get((f.rule, f.file, f.severity))
        if not g or len(g) <= limit:
            yield f, []
        elif f.id not in shown:
            shown.update(x.id for x in g)
            yield f, sorted(g[1:], key=lambda x: x.line or 0)


def _first_sentences(text: str, n: int = 220) -> str:
    """Cut at the end of a sentence (or a word) for the priority list."""
    t = " ".join(str(text).split())
    if len(t) <= n:
        return t
    cut = t[:n]
    dot = cut.rfind(". ")
    return cut[:dot + 1] if dot > 60 else cut.rsplit(" ", 1)[0] + "..."


def write_all(findings: list[Finding], meta: dict, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    kept = sorted([f for f in findings if f.status == "kept"], key=sort_key)
    tbc = sorted([f for f in findings if f.status == "to_confirm"], key=sort_key)
    rejected = [f for f in findings if f.status == "rejected"]
    for f in kept + tbc:  # each patch as a diff that applies with git apply
        if f.patch_diff:
            (out_dir / "patches").mkdir(exist_ok=True)
            f.patch_file = f"patches/{f.id}.diff"
            (out_dir / f.patch_file).write_text(f.patch_diff, encoding="utf-8")
    (out_dir / "findings.json").write_text(json.dumps({
        "meta": meta,
        "findings": [f.to_dict() for f in kept],
        "to_confirm": [f.to_dict() for f in tbc],
        "rejected": [f.to_dict() for f in rejected],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "findings.sarif").write_text(json.dumps(sarif(kept, meta), ensure_ascii=False, indent=2), encoding="utf-8")
    meta = dict(meta, statements=statements.write(kept, meta, out_dir))
    (out_dir / "REPORT.md").write_text(markdown(kept, tbc, rejected, meta), encoding="utf-8")
    rows = coverage.matrix(meta["coverage"], kept) if meta.get("coverage") else []
    (out_dir / "AUDIT.html").write_text(html_report.render(kept, tbc, meta, grade, GRADE_TXT, rows), encoding="utf-8")
    return {"kept": len(kept), "to_confirm": len(tbc), "rejected": len(rejected)}


def markdown(kept: list[Finding], tbc: list[Finding], rejected: list[Finding], meta: dict) -> str:
    L: list[str] = []
    w = L.append
    by_axis = {a: [f for f in kept if f.axis == a] for a in AXES}
    w(f"# Audit report: {meta.get('repo', '?')}")
    w("")
    w(f"Generated on {meta.get('date', '')} by Prisme (backend: **{meta.get('engine', 'tools only')}**), "
      f"commit `{meta.get('commit', 'unknown')}`.")
    if meta.get("switch"):
        b = meta["switch"]
        w("")
        w(f"Note: at {b['time']}, `{b['from']}` stopped answering ({_md(b['reason'])[:100]}). "
          f"The rest of the audit ran on `{b['to']}`; each finding names the backend that produced it.")
    step = meta.get("step")
    if meta.get("partial") or step in ("tools", "partial"):
        why = meta.get("partial") or "tool findings only, the model agents are still running"
        w("")
        w(f"> **Partial report** ({_md(why)}). Model findings that were not reviewed yet are listed under "
          "\"To be confirmed\". Files the model did not read are listed under Coverage.")
    w("")
    w("Each finding gives its source (rule, external tool, or model finding that passed verification) and its "
      "references (RGAA/WCAG, OWASP/CWE, RWEB/RGESN).")
    w("")
    w("## 1. Summary")
    w("")
    w("| Axis | Critical | Major | Minor | Total | Grade |")
    w("|---|---:|---:|---:|---:|:---:|")
    for a in AXES:
        c = Counter(f.severity for f in by_axis[a])
        g = grade(c)
        w(f"| {AXIS_LABEL[a]} | {c.get('critical', 0)} | {c.get('major', 0)} | {c.get('minor', 0)} | "
          f"{len(by_axis[a])} | **{g}** ({GRADE_TXT[g]}) |")
    tot = Counter(f.severity for f in kept)
    w(f"| **Total** | **{tot.get('critical', 0)}** | **{tot.get('major', 0)}** | **{tot.get('minor', 0)}** | "
      f"**{len(kept)}** | |")
    w("")
    if meta.get("summary"):
        w(f"**Project overview** (explorer agent): {_md(meta['summary'])}")
        w("")
    pt = meta.get("patches") or {}
    if pt.get("proven") or pt.get("proposed"):
        w(f"**Patches**: {pt.get('proven', 0) + pt.get('proposed', 0)} written as diffs in `patches/`; "
          f"{pt.get('proven', 0)} proven (the rule ran again on a patched copy and no longer fires), "
          f"{pt.get('proposed', 0)} to review.")
        w("")
    if meta.get("variants"):
        v = meta["variants"]
        w(f"**Variant hunt**: {v.get('candidates', 0)} places in other files repeat the code of a confirmed model "
          f"finding; {v.get('kept', 0)} confirmed by a second opinion.")
        w("")
    if meta.get("statements"):
        w("**Drafts to publish**: " + ", ".join(f"[{x.split('/')[-1]}]({x})" for x in meta["statements"])
          + " (filled from the findings; the fields in brackets are for the site owner). "
          "A light, accessible version of this report with no script: [AUDIT.html](AUDIT.html).")
        w("")
    if (meta.get("threat_model") or {}).get("text"):
        w(f"**Threat model** (inferred from the code): {_md(meta['threat_model']['text'])}")
        w("")
    w("### Top 10")
    w("")
    # at least 2 places per axis that has serious findings, at most 2 per rule, one line for all dependencies
    for i, it in enumerate(priorities.top(kept), 1):
        f = it.finding
        more = f" (+{it.more} more like this)" if it.more > 0 else ""
        w(f"{i}. **[{f.severity}] {_md(it.title)}** ({AXIS_LABEL[f.axis]}): {link(f, meta)}{more}. "
          f"{_md(_first_sentences(f.fix))}")
    w("")
    per_axis = priorities.top_per_axis(kept)
    if len(per_axis) > 1:
        w("### Top 3 per axis")
        w("")
        for a, items in per_axis.items():
            w(f"- **{AXIS_LABEL[a]}**: " + "; ".join(
                f"[{it.finding.severity}] {_md(it.title)} ({link(it.finding, meta)})" for it in items))
        w("")
    good = good_practices.shown(meta.get("good_practices") or [], kept)
    if good:
        w("### What is done well")
        w("")
        w("Good practices found in the code (none of them is contradicted by a finding of this report):")
        w("")
        for a in AXES:
            for p in (x for x in good if x["axis"] == a):
                w(f"- {AXIS_LABEL[a]}: {_md(p['practice'])} (`{p['where']}`)")
        w("")
    quick = [f for f in kept if f.rule in QUICK_WIN_RULES and f.severity != "minor"][:8]
    if quick:
        w("### Quick wins (a few minutes each)")
        w("")
        for f in quick:
            w(f"- {link(f, meta)}: {_md(f.title)}. {_md(f.fix)}")
        w("")
    green_gain = sum(int(f.detail.split("~")[1].split(" KB")[0]) for f in kept
                     if f.rule == "green.image-heavy" and "~" in f.detail and " KB" in f.detail.split("~")[1])
    if green_gain:
        w(f"**Green IT**: about **{green_gain / 1024:.1f} MB** could be saved by optimising images alone (rough estimate).")
        w("")
    pages = meta.get("ecoindex") or []
    if pages:
        w("**Estimated EcoIndex per page** (GreenIT.fr / CNUMR method applied to the source code, no browser; "
          "a lower bound, since JavaScript and external resources are not weighed):")
        w("")
        w("| Page | EcoIndex | Grade | DOM elements | Requests | Size | g CO2e / visit | cl water / visit |")
        w("|---|---:|:---:|---:|---:|---:|---:|---:|")
        for p in pages[:15]:
            ext = f" + {p['external']} ext." if p["external"] else ""
            w(f"| `{p['page']}` | {p['score']} | **{p['grade']}** | {p['dom']} | {p['requests']} | "
              f"{p['size_kb']:.0f} KB{ext} | {p['ghg_g']} | {p['water_cl']} |")
        w("")
    c = meta.get("coverage")
    if c:
        llm = c.get("llm") or {}
        llm_txt = (f", {llm.get('files_read', 0)} of {llm.get('files_eligible', 0)} eligible files also read by the model"
                   if llm else ", no model")
        w(f"**Coverage**: {c['read_by_rules']} code files read by the rules{llm_txt}"
          + ("; checked one by one: " + coverage.elements_txt(c["elements"], 6) if c["elements"] else "")
          + ". Details and skipped files at the end of the report.")
        w("")
    e = meta.get("footprint")
    if e:
        w(f"**Footprint of this audit**: {footprint.fmt_wh(e['total_wh'])}, {e['gco2e']:.2f} g CO2e, "
          f"{e['llm_calls']} model call(s); {e['findings_without_llm']} of {e['findings_total']} findings "
          "found without the model. Details at the end of the report.")
        w("")

    for n, a in enumerate(AXES, 2):
        items = by_axis[a]
        w(f"## {n}. {AXIS_LABEL[a]} ({len(items)} findings)")
        w("")
        if not items:
            w("No problem found on this axis.")
            w("")
            continue
        # one row per rule; model findings in a generic category get a row each, with their own title
        group = lambda f: f.id if f.source.startswith("llm") else f.rule  # noqa: E731
        rows = Counter(group(f) for f in items)
        w("| Problem | Count | Worst severity | References |")
        w("|---|---:|---|---|")
        for key, cnt in rows.most_common():
            fs = [f for f in items if group(f) == key]
            worst = min(fs, key=sort_key).severity
            refs = ", ".join(dict.fromkeys(r for f in fs for r in f.references))[:160]
            w(f"| {_md(fs[0].title)} | {cnt} | {worst} | {_md(refs)} |")
        w("")
        w("<details open><summary><b>Findings</b></summary>")
        w("")
        for f, more in _occurrences(items):
            if more:
                group = [f] + more
                same = len({x.title for x in group}) == 1
                title = f.title if same else references.get(f.rule)["title"]
                w(f"#### [{f.severity}] {_md(title)}: `{f.file}` ({len(group)} occurrences)")
                w("")
                same_detail = len({x.detail for x in group}) == 1
                if same_detail and f.detail:
                    w(f"{_md(f.detail)}")
                    w("")
                for x in group:
                    if same_detail:  # the detail says nothing per line: show the code instead
                        w(f"- {link(x, meta)}: {_code(x.snippet[:160]) if x.snippet else ''}")
                        continue
                    w(f"- {link(x, meta)}: {_md(_first_sentences(x.detail or x.title or x.snippet, 200))}")
                w("")
                fixes = list(dict.fromkeys(x.fix for x in group if x.fix))
                w(f"- **Fix**: {_md(fixes[0] if len(fixes) == 1 else references.get(f.rule)['fix'] or fixes[0])}")
                refs = list(dict.fromkeys(r for x in group for r in x.references))
                if refs:
                    w(f"- **References**: {_md(', '.join(refs))}")
                cs = references.cheat_sheet(f.rule, refs, f.detail)
                if cs:
                    w(f"- **OWASP cheat sheet**: [{cs[0]}]({cs[1]})")
                w(f"- **Severity**: {f.severity} | **Source**: {f.source} | **Confidence**: {f.confidence} "
                  f"| ids {', '.join(f'`{x.id}`' for x in group)}")
                if f.severity_note:
                    w(f"- **Severity note**: {_md(f.severity_note)}")
                w("")
                continue
            w(f"#### [{f.severity}] {_md(f.title)}: {link(f, meta)}")
            w("")
            if f.snippet:
                w(f"- **Code**: {_code(f.snippet)}")
            if f.detail:
                w(f"- **Finding**: {_md(f.detail)}")
            w(f"- **Fix**: {_md(f.fix)}")
            if f.references:
                w(f"- **References**: {_md(', '.join(f.references))}")
            cs = references.cheat_sheet(f.rule, f.references, f.detail)
            if cs:
                w(f"- **OWASP cheat sheet**: [{cs[0]}]({cs[1]})")
            w(f"- **Severity**: {f.severity} | **Source**: {f.source} | **Confidence**: {f.confidence} | `id {f.id}`")
            if f.severity_note:
                w(f"- **Severity note**: {_md(f.severity_note)}")
            if f.patch:
                w("")
                status = f.patch_status or "proposed"
                label = "Proven patch" if status.startswith("proven") else "Suggested patch"
                why = status.split(": ", 1)[1] if ": " in status else ""
                w(f"  {label}" + (f" ({why})" if why else "")
                  + (f", [{f.patch_file}]({f.patch_file})" if f.patch_file else "") + ":")
                w("")
                w("  ```diff" if f.patch_diff else "  ```")
                body = [x for x in f.patch_diff.splitlines()[2:]] if f.patch_diff else f.patch.splitlines()
                for line in body[:30]:
                    w(f"  {line}")
                w("  ```")
                if f.patch_explanation:
                    w("")
                    w(f"  {_md(_first_sentences(f.patch_explanation, 600))}")
            w("")
        w("</details>")
        w("")

    k = len(AXES) + 2
    if tbc:
        w(f"## {k}. To be confirmed by a person ({len(tbc)})")
        w("")
        w("Findings a person should check: model findings the second opinion could not settle, topics set aside by "
          "configuration, and rule findings that the code alone cannot decide (for example a call to a route the "
          "server does not seem to declare).")
        w("")
        for f in tbc:
            w(f"- [{f.severity}] {AXIS_LABEL[f.axis]}, {link(f, meta)}: {_md(f.title)}. {_md(f.detail)[:250]}")
        w("")
        k += 1
    if meta.get("coverage"):
        w(f"## {k}. Coverage: what was read and what was not")
        w("")
        rows = coverage.matrix(meta["coverage"], kept)
        if rows:
            w("What each family of checks covered. \"Not applicable\" means there was nothing to check, which is "
              "not the same as \"nothing found\".")
            w("")
            w("| Axis | Check | Status | Findings | How / why |")
            w("|---|---|---|---:|---|")
            for r in rows:
                w(f"| {AXIS_LABEL[r['axis']]} | {r['check']} | {r['status']} | {r['findings'] or ''} | {_md(r['note'])} |")
            w("")
        for line in coverage.markdown(meta["coverage"]):
            w(line)
        w("")
        k += 1
    if meta.get("footprint"):
        w(f"## {k}. Footprint of this audit")
        w("")
        for line in footprint.markdown(meta["footprint"]):
            w(line)
        w("")
        k += 1
    w(f"## {k}. Method, traceability and limits")
    w("")
    w("**Pipeline**: explorer (tool-assisted walk through the repo), deterministic tools "
      "(built-in rules plus gitleaks, osv-scanner, semgrep, html-validate and creedengo when installed), "
      "model auditors (one chunk x one axis x a short checklist, JSON enforced), verifier (the quoted snippet must "
      "exist, second opinion from the model, exclusions), fixer (patches for serious findings), reporter.")
    w("")
    st = meta.get("tools", {})
    if st:
        w("**Tools**: " + "; ".join(f"{k}: {v}" for k, v in st.items()))
        w("")
    if meta.get("llm"):
        s = meta["llm"]
        w(f"**Model agents**: backend `{s.get('engine')}`, {s.get('calls')} calls, {s.get('cache')} cached answers, "
          f"{s.get('failures')} failures, {s.get('seconds')} s of compute. Every prompt and answer is logged "
          f"in `{meta.get('log', 'runs/')}`.")
        w("")
    if rejected:
        reasons = Counter(f.reject_reason.split(":")[0].split(" (")[0] for f in rejected)
        w(f"**Findings rejected by the verifier**: {len(rejected)} ("
          + ", ".join(f"{v} x {k}" for k, v in reasons.most_common()) + "). Details in `findings.json`.")
        w("")
    w("**Grade scale per axis**: A = no critical and at most 2 major; B = no critical and at most 5 major; "
      "C = at most 1 critical and 10 major; D = at most 3 critical; E = more.")
    w("")
    w("**Severities**: critical = exploitable, or blocks a user; major = real risk or barrier; "
      "minor = good practice not followed. A severity proposed by the model can differ from the rule's default "
      "by one level at most.")
    w("")
    w("**Limits**: static analysis of the code. Some criteria need a browser test (contrast computed at runtime, "
      "actual tab order, screen readers), and a large share of WCAG criteria cannot be automated. Size savings "
      "are rough estimates.")
    w("")
    w("**Standards**: RGAA 4.1.2 (DINUM); WCAG 2.2 (W3C); OWASP Top 10:2025 and OWASP Cheat Sheet Series; "
      "CWE (MITRE); EcoIndex (GreenIT.fr / CNUMR); RWEB, 115 web eco-design best practices (CNUMR / GreenIT.fr, "
      "CC BY-NC-ND, https://collectif.greenit.fr); RGESN 2024 (Arcep / ARCOM / DINUM); creedengo rules "
      "(green-code-initiative).")
    w("")
    return "\n".join(L)


def sarif(kept: list[Finding], meta: dict) -> dict:
    level = {"critical": "error", "major": "warning", "minor": "note"}
    rules = {}
    results = []
    for f in kept:
        rules.setdefault(f.rule, {"id": f.rule, "name": f.rule,
                                   "shortDescription": {"text": references.get(f.rule)["title"]},
                                   "properties": {"axis": f.axis, "references": f.references}})
        cs = references.cheat_sheet(f.rule, f.references, f.detail)
        if cs and "helpUri" not in rules[f.rule]:
            rules[f.rule]["helpUri"] = cs[1]
        loc = {"physicalLocation": {"artifactLocation": {"uri": f.file}}}
        if f.line:
            loc["physicalLocation"]["region"] = {"startLine": f.line}
        results.append({"ruleId": f.rule, "level": level[f.severity],
                        "message": {"text": f"{f.title}. {f.detail} Fix: {f.fix}".strip()},
                        "locations": [loc], "properties": {"severity": f.severity, "source": f.source, "confidence": f.confidence}})
    return {"$schema": "https://json.schemastore.org/sarif-2.1.0.json", "version": "2.1.0",
            "runs": [{"tool": {"driver": {"name": "prisme", "informationUri": meta.get("project_link", ""),
                                          "rules": list(rules.values())}}, "results": results}]}


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def write_index(reports_dir: Path) -> Path:
    """reports/README.md: one table with every audited repo."""
    rows = []
    for d in sorted(p for p in reports_dir.iterdir() if (p / "findings.json").exists()):
        try:
            data = json.loads((d / "findings.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        meta = data.get("meta", {})
        kept = data.get("findings", [])
        cells = []
        for a in AXES:
            c = Counter(f["severity"] for f in kept if f["axis"] == a)
            cells.append(f"{grade(c)} ({sum(c.values())})")
        crit = sum(1 for f in kept if f["severity"] == "critical")
        e = meta.get("footprint") or {}
        energy = f"{footprint.fmt_wh(e['total_wh'])}, {e['gco2e']:.2f} g" if e else ""
        rows.append(f"| [{d.name}]({d.name}/REPORT.md) | {meta.get('commit', '')} | {meta.get('engine', '')} | "
                    f"{' | '.join(cells)} | {crit} | {len(data.get('to_confirm', []))} | {energy} | {meta.get('date', '')} |")
    head = ["# Audit reports", "",
            "Grade per axis (A = very good to E = critical) and number of findings kept. Full report in each "
            "REPORT.md; machine-readable output in findings.json and findings.sarif; agent prompts and answers in runs/.", "",
            "| Repo | Commit | Backend | Accessibility | Security | Green IT | Critical | To confirm | Audit footprint | Date |",
            "|---|---|---|:---:|:---:|:---:|---:|---:|---|---|"]
    out = reports_dir / "README.md"
    out.write_text("\n".join(head + rows) + "\n", encoding="utf-8")
    return out
