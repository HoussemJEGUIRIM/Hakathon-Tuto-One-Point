"""Lot B (short version) and E5: Express rules, each with a vulnerable mini-app and its fixed version."""
from pathlib import Path

from audit.inventory import build_inventory
from audit.rules import security

from .conftest import by_rule

PKG = '{"dependencies": {"express": "4.19.2", "express-session": "1.18.0"}}'

VULNERABLE = {
    "package.json": PKG,
    ".env": "SESSION_SECRET=x\n",
    ".gitignore": "node_modules/\n",
    "server.js": """const express = require("express");
const session = require("express-session");

const app = express();

app.use(express.static(__dirname));
app.use(session({
  secret: process.env.SESSION_SECRET || "covoit-beaulieu-2024",
  cookie: { httpOnly: true },
}));
""",
    "routes/trajets.js": """router.get("/", function (req, res) {
  const ville = req.query.ville || "";
  const sql = "SELECT t.* FROM trajets t JOIN membres m ON m.id = t.conducteur_id " +
    "WHERE t.depart LIKE '%" + ville + "%' ORDER BY t.date";
  db.all(sql, function () {});
});
""",
    "routes/compte.js": """router.post("/mot-de-passe-oublie", function (req, res) {
  const jeton = Math.random().toString(36).slice(2, 10);
  db.run("UPDATE membres SET jeton = ? WHERE email = ?", [jeton, req.body.email]);
});
router.post("/connexion", function (req, res) {
  db.get("SELECT * FROM membres WHERE email = ? AND mot_de_passe = ?", [req.body.email, h(req.body.mdp)],
    function (err, membre) {
      req.session.membre = membre;
    });
});
""",
    "views/index.ejs": """<form action="/" method="get"><input name="q"></form>
<form action="/compte/connexion" method="post">
  <input name="email">
</form>
""",
    "views/trajet.ejs": '<form method="post" action="/commentaire"><textarea name="t"></textarea></form>\n',
}

FIXED = {
    "package.json": PKG.replace('"express-session"', '"helmet": "7.1.0", "csrf-sync": "4.0.0", "express-session"'),
    ".env": "SESSION_SECRET=x\n",
    ".gitignore": "node_modules/\n.env\n",
    "server.js": """const express = require("express");
const helmet = require("helmet");
const session = require("express-session");

const app = express();
app.use(helmet());
app.use(express.static(path.join(__dirname, "public"), { maxAge: "7d" }));
app.use(session({
  secret: process.env.SESSION_SECRET,
  cookie: { httpOnly: true, sameSite: "lax" },
}));
""",
    "routes/trajets.js": """router.get("/", function (req, res) {
  const ville = req.query.ville || "";
  const sql = "SELECT t.* FROM trajets t JOIN membres m ON m.id = t.conducteur_id " +
    "WHERE t.depart LIKE ? ORDER BY t.date";
  db.all(sql, ["%" + ville + "%"], function () {});
});
""",
    "routes/compte.js": """const rateLimit = require("express-rate-limit");
router.post("/mot-de-passe-oublie", rateLimit({ max: 5 }), function (req, res) {
  const jeton = crypto.randomBytes(16).toString("hex");
  const delai = Math.random() * 100;
});
router.post("/connexion", function (req, res) {
  db.get("SELECT * FROM membres WHERE email = ? AND mot_de_passe = ?", [req.body.email, h(req.body.mdp)],
    function (err, membre) {
      req.session.regenerate(function () {
        req.session.membre = membre;
      });
    });
});
""",
    "views/index.ejs": '<form action="/compte/connexion" method="post"><input name="email"></form>\n',
}


def _inv(tmp_path: Path, files: dict[str, str]):
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return build_inventory(tmp_path)


def test_express_rules_find_each_problem_at_its_line(tmp_path):
    r = by_rule(security.run(_inv(tmp_path, VULNERABLE)))
    (static,) = r["sec.static-root"]
    assert (static.file, static.line, static.severity) == ("server.js", 6, "critical") and ".env" in static.detail
    (fallback,) = r["sec.secret-fallback"]
    assert (fallback.file, fallback.line) == ("server.js", 8) and "covoit-beaulieu" not in fallback.snippet
    (csrf,) = r["sec.csrf"]
    assert (csrf.file, csrf.line) == ("views/index.ejs", 2) and "views/trajet.ejs:1" in csrf.detail
    assert [(f.file, f.line) for f in r["sec.headers"]] == [("server.js", 4)]
    assert [(f.file, f.line) for f in r["sec.weak-random"]] == [("routes/compte.js", 2)]
    assert [(f.file, f.line) for f in r["sec.session-fixation"]] == [("routes/compte.js", 8)]
    assert [(f.file, f.line) for f in r["sec.rate-limit"]] == [("routes/compte.js", 1), ("routes/compte.js", 5)]
    (env,) = r["sec.env-not-ignored"]
    assert (env.file, env.line) == (".gitignore", 1) and "git rm --cached .env" in env.fix


def test_sql_query_split_over_two_lines(tmp_path):
    (f,) = by_rule(security.run(_inv(tmp_path, VULNERABLE)))["sec.sqli"]
    assert (f.file, f.line, f.severity, f.confidence) == ("routes/trajets.js", 3, "critical", "high")


def test_fixed_app_gives_nothing(tmp_path):
    found = security.run(_inv(tmp_path, FIXED))
    rules = {"sec.static-root", "sec.secret-fallback", "sec.csrf", "sec.headers", "sec.weak-random",
             "sec.env-not-ignored", "sec.sqli", "sec.session-fixation", "sec.rate-limit"}
    assert [(f.rule, f.file, f.line) for f in found if f.rule in rules] == []


def test_express_rules_need_express(tmp_path):
    files = dict(VULNERABLE, **{"package.json": '{"dependencies": {"koa": "2.15.0"}}'})
    rules = {f.rule for f in security.run(_inv(tmp_path, files))}
    assert not rules & {"sec.static-root", "sec.secret-fallback", "sec.csrf", "sec.weak-random"}


def test_missing_gitignore(tmp_path):
    files = {k: v for k, v in VULNERABLE.items() if k != ".gitignore"}
    (env,) = by_rule(security.run(_inv(tmp_path, files)))["sec.env-not-ignored"]
    assert env.file == ".gitignore" and env.line is None
