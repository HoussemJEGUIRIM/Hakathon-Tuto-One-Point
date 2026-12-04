import json

from audit import report
from audit.findings import Finding


def mk(line, rule="a11y.input-label", detail="A placeholder is not a label.", source="rule"):
    return Finding(axis="accessibility", rule=rule, title="Form field without a label", file="form.html", line=line,
                   snippet=f'<input name="f{line}">', severity="major", fix="Add a label.", source=source,
                   detail=detail)


def test_more_than_three_occurrences_are_grouped(tmp_path):
    fs = [mk(n) for n in (3, 4, 5, 9)]
    report.write_all(fs, {"repo": "t", "step": "final"}, tmp_path)
    md = (tmp_path / "REPORT.md").read_text(encoding="utf-8")
    assert "`form.html` (4 occurrences)" in md
    assert md.count("#### [major] Form field without a label") == 1
    data = json.loads((tmp_path / "findings.json").read_text(encoding="utf-8"))
    assert len(data["findings"]) == 4  # the machine output keeps every finding


def test_three_occurrences_and_model_findings_stay_separate(tmp_path):
    fs = [mk(n) for n in (3, 4, 5)] + [mk(n, source="llm:test", detail=f"d{n}") for n in (10, 11, 12, 13)]
    report.write_all(fs, {"repo": "t", "step": "final"}, tmp_path)
    md = (tmp_path / "REPORT.md").read_text(encoding="utf-8")
    assert "occurrences)" not in md


def test_partial_banner(tmp_path):
    report.write_all([mk(3)], {"repo": "t", "step": "partial", "partial": "interrupted with Ctrl+C"}, tmp_path)
    assert "**Partial report** (interrupted with Ctrl+C)" in (tmp_path / "REPORT.md").read_text(encoding="utf-8")
    report.write_all([mk(3)], {"repo": "t", "step": "final"}, tmp_path)
    assert "Partial report" not in (tmp_path / "REPORT.md").read_text(encoding="utf-8")


def test_html_tags_stay_visible(tmp_path):
    f = mk(3, detail="Use a <button> instead of a <div>.")
    report.write_all([f], {"repo": "t", "step": "final"}, tmp_path)
    assert "`<button>`" in (tmp_path / "REPORT.md").read_text(encoding="utf-8")


def test_sarif_is_valid_json(tmp_path):
    report.write_all([mk(3)], {"repo": "t", "step": "final"}, tmp_path)
    s = json.loads((tmp_path / "findings.sarif").read_text(encoding="utf-8"))
    assert s["version"] == "2.1.0" and s["runs"][0]["results"]
