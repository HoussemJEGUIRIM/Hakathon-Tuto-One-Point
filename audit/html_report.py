"""AUDIT.html: the report as one light, accessible HTML page.

No script, no web font, no external file: about the weight of the text itself. Built to pass the checks it
reports on: language set, skip link, one h1 and ordered headings, tables with header cells and captions,
visible focus, contrast of at least 7:1, readable when zoomed to 200 %, dark mode and reduced motion respected.
Details use the native <details> element, so they open with the keyboard and without JavaScript.
"""
from __future__ import annotations

from collections import Counter
from html import escape

from . import good_practices, priorities
from .findings import AXES, AXIS_LABEL, Finding

CSS = """
:root{--bg:#fff;--fg:#1a1a1a;--muted:#4a4a4a;--line:#c8c8c8;--accent:#0b4f9c;--crit:#9b1c1c;--maj:#7a4b00;--min:#2f4f2f;--code:#f3f3f3}
@media (prefers-color-scheme:dark){:root{--bg:#121212;--fg:#ececec;--muted:#c4c4c4;--line:#444;--accent:#8cc4ff;--crit:#ff9b9b;--maj:#ffd27a;--min:#a8e0a8;--code:#1f1f1f}}
@media (prefers-reduced-motion:reduce){*{scroll-behavior:auto!important;transition:none!important}}
*{box-sizing:border-box}html{font-size:100%}
body{margin:0 auto;max-width:72rem;padding:1rem;background:var(--bg);color:var(--fg);font:1rem/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:var(--accent)}a:focus-visible,summary:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
.skip{position:absolute;left:-999px}.skip:focus{left:1rem;top:1rem;background:var(--bg);padding:.5rem;z-index:1}
h1{font-size:1.8rem;line-height:1.2}h2{font-size:1.4rem;margin-top:2.2rem;border-bottom:1px solid var(--line)}h3{font-size:1.1rem}
table{border-collapse:collapse;width:100%;margin:.5rem 0 1rem}caption{text-align:left;font-weight:600;padding:.3rem 0}
th,td{border:1px solid var(--line);padding:.35rem .5rem;text-align:left;vertical-align:top}th{background:var(--code)}
td.n{text-align:right}code{background:var(--code);padding:0 .2rem;border-radius:3px;overflow-wrap:anywhere;font-size:.92em}
pre{background:var(--code);padding:.6rem;overflow-x:auto;font-size:.88rem}
details{border:1px solid var(--line);border-radius:4px;padding:.3rem .6rem;margin:.4rem 0}summary{cursor:pointer;font-weight:600}
.critical{color:var(--crit)}.major{color:var(--maj)}.minor{color:var(--min)}.muted{color:var(--muted)}
.sev{font-weight:700;text-transform:uppercase;font-size:.85em}
"""


def _sev(s: str) -> str:
    return f'<span class="sev {escape(s)}">{escape(s)}</span>'


def _loc(f: Finding, meta: dict) -> str:
    loc = f"{f.file}:{f.line}" if f.line else f.file
    base = meta.get("base_link")
    if base:
        href = f"{base}/{f.file}" + (f"#L{f.line}" if f.line else "")
        return f'<a href="{escape(href)}"><code>{escape(loc)}</code></a>'
    return f"<code>{escape(loc)}</code>"


