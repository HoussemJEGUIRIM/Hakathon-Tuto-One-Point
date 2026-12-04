"""Lot F2: a client call to a route or a page that the project does not declare is reported "to confirm"."""
from pathlib import Path

from audit.inventory import build_inventory
from audit.rules import endpoints

SERVER = """const express = require("express");
const path = require("path");
const trajets = require("./routes/trajets");
const compte = require("./routes/compte");
const app = express();
app.use(express.static(path.join(__dirname, "public")));
app.use("/", trajets);
app.use("/compte", compte);
"""
TRAJETS = """const router = require("express").Router();
router.get("/api/places/:id", function (req, res) {});
router.post("/trajet/:id/commentaire", function (req, res) {});
module.exports = router;
"""
COMPTE = """const express = require("express");
const router = express.Router();
router.post("/connexion", function (req, res) {});
module.exports = router;
"""
CLIENT = """const API = "/api/places";
function charger(id) { return fetch(API + "/" + id); }
function reserver(id) {
  fetch("/api/reserver/" + id, { method: "POST" });
}
function commenter(id) { fetch(`/trajet/${id}/commentaire`, { method: "GET" }); }
function sortir() { window.location.href = "connexion.html?retour=" + encodeURIComponent("#x"); }
function aide() { location.assign("aide.html"); }
"""
PAGE = """<!doctype html><html lang="fr"><head><title>T</title></head><body>
<form action="/compte/connexion" method="post"><input name="e"></form>
<form action="/compte/inscription" method="post"><input name="e"></form>
<a href="aide.html">Aide</a> <a href="https://example.org/x.html">Ailleurs</a>
<script src="js/app.js"></script>
</body></html>
"""


def _inv(tmp_path: Path, files: dict[str, str]):
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return build_inventory(tmp_path)


def _site(tmp_path):
    return _inv(tmp_path, {"server.js": SERVER, "routes/trajets.js": TRAJETS, "routes/compte.js": COMPTE,
                           "public/js/app.js": CLIENT, "public/index.html": PAGE, "public/aide.html": "<p>aide</p>"})


def test_routes_are_rebuilt_with_their_mount_prefix(tmp_path):
    r = endpoints.Routes(_site(tmp_path))
    assert ("post", "/compte/connexion") in r.routes and ("get", "/api/places/:id") in r.routes
    assert r.static == [("/", "public")]


def test_missing_route_page_and_method(tmp_path):
    found = {(f.file, f.line): f for f in endpoints.run(_site(tmp_path))}
    assert set(found) == {("public/js/app.js", 4), ("public/js/app.js", 6), ("public/js/app.js", 7),
                          ("public/index.html", 3)}
    assert all(f.status == "to_confirm" and f.rule == "sec.missing-endpoint" for f in found.values())
    assert "POST /api/reserver/" in found[("public/js/app.js", 4)].detail
    assert "only for other methods" in found[("public/js/app.js", 6)].detail
    assert "connexion.html" in found[("public/js/app.js", 7)].detail
    assert "/compte/inscription" in found[("public/index.html", 3)].detail


def test_flask_routes(tmp_path):
    inv = _inv(tmp_path, {
        "app.py": '@app.route("/api/items/<int:item_id>", methods=["GET", "DELETE"])\ndef item(item_id): pass\n',
        "static/app.js": 'fetch("/api/items/" + id, { method: "DELETE" });\nfetch("/api/item/" + id);\n'})
    assert [f.line for f in endpoints.run(inv)] == [2]


def test_front_end_only_project_is_not_judged(tmp_path):
    """No server code in the repository: an API call cannot be checked, nothing is reported."""
    inv = _inv(tmp_path, {"js/app.js": 'fetch("/api/anything/" + id);\n'})
    assert endpoints.run(inv) == []
