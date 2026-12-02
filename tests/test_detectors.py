"""Unit tests of the file-level static detectors (one positive, one negative, edge cases)."""

import pytest

from auditor.detectors.accessibility import (
    ContrastDetector,
    FocusOutlineDetector,
    FormLabelDetector,
    HeadingOrderDetector,
    HtmlLangDetector,
    ImgAltDetector,
    KeyboardDetector,
    contrast_ratio,
    parse_color,
)
from auditor.detectors.base import LineIndex, mask_secret, shannon_entropy
from auditor.detectors.green import (
    CostlyLoopDetector,
    ImgLazyDetector,
    RequestInLoopDetector,
    ThirdPartyResourceDetector,
    find_loops,
)
from auditor.detectors.html import parse_tags
from auditor.detectors.security import (
    CommandInjectionDetector,
    InsecureHttpDetector,
    PermissiveConfigDetector,
    SecretDetector,
    SqlInjectionDetector,
    XssSinkDetector,
)
from auditor.explore.classifier import FileClassifier
from auditor.explore.models import SourceFile
from auditor.models import Severity


def src(path, content):
    """Return a readable source file classified from its path."""
    kind, language = FileClassifier().classify(path, content.encode()[:8192])
    return SourceFile(path=path, kind=kind, language=language, size_bytes=len(content), is_text=True,
                      content=content, line_count=content.count("\n"))


def lines(findings):
    """Return the lines of the findings, in order."""
    return [f.location.line for f in findings]


# --------------------------------------------------------------------------- helpers


def test_line_index():
    index = LineIndex("a\nbb\nccc")
    assert [index.line_of(i) for i in (0, 1, 2, 4, 5, 7)] == [1, 1, 2, 2, 3, 3]
    assert index.line_text(2) == "bb" and index.line_text(3) == "ccc"


def test_mask_secret_and_entropy():
    assert mask_secret("abcdefghijkl") == "abcd****"
    assert mask_secret("root") == "****"
    assert shannon_entropy("aaaa") == 0
    assert shannon_entropy("abcd") == 2


def test_parse_tags_normalises_bindings_and_tracks_labels():
    tags = parse_tags('<label>Nom <input id="n"></label>\n<img :alt="x" {...props}>')
    assert tags[1].name == "input" and tags[1].in_label
    assert tags[2].has("alt") and tags[2].has_spread and tags[2].line == 2


def test_parse_tags_never_raises():
    assert isinstance(parse_tags("<div <<< </ <img src='"), list)


# --------------------------------------------------------------------------- accessibility


def test_img_alt():
    html = '<img src="a.png">\n<img src="b.png" alt="">\n<img src="c.png" aria-hidden="true">\n' \
           '<input type="image" src="go.png">'
    findings = ImgAltDetector().detect(src("index.html", html))
    assert lines(findings) == [1, 4]
    assert findings[0].confidence == 0.9


def test_img_alt_jsx_is_less_confident():
    findings = ImgAltDetector().detect(src("Card.jsx", "return <img src={logo} />;"))
    assert findings and findings[0].confidence < 0.9


def test_form_label():
    html = """<label for="email">Email</label><input id="email">
<label>Nom <input name="nom"></label>
<input aria-label="Recherche">
<input type="hidden" name="csrf"><input type="submit">
<textarea name="msg" placeholder="Votre message"></textarea>
<select name="pays"></select>"""
    assert lines(FormLabelDetector().detect(src("form.html", html))) == [5, 6]


def test_headings():
    html = "<html lang='fr'><body><h1>A</h1><h3>B</h3><h2>C</h2><h1>D</h1></body></html>"
    titles = [f.title for f in HeadingOrderDetector().detect(src("page.html", html))]
    assert titles == ["Saut de niveau de titre : h1 suivi de h3", "Plusieurs titres h1 dans la page"]


def test_headings_missing_h1_and_component_skipped():
    detector = HeadingOrderDetector()
    assert detector.detect(src("page.html", "<html><h2>x</h2></html>"))[0].title == "Page sans titre h1"
    assert not detector.applies_to(src("Card.vue", "<template><h3>x</h3></template>"))


def test_html_lang():
    detector = HtmlLangDetector()
    assert len(detector.detect(src("a.html", "<html>"))) == 1
    assert detector.detect(src("b.html", '<html lang="fr">')) == []


def test_keyboard_is_a_hint():
    html = '<div onclick="go()">x</div><div onclick="go()" role="button" tabindex="0">y</div>' \
           '<button onclick="go()">z</button>'
    findings = KeyboardDetector().detect(src("a.html", html))
    assert len(findings) == 1 and findings[0].confidence < 0.5