def render(kept: list[Finding], tbc: list[Finding], meta: dict, grade, grade_txt: dict, matrix_rows: list[dict]) -> str:
    by_axis = {a: [f for f in kept if f.axis == a] for a in AXES}
    h: list[str] = []
    w = h.append
    title = f"Audit report: {meta.get('repo', '')}"
    w(f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
      f'content="width=device-width, initial-scale=1"><title>{escape(title)}</title><style>{CSS}</style></head><body>')
    w('<a class="skip" href="#main">Skip to the findings</a>')
    w(f'<header><h1>{escape(title)}</h1><p class="muted">Generated on {escape(str(meta.get("date", "")))} by Prisme '
      f'(backend: {escape(str(meta.get("engine", "tools only")))}), commit <code>{escape(str(meta.get("commit", "")))}</code>. '
      'Full details: REPORT.md, findings.json, findings.sarif.</p>')
    if meta.get("partial"):
        w(f'<p role="note"><strong>Partial report</strong> ({escape(str(meta["partial"]))}).</p>')
    w("</header>")
    w('<nav aria-label="Sections"><ul>' + "".join(
        f'<li><a href="#{a}">{AXIS_LABEL[a]} ({len(by_axis[a])})</a></li>' for a in AXES if a in meta.get("axes", AXES))
      + ('<li><a href="#top">Top 10</a></li>' if kept else "")
      + ('<li><a href="#confirm">To be confirmed</a></li>' if tbc else "")
      + ('<li><a href="#coverage">Coverage</a></li>' if matrix_rows else "") + "</ul></nav>")
    w('<main id="main"><h2 id="summary">Summary</h2>')
    w('<table><caption>Findings per axis and severity</caption><thead><tr><th scope="col">Axis</th>'
      '<th scope="col">Critical</th><th scope="col">Major</th><th scope="col">Minor</th><th scope="col">Total</th>'
      '<th scope="col">Grade</th></tr></thead><tbody>')
    for a in AXES:
        c = Counter(f.severity for f in by_axis[a])
        g = grade(c)
        w(f'<tr><th scope="row">{AXIS_LABEL[a]}</th><td class="n">{c.get("critical", 0)}</td>'
          f'<td class="n">{c.get("major", 0)}</td><td class="n">{c.get("minor", 0)}</td>'
          f'<td class="n">{len(by_axis[a])}</td><td>{g} ({grade_txt[g]})</td></tr>')
    w("</tbody></table>")
    tm = (meta.get("threat_model") or {}).get("text")
    if tm:
        w(f"<p><strong>Threat model</strong>: {escape(tm)}</p>")
    top = priorities.top(kept)
    if top:
        w('<h2 id="top">Top 10</h2><ol>')
        for it in top:
            f = it.finding
            more = f' <span class="muted">(+{it.more} more like this)</span>' if it.more else ""
            w(f"<li>{_sev(f.severity)} {escape(it.title)} ({AXIS_LABEL[f.axis]}): {_loc(f, meta)}{more}</li>")
        w("</ol>")
    good = good_practices.shown(meta.get("good_practices") or [], kept)
    if good:
        w('<h2 id="good">What is done well</h2><ul>')
        for a in AXES:
            for p in (x for x in good if x["axis"] == a):
                w(f"<li>{AXIS_LABEL[a]}: {escape(p['practice'])} (<code>{escape(p['where'])}</code>)</li>")
        w("</ul>")
    for a in AXES:
        if a not in meta.get("axes", AXES):
            continue
        items = by_axis[a]
        w(f'<h2 id="{a}">{AXIS_LABEL[a]} ({len(items)} findings)</h2>')
        if not items:
            w("<p>No problem found on this axis.</p>")
            continue
        groups: dict[str, list[Finding]] = {}
        for f in items:
            groups.setdefault(f.id if f.source.startswith("llm") else f.rule, []).append(f)
        for fs in groups.values():
            f0 = fs[0]
            w(f"<details><summary>{_sev(f0.severity)} {escape(f0.title)} <span class=\"muted\">({len(fs)})</span>"
              "</summary>")
            w(f"<p><strong>Fix</strong>: {escape(f0.fix)}</p>")
            if f0.references:
                w(f"<p class=\"muted\">References: {escape(', '.join(dict.fromkeys(r for f in fs for r in f.references)))}</p>")
            w("<ul>")
            for f in fs[:40]:
                extra = f" <em>{escape(f.severity_note)}</em>" if f.severity_note else ""
                patch = ""
                if f.patch_file:
                    patch = (f' <a href="{escape(f.patch_file)}">'
                             f'{"proven patch" if f.patch_status.startswith("proven") else "suggested patch"}</a>')
                w(f"<li>{_loc(f, meta)}: {escape(f.detail or f.snippet)[:300]}{patch}{extra}</li>")
            if len(fs) > 40:
                w(f"<li>and {len(fs) - 40} more in findings.json</li>")
            w("</ul></details>")
    if tbc:
        w('<h2 id="confirm">To be confirmed by a person</h2><ul>')
        for f in tbc:
            w(f"<li>{_sev(f.severity)} {AXIS_LABEL[f.axis]}, {_loc(f, meta)}: {escape(f.title)}. "
              f"{escape(f.detail)[:250]}</li>")
        w("</ul>")
    if matrix_rows:
        w('<h2 id="coverage">Coverage</h2><table><caption>What each family of checks covered</caption><thead><tr>'
          '<th scope="col">Axis</th><th scope="col">Check</th><th scope="col">Status</th><th scope="col">Findings</th>'
          '<th scope="col">How or why</th></tr></thead><tbody>')
        for r in matrix_rows:
            w(f"<tr><td>{AXIS_LABEL[r['axis']]}</td><th scope=\"row\">{escape(r['check'])}</th><td>{escape(r['status'])}"
              f"</td><td class=\"n\">{r['findings'] or ''}</td><td>{escape(r['note'])}</td></tr>")
        w("</tbody></table>")
    fp = meta.get("footprint")
    if fp:
        w(f"<p class=\"muted\">Footprint of this audit: {fp.get('total_wh', 0):.2f} Wh, {fp.get('gco2e', 0):.2f} g CO2e, "
          f"{fp.get('llm_calls', 0)} model call(s).</p>")
    w("</main></body></html>")
    return "\n".join(h)
