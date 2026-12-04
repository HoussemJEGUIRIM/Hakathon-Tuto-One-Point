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

AXIS_NAMES = {"accessibility": "accessibility", "security": "security", "green": "green IT"}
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
        "facts": facts(inv, elems),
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
        if llm.get("questions"):
            asked = sum(v[0] for v in llm["questions"].values())
            possible = sum(v[1] for v in llm["questions"].values())
            out = sum((llm.get("routed_out") or {}).values())
            w(f"  - Router: {asked} of {possible} checklist questions asked (a question is only asked when the "
              "excerpt contains what it is about)"
              + (f"; {out} chunk{'s' if out != 1 else ''} had nothing to ask and cost no call" if out else "") + ".")
        if llm.get("wide_angle"):
            w("  - Whole-repo pass (problems across files): "
              + ", ".join(f"{AXIS_NAMES.get(a, a)} {v}" for a, v in llm["wide_angle"].items()) + ".")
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


# ---------------------------------------------------------------- coverage matrix
# One row per family of checks: done, partial, failed, not applicable (with the reason) or not tested (and why).
# The facts come from the inventory: a check that has nothing to look at is "not applicable", which is
# different from "nothing found".
SERVER_CONF = re.compile(r"(^|/)(nginx[^/]*\.conf|[^/]*\.nginx|apache2?\.conf|httpd\.conf|\.htaccess|"
                         r"sites-(available|enabled)/[^/]+)$", re.I)
WORKFLOW = re.compile(r"(^|/)\.github/workflows/[^/]+\.ya?ml$|(^|/)\.gitlab-ci\.yml$", re.I)
DOCKER = re.compile(r"(^|/)(Dockerfile[^/]*|[^/]*\.dockerfile|docker-compose[^/]*\.ya?ml|compose\.ya?ml)$", re.I)

ROWS = [
    # axis, check, rule prefixes, fact needed (None = always), reason when not applicable, tools, model-only
    ("accessibility", "Text alternatives of images (RGAA 1)", ("a11y.img-alt",), "images",
     "no image in the pages", ("html-validate",), False),
    ("accessibility", "Colours and contrast (RGAA 3)", ("a11y.contrast",), "css", "no stylesheet", (), False),
    ("accessibility", "Tables (RGAA 5)", ("a11y.table-headers",), "tables", "no table in the pages", (), False),
    ("accessibility", "Links, buttons and keyboard (RGAA 6, 7, 12)",
     ("a11y.link", "a11y.button", "a11y.keyboard", "a11y.tabindex", "a11y.focus", "a11y.target"), "pages",
     "no page or component", ("html-validate",), False),
    ("accessibility", "Language, title, headings (RGAA 8, 9)", ("a11y.lang", "a11y.title", "a11y.heading"),
     "pages", "no page or component", ("html-validate",), False),
    ("accessibility", "Frames (RGAA 2)", ("a11y.iframe",), "iframes", "no iframe", (), False),
    ("accessibility", "Forms (RGAA 11)", ("a11y.input-label", "a11y.autocomplete", "a11y.paste"), "fields",
     "no form field", ("html-validate",), False),
    ("accessibility", "Dynamic content, ARIA, status messages (RGAA 7)", ("a11y.llm",), "scripts_or_pages",
     "no page or script", (), True),
    ("security", "Secrets in the code and the git history", ("sec.secret",), None, "", ("gitleaks",), False),
    ("security", "Injection (SQL, NoSQL, command, eval, path, SSRF, XXE)",
     ("sec.sqli", "sec.nosqli", "sec.cmdi", "sec.eval", "sec.path", "sec.ssrf", "sec.xxe", "sec.deserial"),
     "code", "no script or server code", ("semgrep",), False),
    ("security", "Cross-site scripting (XSS)", ("sec.xss",), "scripts_or_pages", "no page or script",
     ("semgrep",), False),
    ("security", "Access control and authentication", ("sec.llm", "sec.permissions"), "server",
     "no server routes in the repo", (), True),
    ("security", "Vulnerable or unpinned dependencies", ("sec.dependency", "sec.no-lockfile"), "deps",
     "no dependency manifest and no library loaded from a CDN", ("osv-scanner",), False),
    ("security", "Third-party scripts without integrity (SRI)", ("sec.sri",), "external_scripts",
     "no script or stylesheet loaded from another domain", (), False),
    ("security", "Server and HTTP settings (TLS, headers, listing, CORS, cookies)",
     ("sec.no-https", "sec.headers", "sec.dir-listing", "sec.server-tokens", "sec.cors", "sec.debug", "sec.tls",
      "sec.cookie", "sec.http", "sec.error-leak"), "server_or_conf",
     "no server code or web server configuration in the repo: to check on the hosting", (), False),
    ("security", "Containers and CI (Dockerfile, GitHub Actions)", ("sec.docker", "sec.ci"), "docker_or_ci",
     "no Dockerfile and no CI workflow", (), False),
    ("security", "Hidden instructions aimed at AI tools", ("sec.prompt-injection",), None, "", (), False),
    ("security", "Express application (static root, CSRF, session, login attempts, random tokens)",
     ("sec.static-root", "sec.secret-fallback", "sec.csrf", "sec.weak-random", "sec.session-fixation",
      "sec.rate-limit"), "server",
     "no server routes in the repo", (), False),
    ("security", ".env excluded from git (.gitignore)", ("sec.env-not-ignored",), None, "", (), False),
    ("security", "Client calls and server routes (missing route or page)", ("sec.missing-endpoint",), "server",
     "no server routes in the repo", (), False),
    ("green", "Images: weight, format, size", ("green.image", "green.gif", "green.media"), "image_files",
     "no image file", (), False),
    ("green", "Lazy loading and autoplay", ("green.lazy", "green.autoplay"), "images", "no image in the pages",
     (), False),
    ("green", "Network: polling, requests in loops, SELECT *",
     ("green.polling", "green.request-loop", "green.sql-loop", "green.select-star"), "code",
     "no script or server code", ("eslint",), False),
    ("green", "Compression and browser caching", ("green.compression", "green.cache"), "server_or_conf",
     "no server code or web server configuration in the repo: to check on the hosting", (), False),
    ("green", "Dependency and font weight", ("green.heavy-dep", "green.import-all", "green.fonts", "green.third-party",
                                              "green.analytics"), "deps_or_pages",
     "no dependency and no page", (), False),
    ("green", "Page weight (EcoIndex)", ("green.ecoindex",), "pages", "no HTML page", (), False),
]
RULES_ONLY_TODO = {"Containers and CI (Dockerfile, GitHub Actions)"}  # no built-in rule yet


