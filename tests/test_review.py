"""Router, threat model, proven patches, variant hunt and coverage matrix."""
from pathlib import Path

from audit import coverage, prompts, proof, threat
from audit.agents import variants
from audit.findings import Finding
from audit.inventory import build_inventory
from audit.rules import a11y


def test_router_only_asks_what_applies():
    assert prompts.route("green", "const PI = 3.14;") == []          # nothing to ask: no model call
    qs = prompts.route("accessibility", '<form><input name="q"></form>')
    assert 2 in qs and 0 not in qs                                    # label question yes, image question no
    assert 0 in prompts.route("green", "for (const u of ids) { await fetch(u) }")


def test_threat_model_and_adjustments(site):
    tm = threat.model(site)
    assert tm["kind"].startswith("static site") and "email" in tm["personal_fields"]
    https = Finding(axis="security", rule="sec.no-https", title="t", file="nginx.conf", line=2, snippet="listen 80;",
                    severity="major", fix="")
    secret = Finding(axis="security", rule="sec.secret", title="t", file="scripts/deploy.sh", line=1, snippet="k",
                     severity="critical", fix="")
    tooling = Finding(axis="security", rule="sec.eval", title="t", file="scripts/build.js", line=1, snippet="eval(x)",
                      severity="major", fix="")
    adj = threat.adjust([https, secret, tooling], tm)
    assert https.severity == "critical" and "personal data" in https.severity_note
    assert secret.severity == "critical" and not secret.severity_note   # secrets are never adjusted
    assert tooling.severity == "minor" and adj == {"raised": 1, "lowered": 1}
    threat.adjust([https], tm)
    assert https.severity == "critical"                                 # adjusted once only


def test_patch_is_proven_when_the_rule_stops_firing(site):
    (f,) = [x for x in a11y.run(site) if x.rule == "a11y.contrast"]
    fi = site.get(f.file)
    assert proof.attach_diff(f, fi, 3, 3, ".legal { color: #f0f0f0; }", (1, 4))
    assert f.patch_diff.startswith("--- a/css/style.css\n+++ b/css/style.css\n")
    proof.prove([f], site)
    assert f.patch_status.startswith("proven")


def test_patch_stays_proposed_when_the_rule_still_fires(site):
    (f,) = [x for x in a11y.run(site) if x.rule == "a11y.contrast"]
    assert proof.attach_diff(f, site.get(f.file), 3, 3, ".legal { color: #666666; }", (1, 4))
    proof.prove([f], site)
    assert f.patch_status == "proposed: the rule still fires on the patched copy"


def test_patch_with_a_bad_line_range_is_refused(site):
    (f,) = [x for x in a11y.run(site) if x.rule == "a11y.contrast"]
    assert not proof.attach_diff(f, site.get(f.file), 9, 12, "x", (1, 4))


def test_python_patch_must_parse():
    assert proof.parses("a.py", "def f(:\n") and proof.parses("a.py", "x = 1\n") is None
    assert proof.parses("a.json", "{") and proof.parses("a.json", "{}") is None


def test_variant_hunt_finds_the_same_code_elsewhere(tmp_path: Path):
    (tmp_path / "routes").mkdir()
    (tmp_path / "routes" / "users.js").write_text(
        'app.get("/u/:id", (req, res) => {\n  db.query("SELECT * FROM users WHERE id=" + req.params.id, res);\n});\n')
    (tmp_path / "routes" / "orders.js").write_text(
        'app.get("/o/:id", (req, res) => {\n  db.query("SELECT * FROM orders WHERE id=" + req.params.id, res);\n'
        '  db.query("SELECT 1", res);\n});\n')
    inv = build_inventory(tmp_path)
    seed = Finding(axis="security", rule="sec.sqli", title="SQL injection", file="routes/users.js", line=2,
                   snippet='db.query("SELECT * FROM users WHERE id=" + req.params.id, res);', severity="critical",
                   fix="", source="llm:test", confidence="high")
    found, n = variants.hunt([seed], inv, {})
    assert n == 1 and [(v.file, v.line) for v in found] == [("routes/orders.js", 2)]
    assert found[0].confidence == "medium" and "routes/users.js:2" in found[0].detail


def test_coverage_matrix_says_what_does_not_apply(site):
    c = coverage.compute(site, {}, {}, ["accessibility", "security", "green"])
    rows = {r["check"]: r for r in coverage.matrix(c, [])}
    assert rows["Frames (RGAA 2)"]["status"] == "not applicable"
    assert rows["Access control and authentication"]["status"] == "not applicable"
    assert rows["Forms (RGAA 11)"]["status"] == "done"
    assert rows["Dynamic content, ARIA, status messages (RGAA 7)"]["status"] == "not tested"  # no model
