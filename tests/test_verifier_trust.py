"""Lot V: true problems are no longer thrown away by a weak second opinion or by a keyword."""
from pathlib import Path

from audit.agents import verifier
from audit.findings import Finding, dedupe
from audit.inventory import build_inventory

CODE = 'const sql = "SELECT * FROM trajets WHERE depart LIKE \'%" + ville + "%\'";\n'


class FakeLLM:
    """Answers every second opinion with the same verdict."""

    def __init__(self, name: str, verdict: str = "invalid", model: str = ""):
        self.name, self.model, self.verdict, self.max_concurrency = name, model or name, verdict, 1
        self.calls = 0

    def enabled(self):
        return True

    def source_label(self):
        return self.model

    def complete_json(self, system, user, schema, *, task, max_items=None):
        self.calls += 1
        return {"verdict": self.verdict, "reason": "the query is likely parameterised elsewhere"}


def _inv(tmp_path: Path, files: dict[str, str]):
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return build_inventory(tmp_path)


def _model_finding(severity="critical", title="SQL injection in query construction", rule="sec.sqli",
                   file="routes/trajets.js", snippet="SELECT * FROM trajets"):
    return Finding("security", rule, title, file, 1, snippet, severity, "", source="llm:qwen3.5:4b",
                   confidence="medium")


CFG = {"context": False, "verify_with_llm": True, "trusted_verifiers": ["claude"], "exclusions": []}


def test_weak_model_cannot_reject_a_critical_finding(tmp_path):
    inv = _inv(tmp_path, {"routes/trajets.js": CODE})
    f = _model_finding()
    verifier.verify([f], inv, FakeLLM("ollama", model="qwen3.5:4b"), CFG)
    assert f.status == "to_confirm" and f.confidence == "low"
    assert "qwen3.5:4b" in f.detail and "parameterised" in f.detail


def test_trusted_model_rejects(tmp_path):
    inv = _inv(tmp_path, {"routes/trajets.js": CODE})
    f = _model_finding()
    verifier.verify([f], inv, FakeLLM("claude", model="opus"), CFG)
    assert f.status == "rejected" and f.reject_reason.startswith("second opinion")


def test_minor_findings_stay_rejectable_by_any_model(tmp_path):
    inv = _inv(tmp_path, {"routes/trajets.js": CODE})
    f = _model_finding(severity="minor", rule="green.llm", title="Excess data", snippet="SELECT * FROM trajets")
    f.axis = "green"
    verifier.verify([f], inv, FakeLLM("ollama"), CFG)
    assert f.status == "rejected"


def test_trusted_verifiers_come_from_config(tmp_path):
    inv = _inv(tmp_path, {"routes/trajets.js": CODE})
    f = _model_finding()
    verifier.verify([f], inv, FakeLLM("ollama", model="qwen3.5:4b"), dict(CFG, trusted_verifiers=["ollama"]))
    assert f.status == "rejected"


def test_missing_second_opinion_leaves_a_trace(tmp_path):
    inv = _inv(tmp_path, {"routes/trajets.js": CODE})
    llm = FakeLLM("ollama")
    llm.complete_json = lambda *a, **k: None
    f = _model_finding()
    verifier.verify([f], inv, llm, CFG)
    assert f.status == "kept" and "No second opinion" in f.detail


def test_exclusions_match_the_title_in_whole_words():
    ex = ["denial of service", "missing rate limit"]
    mk = lambda t, d="": Finding("security", "sec.llm", t, "a.js", 1, "x", "major", "", detail=d)  # noqa: E731
    assert verifier.excluded(mk("Unlimited bookings per swimmer per slot", "no rate limit per person"), ex) is None
    assert verifier.excluded(mk("Login has no rate limit"), ex) == "missing rate limit"
    assert verifier.excluded(mk("Missing rate limiting on login"), ex) == "missing rate limit"
    assert verifier.excluded(mk("Regular expression denial-of-service"), ex) == "denial of service"


def test_excluded_finding_goes_to_confirm(tmp_path):
    inv = _inv(tmp_path, {"routes/compte.js": 'router.post("/connexion", async (req, res) => {\n'})
    f = Finding("security", "sec.llm", "Login has no rate limit", "routes/compte.js", 1,
                'router.post("/connexion"', "major", "", source="llm:opus")
    llm = FakeLLM("claude")
    verifier.verify([f], inv, llm, dict(CFG, exclusions=["missing rate limit"]))
    assert f.status == "to_confirm" and "excluded by configuration" in f.detail and llm.calls == 0


def test_tool_secrets_in_example_files_get_a_second_opinion(tmp_path):
    inv = _inv(tmp_path, {".env.example": "JWT_SECRET=Zq81kXw0pLmN3vB7tY2c\n",
                          "server.js": 'const k = "Zq81kXw0pLmN3vB7tY2c";\n'})
    ex = Finding("security", "sec.secret", "Secret", ".env.example", 1, "JWT_SECRET=Zq81****", "critical", "",
                 source="gitleaks")
    real = Finding("security", "sec.secret", "Secret", "server.js", 1, "const k = ...", "critical", "",
                   source="gitleaks")
    llm = FakeLLM("claude")
    assert verifier.review_tool_secrets([ex, real], inv, llm, CFG) == 1
    assert ex.status == "rejected" and real.status == "kept"


def test_rule_and_model_duplicates_are_merged():
    rule = Finding("green", "green.select-star", "SELECT * query", "routes/compte.js", 12, "SELECT * FROM",
                   "minor", "")
    model = Finding("green", "green.llm", "Excess data in SQL query", "routes/compte.js", 13,
                    "db.get('SELECT * FROM membres')", "minor", "", source="llm:qwen3.5:4b",
                    detail="Every column is read but only the name is used.")
    other = Finding("green", "green.llm", "Images not compressed", "routes/compte.js", 14, "x", "minor", "",
                    source="llm:qwen3.5:4b")
    out = dedupe([rule, model, other])
    assert len(out) == 2
    (merged,) = [f for f in out if f.rule == "green.select-star"]
    assert "llm:qwen3.5:4b" in merged.source and "Excess data in SQL query" in merged.detail
