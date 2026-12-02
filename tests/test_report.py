"""Tests of step 06: Markdown and JSON rendering, secret masking, atomic writes, git commit."""

import json
import shutil
import subprocess
from datetime import datetime

import pytest

from auditor.aggregate import FindingAggregator
from auditor.detectors.base import make_finding
from auditor.models import Axis, Severity, Source
from auditor.report import (
    AuditReport,
    Coverage,
    JsonRenderer,
    MarkdownRenderer,
    ReportWriter,
    RunMetadata,
    atomic_write,
    code_block,
    git_commit_reports,
)

SECRET = "Hunter" + "2Secret!Value"


def report(findings=(), *, partial=False, llm=False, **coverage):
    """Build a report from findings."""
    aggregator = FindingAggregator()
    aggregator.add_many(list(findings))
    meta = RunMetadata(
        repo_name="shop",
        started_at=datetime(2026, 12, 4, 10, 30),
        finished_at=datetime(2026, 12, 4, 11, 12),
        partial=partial,
        partial_reason="échéance atteinte" if partial else "",
        providers_used=["proxy"] if llm else [],
        model="qwen3.5:4b",
        llm_calls=42 if llm else 0,
    )
    coverage = Coverage(files_total=12, files_static_scanned=12, llm_enabled=llm, **coverage)
    return AuditReport(meta=meta, coverage=coverage, findings=aggregator.snapshot())


def sql_finding(**overrides):
    """Return a critical SQL injection finding."""
    values = dict(
        axis=Axis.SECURITY,
        rule_id="SEC-SQL-INJECTION",
        title="Requête SQL concaténée",
        severity=Severity.CRITICAL,
        file="server.js",
        line=11,
        evidence='db.query("SELECT " + id)',
        recommendation="Requêtes paramétrées.",
        confidence=0.9,
        source=Source.STATIC,
    )
    values.update(overrides)
    return make_finding(**values)


def test_markdown_structure():
    text = MarkdownRenderer().render(report([sql_finding()]))
    for heading in (
        "# Audit — shop",
        "## Synthèse",
        "## Corrections prioritaires",
        "## Accessibilité",
        "## Sécurité",
        "## Green IT",
        "## Couverture et méthodologie",
        "## Limites",
    ):
        assert heading in text
    assert "| Sécurité | 1 | 0 | 0 | 1 |" in text
    assert "### [CRITIQUE] SEC-SQL-INJECTION — Requête SQL concaténée" in text
    assert '```javascript\ndb.query("SELECT " + id)\n```' in text
    assert "Aucun problème détecté sur les 12 fichiers analysés." in text  # empty axes still appear
    assert "Analyse statique uniquement" in text


def test_partial_banner_and_skipped_items():
    text = MarkdownRenderer().render(
        report(
            partial=True,
            llm=True,
            chunks_skipped_by_axis={"security": 3},
            skipped_items=["server.js:1-120 (security) : échéance atteinte"],
        )
    )
    assert "⚠ Rapport partiel : échéance atteinte, 3 morceaux de code non analysés" in text
    assert "server.js:1-120 (security) : échéance atteinte" in text
    assert "Modèle : qwen3.5:4b (proxy) · 42 appels LLM" in text


def test_occurrences_and_low_confidence_appendix():
    findings = [
        sql_finding(
            rule_id="A11Y-IMG-ALT", axis=Axis.ACCESSIBILITY, file="i.html", line=n, severity=Severity.MAJOR
        )
        for n in (3, 9, 15, 21)
    ]
    weak = sql_finding(
        rule_id="SEC-XSS", line=30, confidence=0.35, source=Source.LLM, severity=Severity.MAJOR
    )
    text = MarkdownRenderer().render(report([*findings, weak]))
    assert "`i.html` lignes 3, 9, 15, 21" in text
    assert "## Annexe — À vérifier (confiance faible)" in text and "(confiance 0.35)" in text


def test_secrets_are_masked_in_every_output():
    leaky = sql_finding(
        rule_id="SEC-SECRET",
        recommendation=f'Remplacer password = "{SECRET}"',
        evidence=f'password = "{SECRET}"',
    )
    rendered = report([leaky])
    assert SECRET not in MarkdownRenderer().render(rendered)
    assert SECRET not in JsonRenderer().render(rendered)


def test_json_output_is_complete():
    data = json.loads(JsonRenderer().render(report([sql_finding()])))
    assert data["meta"]["repo_name"] == "shop"
    assert data["findings"]["reported"][0]["rule_id"] == "SEC-SQL-INJECTION"
    assert data["findings"]["reported"][0]["id"].startswith("SEC-")


def test_code_block_fence_is_longer_than_content_backticks():
    block = code_block("x = ```danger```", "a.md")
    assert block.startswith("````\n") and block.endswith("\n````")


def test_writer_writes_both_files_atomically(tmp_path):
    paths = ReportWriter(tmp_path / "out").write_sync(report([sql_finding()]))
    assert sorted(p.name for p in paths) == ["AUDIT.md", "findings.json"]
    assert not list((tmp_path / "out").glob("*.tmp"))


def test_failed_render_keeps_previous_report(tmp_path):
    target = tmp_path / "AUDIT.md"
    atomic_write(target, "ancien rapport")

    class Broken:
        """Renderer failing midway."""

        filename = "AUDIT.md"

        def render(self, report):
            """Fail."""
            raise RuntimeError("panne")

    with pytest.raises(RuntimeError):
        ReportWriter(tmp_path, [Broken()]).write_sync(report())
    assert target.read_text(encoding="utf-8") == "ancien rapport"


async def test_async_write(tmp_path):
    paths = await ReportWriter(tmp_path).write(report())
    assert all(p.is_file() for p in paths)


@pytest.mark.skipif(shutil.which("git") is None, reason="git absent")
def test_git_commit_only_commits_the_report_dir(tmp_path):
    def git(*args):
        """Run git in the temporary repository."""
        return subprocess.run(["git", *args], cwd=tmp_path, capture_output=True, text=True, check=True)

    git("init")
    git("config", "user.email", "test@example.com")
    git("config", "user.name", "Test")
    (tmp_path / "other.txt").write_text("ne pas commiter", encoding="utf-8")
    out = tmp_path / "reports" / "shop"
    ReportWriter(out).write_sync(report())
    status = git_commit_reports(out.relative_to(tmp_path), "audit: shop", cwd=tmp_path)
    assert status.startswith("rapport commité")
    committed = git("show", "--name-only", "--format=", "HEAD").stdout.split()
    assert sorted(committed) == ["reports/shop/AUDIT.md", "reports/shop/findings.json"]
