"""Deterministic rules on the fixtures: each planted problem is found, the fixed version gives nothing."""
from audit.rules import a11y, green, security

from .conftest import by_rule


def test_accessibility_rules(site):
    r = by_rule(a11y.run(site))
    assert [f.line for f in r["a11y.img-alt"]] == [10]
    assert "file name" in r["a11y.img-alt-meaningless"][0].detail
    assert r["a11y.keyboard"][0].line == 14
    assert len(r["a11y.input-label"]) == 2
    assert r["a11y.table-headers"][0].line == 15
    assert "email" in r["a11y.autocomplete"][0].detail


def test_contrast_uses_the_ancestor_background(site):
    """.legal sets no background: the footer's #333 is behind it (static cascade)."""
    (f,) = by_rule(a11y.run(site))["a11y.contrast"]
    assert f.file == "css/style.css" and f.line == 3
    assert "footer.bottom" in f.detail and "1.69:1" in f.detail


def test_security_rules(site):
    r = by_rule(security.run(site))
    assert r["sec.eval"][0].file == "js/app.js"
    assert r["sec.sri"][0].line == 7
    assert {f.file for f in r["sec.dependency"]} == {"package.json", "index.html"}
    assert "CVE-2020-11022" in " ".join(r["sec.dependency"][1].references + r["sec.dependency"][0].references)
    for rule in ("sec.dir-listing", "sec.server-tokens", "sec.no-https", "sec.headers", "sec.no-lockfile"):
        assert rule in r, rule


def test_green_rules(site):
    r = by_rule(green.run(site))
    (poll,) = r["green.polling"]
    assert "2000 ms" in poll.detail and "CONFIG.refreshMs" in poll.detail
    assert "green.compression" in r and "green.cache" in r


def test_no_false_positive_on_the_fixed_site(clean):
    found = a11y.run(clean) + security.run(clean) + green.run(clean)
    assert found == [], [(f.rule, f.file, f.line) for f in found]