def facts(inv: Inventory, elems: dict) -> dict:
    from .rules.markup import scan_tags as _scan
    external = 0
    tables = 0
    for f in inv.by_kind("markup", "jsx"):
        if f.minified or not f.text():
            continue
        for t in _scan(f.text()):
            if t.closing:
                continue
            if t.name == "table":
                tables += 1
            url = t.attrs.get("src", "") if t.name == "script" else (
                t.attrs.get("href", "") if t.name == "link" and "stylesheet" in t.attrs.get("rel", "") else "")
            if re.match(r"^(https?:)?//", url, re.I):
                external += 1
    paths = [f.path for f in inv.files]
    scripts = bool(inv.by_kind("script", "jsx"))
    server = elems.get("server routes", 0) > 0 or bool(inv.by_kind("backend", "python"))
    pages = bool(inv.by_kind("markup", "jsx"))
    conf = any(SERVER_CONF.search(p) for p in paths)
    deps = bool(inv.manifests())
    return {
        "images": elems.get("images", 0) > 0, "css": bool(inv.by_kind("style")) or pages,
        "tables": tables > 0, "pages": pages, "iframes": elems.get("iframes", 0) > 0,
        "fields": elems.get("form fields", 0) > 0, "scripts_or_pages": scripts or pages,
        "code": scripts or server, "server": server, "deps": deps or external > 0,
        "external_scripts": external > 0, "server_or_conf": server or conf,
        "docker_or_ci": any(DOCKER.search(p) or WORKFLOW.search(p) for p in paths),
        "image_files": bool(inv.by_kind("image")), "deps_or_pages": deps or pages,
    }


def matrix(c: dict, kept: list) -> list[dict]:
    """Rows of the coverage matrix, computed when the report is written (findings are known by then)."""
    f = c.get("facts") or {}
    tools = c.get("tools") or {}
    llm = c.get("llm") or {}
    read_axes = set(llm.get("axes_read") or [])
    rows = []
    for axis, name, prefixes, need, why_na, tl, model_only in ROWS:
        if axis not in c.get("axes", []):
            continue
        n = sum(1 for x in kept if x.axis == axis and x.rule.startswith(prefixes))
        if need and not f.get(need, True):
            rows.append({"axis": axis, "check": name, "status": "not applicable", "findings": 0, "note": why_na})
            continue
        if name in RULES_ONLY_TODO and not n:
            rows.append({"axis": axis, "check": name, "status": "not tested", "findings": 0,
                         "note": "no built-in rule for these files yet; read by the model only if it reached them"})
            continue
        by = [] if model_only else ["rules"]
        notes = []
        failed = [t for t in tl if str(tools.get(t, "")).startswith("error")]
        missing = [t for t in tl if str(tools.get(t, "")) in ("not installed", "disabled")]
        by += [t for t in tl if t not in failed and t not in missing and t in tools]
        if axis in read_axes:
            by.append("model")
        if failed:
            notes.append(f"{', '.join(failed)} failed")
        if missing:
            notes.append(f"{', '.join(missing)} not run")
        if model_only and axis not in read_axes:
            status = "not tested"
            notes.append("needs the model, which did not read this axis")
        elif failed:
            status = "partial"
        elif missing:
            status = "partial"
        else:
            status = "done"
        rows.append({"axis": axis, "check": name, "status": status, "findings": n,
                     "note": (", ".join(by) if by else "") + ("; " if by and notes else "") + "; ".join(notes)})
    return rows
