"""Estimated EcoIndex per page, computed from the source code (no browser).

EcoIndex method and quantiles published by GreenIT.fr / CNUMR (https://www.ecoindex.fr,
repository cnumr/ecoindex_python, CC BY-NC-ND licence), used unchanged.

The real EcoIndex is measured in a browser on the rendered page. Here it is estimated from the HTML:
- DOM: number of elements written in the file (svg content excluded), without what JavaScript adds;
- requests: the page plus each referenced resource (scripts, CSS, images, iframes, media, fonts in local CSS);
- size: the page plus the resources found in the repo; external resources are counted but not weighed.
So it is a lower bound: a real page usually makes more requests and weighs more.
"""
from __future__ import annotations

import re

from ..findings import Finding
from ..inventory import FileInfo, Inventory
from . import mk
from .markup import scan_tags

QUANTILES_DOM = [0, 47, 75, 159, 233, 298, 358, 417, 476, 537, 603, 674, 753, 843, 949, 1076, 1237, 1459, 1801,
                 2479, 594601]
QUANTILES_REQ = [0, 2, 15, 25, 34, 42, 49, 56, 63, 70, 78, 86, 95, 105, 117, 130, 147, 170, 205, 281, 3920]
QUANTILES_SIZE = [0, 1.37, 144.7, 319.53, 479.46, 631.97, 783.38, 937.91, 1098.62, 1265.47, 1448.32, 1648.27,
                  1876.08, 2142.06, 2465.37, 2866.31, 3401.59, 4155.73, 5400.08, 8037.54, 223212.26]
GRADES = [("A", 80), ("B", 70), ("C", 55), ("D", 40), ("E", 25), ("F", 10)]


def _quantile(q: list[float], v: float) -> float:
    for i in range(1, len(q)):
        if v < q[i]:
            return i - 1 + (v - q[i - 1]) / (q[i] - q[i - 1])
    return len(q) - 1


def score(dom: int, requests: int, size_kb: float) -> int:
    qd, qr, qs = _quantile(QUANTILES_DOM, dom), _quantile(QUANTILES_REQ, requests), _quantile(QUANTILES_SIZE, size_kb)
    return round(100 - 5 * (3 * qd + 2 * qr + qs) / 6)


def grade(s: float) -> str:
    return next((g for g, limit in GRADES if s > limit), "G")


def ghg(s: float) -> float:  # g CO2e per visit (EcoIndex formula)
    return round(100 * (2 + 2 * (50 - s) / 100)) / 100


def water(s: float) -> float:  # cl of water per visit (EcoIndex formula)
    return round(100 * (3 + 3 * (50 - s) / 100)) / 100


def _refs(tags) -> list[str]:
    refs = []
    for t in tags:
        if t.closing:
            continue
        a = t.attrs
        if t.name == "script" and a.get("src"):
            refs.append(a["src"])
        elif t.name == "link" and a.get("href") and re.search(r"stylesheet|icon|preload|manifest", a.get("rel", ""), re.I):
            refs.append(a["href"])
        elif t.name in ("img", "iframe", "embed", "source", "audio", "video", "track") and a.get("src"):
            refs.append(a["src"])
        elif t.name in ("img", "source") and a.get("srcset") and not a.get("src"):
            refs.append(a["srcset"].split(",")[0].strip().split(" ")[0])
        if t.name == "video" and a.get("poster"):
            refs.append(a["poster"])
        if t.name == "object" and a.get("data"):
            refs.append(a["data"])
    return [r for r in refs if r and not r.startswith(("data:", "#", "{", "$"))]


def page(inv: Inventory, fi: FileInfo) -> dict | None:
    from .green import _resolve  # same path resolution as the other green rules
    text = fi.text()
    tags = scan_tags(text)
    if not any(t.name == "html" and not t.closing for t in tags):
        return None  # fragment or partial template, not a full page
    dom, depth_svg = 0, 0
    for t in tags:
        if t.name == "svg":
            depth_svg += -1 if t.closing else 1
            if not t.closing:
                dom += 1
            continue
        if not t.closing and depth_svg == 0:
            dom += 1
    refs = list(dict.fromkeys(_refs(tags)))
    size = fi.size
    external = 0
    seen = {fi.path}
    for r in refs:
        hit = _resolve(inv, fi, r)
        if hit and hit.path not in seen:
            seen.add(hit.path)
            size += hit.size
            if hit.kind == "style":  # fonts and images loaded by local CSS
                for u in re.findall(r"url\(\s*['\"]?([^'\")]+)", hit.text() or ""):
                    sub = _resolve(inv, hit, u)
                    if sub and sub.path not in seen:
                        seen.add(sub.path)
                        size += sub.size
                        refs.append(u)
        elif not hit:
            external += 1
    requests = 1 + len(refs)
    size_kb = size / 1024
    s = score(dom, requests, size_kb)
    return {"page": fi.path, "dom": dom, "requests": requests, "size_kb": round(size_kb, 1),
            "external": external, "score": s, "grade": grade(s),
            "ghg_g": ghg(s), "water_cl": water(s)}


def run(inv: Inventory) -> tuple[list[dict], list[Finding]]:
    pages, out = [], []
    for fi in inv.by_kind("markup"):
        if fi.minified or not fi.text():
            continue
        p = page(inv, fi)
        if not p:
            continue
        pages.append(p)
        if p["grade"] in "DEFG":
            sev = "major" if p["grade"] in "FG" else "minor"
            out.append(mk("green.ecoindex", fi, 1,
                          f"Estimated EcoIndex {p['score']}/100 (grade {p['grade']}): {p['dom']} elements, "
                          f"{p['requests']} requests, {p['size_kb']:.0f} KB"
                          + (f" (+ {p['external']} external resource(s) not weighed)" if p["external"] else "")
                          + f". About {p['ghg_g']} g CO2e and {p['water_cl']} cl of water per visit.",
                          severity=sev, snippet=f"{p['page']}: EcoIndex {p['grade']}", source="ecoindex"))
    return sorted(pages, key=lambda p: p["score"]), out
