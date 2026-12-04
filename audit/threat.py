"""Threat model: a few facts about the repo that change how serious a finding is.

The same finding does not weigh the same everywhere. Clear-text HTTP on a site that collects e-mails and
passwords is worse than on a brochure site; a weak setting in a build script is not served to anyone.
We infer the facts from the code (no model call), state them in the report, and move the severity by one
level at most, with the reason written on the finding. Secrets are never adjusted: a committed key is
critical wherever it sits.
"""
from __future__ import annotations

import re

from .coverage import ROUTE
from .findings import SEVERITIES, Finding
from .inventory import Inventory
from .rules.markup import scan_tags

SERVER_DEPS = re.compile(r'"(express|koa|fastify|@hapi/hapi|@nestjs/core|next|nuxt|sails|loopback)"|'
                         r"^(flask|django|fastapi|starlette|tornado|bottle|aiohttp)\b|laravel/framework|rails",
                         re.I | re.M)
AUTH = re.compile(r"passport|jsonwebtoken|jwt|bcrypt|argon2|express-session|flask_login|login_required|"
                  r"session\[|req\.session|authenticate|isAuthenticated|@login", re.I)
PERSONAL_FIELDS = re.compile(r"e-?mail|mail|phone|tel|password|passwd|pwd|address|adresse|birth|naissance|iban|"
                             r"card|ssn|nom|name|surname|prenom|first.?name|last.?name", re.I)
PERSONAL_TYPES = {"email", "tel", "password"}
DEV_PATH = re.compile(r"(^|/)(scripts?|tools?|\.github|\.circleci|\.gitlab|ci)/|(^|/)(webpack|vite|rollup|babel|"
                      r"jest|karma|gulpfile|gruntfile|eslint|prettier)[^/]*$|\.dev\.|(^|/)docker-compose\.(dev|"
                      r"override)|(^|/)config/(dev|development|test)\b", re.I)
NEVER = {"sec.secret", "sec.secret-file"}
# rules whose impact grows when personal data goes through the app
PERSONAL_RULES = {"sec.no-https", "sec.cookie", "sec.weak-hash", "sec.tls"}


def model(inv: Inventory) -> dict:
    routes = 0
    auth = False
    for f in inv.files:
        if f.kind in ("script", "python", "backend", "jsx") and not f.minified and f.text():
            routes += len(ROUTE.findall(f.text()))
            auth = auth or bool(AUTH.search(f.text()))
    server_dep = any(SERVER_DEPS.search(m.text() or "") for m in inv.manifests())
    fields = set()
    for f in inv.by_kind("markup", "jsx"):
        if f.minified or not f.text():
            continue
        for t in scan_tags(f.text()):
            if t.closing or t.name not in ("input", "select", "textarea"):
                continue
            typ = t.attrs.get("type", "").lower()
            name = t.attrs.get("name") or t.attrs.get("id") or ""
            if typ in PERSONAL_TYPES:
                fields.add(typ)
            elif typ not in ("hidden", "submit", "button", "checkbox", "radio") and PERSONAL_FIELDS.search(name):
                fields.add(name.lower()[:20])
    has_pages = bool(inv.by_kind("markup", "jsx"))
    if routes or server_dep or inv.by_kind("backend"):
        kind = "web application with server code"
    elif has_pages:
        kind = "static site (no server code in the repo)"
    else:
        kind = "library or tool (no page, no server)"
    return {"kind": kind, "routes": routes, "authentication": auth, "personal_fields": sorted(fields)[:8],
            "personal_data": bool(fields) or auth}


def _move(f: Finding, step: int, why: str) -> bool:
    i = SEVERITIES.index(f.severity) - step  # SEVERITIES goes from critical to minor
    i = max(0, min(len(SEVERITIES) - 1, i))
    if SEVERITIES[i] == f.severity:
        return False
    f.severity_note = f"{'Raised' if step > 0 else 'Lowered'} from {f.severity} by the threat model: {why}"
    f.severity = SEVERITIES[i]
    return True


def adjust(findings: list[Finding], tm: dict) -> dict:
    """Move severities by one level where the facts call for it. Each finding is adjusted once."""
    raised = lowered = 0
    personal = ", ".join(tm.get("personal_fields") or []) or "authentication"
    for f in findings:
        if f.severity_note or f.rule in NEVER or f.source.startswith("gitleaks"):
            continue
        if f.axis in ("security", "green") and DEV_PATH.search(f.file):
            lowered += _move(f, -1, "development or build tooling, not served to users.")
        elif tm.get("personal_data") and (f.rule in PERSONAL_RULES or "CWE-532" in f.references):
            raised += _move(f, +1, f"the app handles personal data ({personal}).")
    return {"raised": raised, "lowered": lowered}


def summary(tm: dict, adj: dict) -> str:
    facts = [tm["kind"]]
    if tm.get("routes"):
        facts.append(f"{tm['routes']} server routes")
    if tm.get("authentication"):
        facts.append("authentication in the code")
    if tm.get("personal_fields"):
        facts.append("personal data collected (" + ", ".join(tm["personal_fields"]) + ")")
    moved = []
    if adj.get("raised"):
        moved.append(f"{adj['raised']} raised")
    if adj.get("lowered"):
        moved.append(f"{adj['lowered']} lowered")
    return ("; ".join(facts) + ". "
            + (f"Severity adjusted for {' and '.join(moved)} finding(s), one level at most, reason on each finding"
               if moved else "No severity adjusted") + "; secrets are never adjusted.")