@pytest.mark.parametrize(
    "value, expected",
    [("#fff", (255, 255, 255)), ("#777777", (119, 119, 119)), ("rgb(0, 0, 0)", (0, 0, 0)),
     ("white !important", (255, 255, 255)), ("rgba(0,0,0,0.5)", None), ("#00000080", None),
     ("var(--x)", None)],
)
def test_parse_color(value, expected):
    assert parse_color(value) == expected


def test_contrast_ratio_reference_values():
    assert contrast_ratio((0, 0, 0), (255, 255, 255)) == pytest.approx(21)
    assert contrast_ratio((119, 119, 119), (255, 255, 255)) == pytest.approx(4.48, abs=0.01)


def test_contrast():
    css = (
        "/* a { color: #eee; background: #fff } */\n"
        ".bad {\n  color: #aaa;\n  background: #fff url(x.png);\n}\n"
        ".ok { color: #000; background-color: #fff; }\n"
        ".only { color: #eee; }"
    )
    findings = ContrastDetector().detect(src("s.css", css))
    assert lines(findings) == [3]
    assert "2.3:1" in findings[0].title


def test_focus_outline():
    detector = FocusOutlineDetector()
    assert lines(detector.detect(src("s.css", "a:focus {\n  outline: none;\n}"))) == [2]
    with_replacement = "a:focus { outline: 0; }\na:focus-visible { outline: 2px solid; }"
    assert detector.detect(src("t.css", with_replacement)) == []


# --------------------------------------------------------------------------- security

AWS_KEY = "AKIA" + "Z" * 16  # built at runtime: no secret-like literal in the repository
GITHUB_TOKEN = "ghp_" + "a1B2" * 9
PRIVATE_KEY = "-----BEGIN RSA " + "PRIVATE KEY-----"


def test_known_secret_formats_are_masked():
    code = f'const k = "{AWS_KEY}";\nconst t = "{GITHUB_TOKEN}";\n{PRIVATE_KEY}\n'
    findings = SecretDetector().detect(src("config.js", code))
    assert lines(findings) == [1, 2, 3]
    assert all(f.severity is Severity.CRITICAL for f in findings)
    evidence = " ".join(f.evidence for f in findings)
    assert AWS_KEY not in evidence and GITHUB_TOKEN not in evidence


def test_secret_assignments():
    code = """const password = "S3cr3t!Value";
const apiKey = process.env.API_KEY;
const token = 'changeme';
const passwordLabel = 'Mot';
db = connect("postgres://admin:hunter22@db:5432/app")
"""
    findings = SecretDetector().detect(src("app.js", code))
    assert lines(findings) == [1, 5]
    assert "S3cr3t!Value" not in findings[0].evidence and "hunter22" not in findings[1].evidence


def test_dotenv_plain_values_and_example_files():
    detector = SecretDetector()
    assert lines(detector.detect(src(".env", "DB_PASSWORD=abcd1234\nDEBUG=true\nAPI_TOKEN=\n"))) == [1]
    assert detector.detect(src(".env.example", "DB_PASSWORD=abcd1234\n")) == []


def test_secrets_scanned_in_minified_files():
    file = src("bundle.min.js", f'var k="{AWS_KEY}";').model_copy(update={"is_minified": True})
    assert SecretDetector().applies_to(file) and SecretDetector().detect(file)


@pytest.mark.parametrize(
    "path, line, expected",
    [
        ("a.js", "db.query(\"SELECT * FROM users WHERE id = \" + req.params.id)", True),
        ("a.js", "db.query(`SELECT * FROM users WHERE id = ${id}`)", True),
        ("a.py", 'cur.execute(f"SELECT * FROM users WHERE id = {uid}")', True),
        ("a.py", 'cur.execute("DELETE FROM users WHERE id = %s" % uid)', True),
        ("a.php", '$q = "UPDATE users SET name = \'" . $name . "\'";', True),
        ("a.js", "db.query('SELECT * FROM users WHERE id = ?', [id])", False),
        ("a.py", 'cur.execute("SELECT * FROM users WHERE id = %s", (uid,))', False),
        ("a.js", 'label = "Select a user from the list"', False),
    ],
)
def test_sql_injection(path, line, expected):
    assert bool(SqlInjectionDetector().detect(src(path, line))) is expected


