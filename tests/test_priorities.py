"""Lot G1: a Top 10 that shows the three axes, one line for all dependencies, and "What is done well"."""
from pathlib import Path

from audit import good_practices, priorities, report
from audit.findings import Finding, sort_key
from audit.inventory import build_inventory


def F(axis, rule, sev, line=1, detail="", file="app.js", source="rule"):
    return Finding(axis, rule, f"title {rule}", file, line, "x", sev, "Fix it.", source=source, detail=detail)


def _audit_finale_like():
    sec = [F("security", f"sec.r{i}", "critical", i) for i in range(6)]
    xss = F("security", "sec.xss", "major", 40)
    deps = [F("security", "sec.dependency", "critical", 1, "transitive dependency, brought in by express",
              file="package.json"),
            F("security", "sec.dependency", "critical", 13, "ejs 3.1.6: RCE", file="package.json"),
            F("security", "sec.dependency", "major", 15, "transitive", file="package.json")]
    deps[1].snippet = "ejs@3.1.6"
    a11y = [F("accessibility", f"a11y.r{i}", "major", i) for i in range(3)]
    green = [F("green", f"green.r{i}", "major", i) for i in range(3)]
    return sorted(sec + [xss] + deps + a11y + green, key=sort_key)


def test_top10_reserves_places_for_every_axis():
    top = priorities.top(_audit_finale_like())
    axes = [it.finding.axis for it in top]
    assert len(top) == 10
    assert axes.count("accessibility") >= 2 and axes.count("green") >= 2


def test_dependencies_make_one_line_after_the_code():
    kept = [F("security", "sec.xss", "critical", 4)] + _audit_finale_like()[:0] + [
        F("security", "sec.dependency", "critical", 1, "transitive", file="package.json"),
        F("security", "sec.dependency", "critical", 13, "direct", file="package.json")]
    kept[2].snippet = "ejs@3.1.6"
    top = priorities.top(sorted(kept, key=sort_key))
    assert [it.finding.rule for it in top] == ["sec.xss", "sec.dependency"]
    assert top[1].title == "2 vulnerable dependencies, worst: ejs 3.1.6"


def test_top3_per_axis_has_one_line_per_rule():
    kept = [F("green", "green.image-heavy", "major", i) for i in range(4)] + [F("green", "green.lazy", "minor")]
    per = priorities.top_per_axis(kept)
    assert [it.finding.rule for it in per["green"]] == ["green.image-heavy", "green.lazy"]


def _site(tmp_path: Path, files: dict[str, str]):
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return build_inventory(tmp_path)


SITE = {
    "package.json": '{"dependencies": {"express": "4.19.2"}}',
    "package-lock.json": "{}",
    "src/server.js": 'app.use(helmet());\napp.use(compression());\n'
                     'db.all("SELECT nom FROM creneaux WHERE jour = ? LIMIT 50", [jour], cb);\n',
    "public/index.html": '<!doctype html><html lang="fr"><head><title>P</title></head><body>\n'
                         '<a href="#contenu" class="lien-evitement">Aller au contenu</a>\n'
                         '<img src="a.svg" alt="Plan"></body></html>\n',
}


def test_good_practices_are_found_with_their_place(tmp_path):
    found = {p["practice"]: p["where"] for p in good_practices.detect(_site(tmp_path, SITE))}
    assert found["Security headers set with helmet"] == "src/server.js:1"
    assert found["Parameterised SQL queries"] == "src/server.js:3"
    assert found["Skip link to the main content"] == "public/index.html:2"
    assert "Dependency versions locked (lock file committed)" in found
    assert any(k.startswith("Every image has a text alternative") for k in found)


def test_a_finding_removes_the_practice_it_contradicts(tmp_path):
    practices = good_practices.detect(_site(tmp_path, SITE))
    sqli = F("security", "sec.sqli", "critical", 3, file="src/server.js")
    names = {p["practice"] for p in good_practices.shown(practices, [sqli])}
    assert "Parameterised SQL queries" not in names and "Security headers set with helmet" in names


def test_report_shows_top10_and_good_practices(tmp_path):
    kept = [f for f in _audit_finale_like() if f.rule not in ("sec.r3", "sec.r4", "sec.r5")]
    meta = {"repo": "t", "step": "final", "good_practices": [
        {"axis": "security", "practice": "Security headers set with helmet", "where": "server.js:3",
         "contradicted_by": ["sec.headers"]}]}
    report.write_all(kept, meta, tmp_path)
    md = (tmp_path / "REPORT.md").read_text(encoding="utf-8")
    assert "### Top 3 per axis" in md and "### What is done well" in md
    assert "3 vulnerable dependencies, worst: ejs 3.1.6" in md
    html = (tmp_path / "AUDIT.html").read_text(encoding="utf-8")
    assert '<h2 id="top">Top 10</h2>' in html and "What is done well" in html
