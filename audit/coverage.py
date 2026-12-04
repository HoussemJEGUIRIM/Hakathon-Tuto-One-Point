"""Audit coverage (idea taken from ax-review): show what was read and say what was not.

An audit report that does not say what it skipped gives a false sense of safety. So we count the files
read by the rules, the tools and the model, the files skipped and why, and the elements checked one by one
(images, fields, links, buttons, routes, dependencies).
"""
from __future__ import annotations

import re

from .inventory import Inventory
from .rules.markup import scan_tags
from .zones import is_test

RULE_KINDS = {"markup", "jsx", "script", "style", "python", "config"}
ROUTE = re.compile(r"\b(app|router|server)\.(get|post|put|patch|delete|all)\s*\(\s*['\"`]|@(app|bp|router|blueprint)\."
                   r"(route|get|post|put|patch|delete)\s*\(|@(Get|Post|Put|Delete|Patch|RequestMapping)\w*\s*\(")


def compute(inv: Inventory, ai: dict, tools: dict, axes: list[str], tests: dict | None = None) -> dict:
    code = [f for f in inv.files if f.kind in RULE_KINDS | {"backend"}]
    rules_read = [f for f in code if f.kind in RULE_KINDS and not f.minified and f.text()]
    minified = [f.path for f in code if f.minified]
    too_big = [f.path for f in code if f.is_text and not f.minified and not f.text() and f.size > 0]
    backend_only = [f.path for f in code if f.kind == "backend"]

    elems = {"HTML pages": 0, "images": 0, "form fields": 0, "links": 0, "buttons": 0, "iframes": 0,
             "server routes": 0, "CSS files": 0, "image files": 0, "dependency manifests": 0}
    for f in inv.by_kind("markup", "jsx"):
        if f.minified or not f.text():
            continue
        for t in scan_tags(f.text()):
            if t.closing:
                continue
            if t.name == "html":
                elems["HTML pages"] += 1
            elif t.name == "img":
                elems["images"] += 1
            elif t.name in ("input", "select", "textarea") and t.attrs.get("type", "").lower() not in ("hidden", "submit", "button"):
                elems["form fields"] += 1
            elif t.name == "a":
                elems["links"] += 1
            elif t.name == "button" or t.attrs.get("role") == "button":
                elems["buttons"] += 1
            elif t.name == "iframe":
                elems["iframes"] += 1
    for f in inv.files:
        if f.kind in ("script", "python", "backend", "jsx") and not f.minified and f.text():
            elems["server routes"] += len(ROUTE.findall(f.text()))
    elems["CSS files"] = len([f for f in inv.by_kind("style") if not f.minified])
    elems["image files"] = len(inv.by_kind("image"))
    elems["dependency manifests"] = len(inv.manifests())

    return {
        "files_total": len(inv.files),
        "code_files": len(code),
        "read_by_rules": len(rules_read),
        "skipped_minified": minified,
        "skipped_too_big": too_big,
        "languages_without_rules": backend_only,
        "skipped_dirs": inv.ignored[:30],
        "tools": tools,
        "llm": dict(ai),
        "elements": {k: v for k, v in elems.items() if v},
        "axes": axes,
        "test_files": sum(1 for f in code if is_test(f.path)),
        "tests": tests or {},
    }


def elements_txt(elems: dict, limit: int = 99) -> str:
    return ", ".join(f"{v} {k[:-1] if v == 1 and k.endswith('s') else k}" for k, v in list(elems.items())[:limit])


def _more(items: list, n: int) -> str:
    return ", ".join(f"`{p}`" for p in items[:n]) + (f" and {len(items) - n} more" if len(items) > n else "")


def markdown(c: dict) -> list[str]:
    L: list[str] = []
    w = L.append
    llm = c.get("llm") or {}
    w(f"- **Files in the repo**: {c['files_total']}, of which {c['code_files']} are code or configuration.")
    w(f"- **Read by the deterministic rules**: {c['read_by_rules']} files (HTML, CSS, JS/TS, Python, configuration).")
    ran = [k for k, v in c["tools"].items() if k != "built-in rules" and str(v) not in ("not installed", "disabled")]
    missing = [k for k, v in c["tools"].items() if str(v) in ("not installed", "disabled")]
    w(f"- **External tools run**: {', '.join(ran) or 'none'}"
      + (f"; **not run**: {', '.join(missing)} (the report is less complete in their area)" if missing else "") + ".")
    if llm:
        w(f"- **Read by the model**: {llm.get('files_read', 0)} of {llm.get('files_eligible', 0)} eligible files "
          f"({llm.get('tasks_done', 0)} chunks of {llm.get('chunk_size', 150)} lines out of {llm.get('tasks_possible', 0)})"
          + (f", stopped by {llm['stopped']}" if llm.get("stopped") else "") + ".")
        if llm.get("chunks_with_context") or llm.get("context_requested"):
            n_ctx = llm.get("chunks_with_context", 0)
            w(f"  - Multi-file context: {n_ctx} chunk{'s' if n_ctx != 1 else ''} sent with the definitions they call "
              "elsewhere (imports, middlewares)"
              + (f"; {llm['context_requested']} times the model asked for a definition and reviewed the chunk again"
                 if llm.get("context_requested") else "") + ".")
        if llm.get("files_unread"):
            nl = llm["files_unread"]
            w(f"  - Not read by the model ({len(nl)}): {_more(nl, 12)}. The rules and tools still cover them.")
        if llm.get("files_partly_read"):
            part = list(llm["files_partly_read"].items())
            w(f"  - Partly read by the model ({len(part)}): "
              + ", ".join(f"`{p}` ({a}/{b} lines)" for p, (a, b) in part[:8])
              + (f" and {len(part) - 8} more" if len(part) > 8 else "") + ".")
    else:
        w("- **Model**: not used for this audit (backend \"none\" or unavailable).")
    if c["skipped_minified"]:
        w(f"- **Minified files skipped** ({len(c['skipped_minified'])}): generated code, to be audited in its sources.")
    if c["skipped_too_big"]:
        w(f"- **Files too large, skipped** ({len(c['skipped_too_big'])}): {_more(c['skipped_too_big'], 8)}.")
    if c.get("test_files"):
        t = c.get("tests") or {}
        w(f"- **Test code** ({c['test_files']} files): read by the rules and tools, not by the model. "
          "Accessibility, green IT and http:// link findings are dropped there (nothing is served to users)"
          + (f" ({t['test_findings_dropped']} here)" if t.get("test_findings_dropped") else "")
          + "; security findings are lowered one level and grouped per file"
          + (f" ({t['test_findings_grouped']} duplicates grouped)" if t.get("test_findings_grouped") else "") + ".")
    if c["languages_without_rules"]:
        n = len(c["languages_without_rules"])
        w(f"- **Languages without built-in rules** ({n} files: Java, Go, Ruby...): covered by semgrep, gitleaks "
          "and the model only.")
    if c["skipped_dirs"]:
        w(f"- **Directories skipped** (installed dependencies, generated files): {_more(c['skipped_dirs'], 10)}. "
          "Dependencies are checked through manifests and lockfiles (osv-scanner).")
    if c["elements"]:
        w("- **Elements checked one by one**: " + elements_txt(c["elements"]) + ".")
    return L