@pytest.mark.parametrize(
    "path, code, expected",
    [
        ("a.js", "const { exec } = require('child_process');\nexec('ls ' + dir);", True),
        ("a.js", "const { exec } = require('child_process');\nexec('ls -la', cb);", False),
        ("a.js", "const m = /x/.exec(text);", False),
        ("a.py", "import os\nos.system('rm -rf ' + path)", True),
        ("a.py", "subprocess.run(f'ls {d}', shell=True)", True),
        ("a.php", "<?php system('ping ' . $_GET['host']);", True),
        ("a.php", "<?php $stmt->exec();", False),
    ],
)
def test_command_injection(path, code, expected):
    assert bool(CommandInjectionDetector().detect(src(path, code))) is expected


@pytest.mark.parametrize(
    "path, code, expected",
    [
        ("a.js", "el.innerHTML = '<b>' + name + '</b>';", True),
        ("a.js", "el.innerHTML = '';", False),
        ("a.js", "el.innerHTML = '<p>Bonjour</p>';", False),
        ("a.js", "if (el.innerHTML == x) {}", False),
        ("a.js", "eval(userCode);", True),
        ("a.jsx", "<div dangerouslySetInnerHTML={{ __html: html }} />", True),
        ("a.vue", '<div v-html="content"></div>', True),
        ("a.php", "<?php echo $_GET['q']; ?>", True),
        ("a.php", "<?php echo htmlspecialchars($q); ?>", False),
    ],
)
def test_xss(path, code, expected):
    assert bool(XssSinkDetector().detect(src(path, code))) is expected


def test_php_echo_superglobal_is_more_confident():
    detector = XssSinkDetector()
    direct = detector.detect(src("a.php", "<?php echo $_GET['q']; ?>"))[0]
    indirect = detector.detect(src("b.php", "<?php echo $q; ?>"))[0]
    assert direct.confidence > indirect.confidence >= 0.5


@pytest.mark.parametrize(
    "path, code, expected",
    [
        ("server.js", "app.use(cors());", True),
        ("server.js", "app.use(cors({ origin: 'https://shop.fr' }));", False),
        ("server.js", "res.setHeader('Access-Control-Allow-Origin', '*');", True),
        ("settings.py", "DEBUG = True", True),
        ("app.py", "requests.get(url, verify=False)", True),
        ("app.py", "app.run(host='0.0.0.0', debug=True)", True),
    ],
)
def test_permissive_config(path, code, expected):
    assert bool(PermissiveConfigDetector().detect(src(path, code))) is expected


def test_insecure_http():
    code = 'fetch("http://api.shop.fr/v1")\nfetch("http://localhost:3000")\n' \
           '<svg xmlns="http://www.w3.org/2000/svg">\nconst u = "https://ok.fr"'
    assert lines(InsecureHttpDetector().detect(src("a.js", code))) == [1]


# --------------------------------------------------------------------------- green


def test_img_lazy():
    html = '<img src="a.png">\n<img src="b.png" loading="lazy">'
    assert lines(ImgLazyDetector().detect(src("a.html", html))) == [1]
    assert not ImgLazyDetector().applies_to(src("A.jsx", "<img src={a} />"))


def test_third_party_resources():
    html = """<link rel="stylesheet" href="https://fonts.googleapis.com/css?family=Inter">
<script src="https://www.googletagmanager.com/gtag/js"></script>
<script src="/js/app.js"></script>
<link rel="stylesheet" href="css/site.css">"""
    findings = ThirdPartyResourceDetector().detect(src("a.html", html))
    assert lines(findings) == [1, 2]
    assert findings[0].title.startswith("Police") and findings[1].title.startswith("Script de suivi")


def test_third_party_css_import():
    css = "@import url('https://fonts.googleapis.com/css2?family=Roboto');\n@import 'local.css';"
    assert lines(ThirdPartyResourceDetector().detect(src("s.css", css))) == [1]


def test_find_loops_uses_indentation():
    code = "for (const u of users) {\n  fetch(u);\n}\nfetch(x);\nfor item in items:\n    go(item)\n"
    loops = find_loops(code)
    assert [(lp.header, lp.iterable, len(lp.body)) for lp in loops] == [(1, "users", 2), (5, "items", 2)]


def test_request_in_loop_and_polling():
    code = "for (const id of ids) {\n  await fetch('/p/' + id);\n}\nfetch('/once');\n" \
           "setInterval(() => {\n  axios.get('/cart');\n}, 1000);\n"
    findings = RequestInLoopDetector().detect(src("a.js", code))
    assert [(f.location.line, f.confidence < 0.5) for f in findings] == [(2, True), (5, False)]


def test_costly_loops():
    code = "for u in users:\n    cursor.execute('SELECT 1')\n    for v in users:\n        pass\n"
    titles = [f.title for f in CostlyLoopDetector().detect(src("a.py", code))]
    assert titles == [
        "Requête en base dans une boucle (N+1)",
        "Boucles imbriquées sur la même collection (users)",
    ]
