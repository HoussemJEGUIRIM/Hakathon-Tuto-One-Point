"""Lot P: no false positive on a clean site (the four traps of audit-05-piscine), true problems still found."""
import json
import subprocess
from pathlib import Path

from audit import tools_ext
from audit.inventory import build_inventory
from audit.rules import a11y, green, security

from .conftest import by_rule

PISCINE_CSS = """:root {
  --bleu: #0b4f7c;
  --texte: #1c1c1c;
  --fond: #ffffff;
}

body {
  margin: 0;
  color: var(--texte);
  background: var(--fond);
}

a {
  color: var(--bleu);
}

.entete {
  padding: 1rem;
  background: var(--bleu);
}

.entete a {
  color: #fff;
}
"""

PISCINE_HTML = """<!doctype html>
<html lang="fr">
<head><title>Piscine</title><link rel="stylesheet" href="css/style.css"></head>
<body>
  <header class="entete">
    <nav><ul><li><a href="#horaires">Horaires</a></li></ul></nav>
  </header>
  <main id="contenu"><p>Texte <a href="mentions.html">Mentions</a></p></main>
</body>
</html>
"""


def _site(tmp_path: Path, files: dict[str, str]):
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return build_inventory(tmp_path)


def test_more_specific_selector_sets_the_colour(tmp_path):
    """`a` is blue, but `.entete a` (more specific) makes the header links white: no 1.00:1 contrast."""
    inv = _site(tmp_path, {"public/css/style.css": PISCINE_CSS, "public/index.html": PISCINE_HTML})
    assert "a11y.contrast" not in by_rule(a11y.run(inv))


def test_contrast_still_found_when_no_rule_overrides(tmp_path):
    css = PISCINE_CSS.replace(".entete a {\n  color: #fff;\n}\n", "")
    inv = _site(tmp_path, {"public/css/style.css": css, "public/index.html": PISCINE_HTML})
    (f,) = by_rule(a11y.run(inv))["a11y.contrast"]
    assert f.line == 14 and "1.00:1" in f.detail


def test_same_specificity_later_rule_wins(tmp_path):
    css = PISCINE_CSS + "\n.entete a {\n  color: #0b4f7c;\n}\n"
    inv = _site(tmp_path, {"public/css/style.css": css, "public/index.html": PISCINE_HTML})
    (f,) = by_rule(a11y.run(inv))["a11y.contrast"]
    assert f.line == css.splitlines().index("  color: #0b4f7c;") + 1


def test_static_cache_reads_the_whole_call(tmp_path):
    inv = _site(tmp_path, {
        "package.json": '{"dependencies": {"express": "4.19.2"}}',
        "src/server.js": 'app.use(express.static(path.join(__dirname, "../public"), { maxAge: "7d" }));\n'
                         'app.use("/img", express.static(path.join(__dirname, "img")));\n'})
    (f,) = by_rule(green.run(inv))["green.cache"]
    assert f.line == 2


def test_example_and_test_values_are_not_secrets(tmp_path):
    inv = _site(tmp_path, {
        ".env.example": "PORT=3000\nJWT_SECRET=remplacer-par-une-valeur-aleatoire-de-32-octets\nDB_PASSWORD=\n",
        "tests/creneaux.test.js": 'const FIXTURE = { email: "nageur@test.example", motDePasse: "test-uniquement" };\n',
        "config.example.js": 'module.exports = { apiKey: "Zq81kXw0pLmN3vB7tY2c" };\n',
        "src/db.js": 'const password = "Zq81kXw0pLmN3vB7tY2c";\n'})
    secrets = by_rule(security.run(inv)).get("sec.secret", [])
    assert sorted(f.file for f in secrets) == ["config.example.js", "src/db.js"]


def test_gitleaks_results_on_example_values_are_dropped(tmp_path, monkeypatch):
    inv = _site(tmp_path, {
        ".env.example": "JWT_SECRET=remplacer-par-une-valeur-aleatoire-de-32-octets\n",
        "server.js": 'const k = "Zq81kXw0pLmN3vB7tY2c";\n'})

    def fake_run(cmd, cwd=None, timeout=600):
        report = Path(cmd[cmd.index("--report-path") + 1])
        report.write_text(json.dumps([
            {"File": str(tmp_path / ".env.example"), "StartLine": 1, "RuleID": "generic-api-key",
             "Description": "Generic API Key", "Match": "REDACTED"},
            {"File": str(tmp_path / "server.js"), "StartLine": 1, "RuleID": "generic-api-key",
             "Description": "Generic API Key", "Match": "REDACTED"}]), encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(tools_ext, "_run", fake_run)
    assert [f.file for f in tools_ext.gitleaks(inv, "gitleaks")] == ["server.js"]
