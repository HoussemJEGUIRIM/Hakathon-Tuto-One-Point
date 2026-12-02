"""Tests of the repository-level detectors, the multiprocess runner, gitleaks and the ``scan`` command."""

import io
import json

import pytest

from auditor.cli import run_static_scan, scan_command
from auditor.detectors import StaticAnalysisRunner, analyze_batch
from auditor.detectors import registry as registry_module
from auditor.detectors.external import ExternalToolRunner, parse_gitleaks_report
from auditor.detectors.repo_level import (
    CommittedEnvDetector,
    DependencyDetector,
    LargeAssetDetector,
    VendoredDirDetector,
    parse_version,
    version_below,
)
from auditor.explore.models import DependencyManifest, FileKind, RepoInventory, SkippedDir, SourceFile
from auditor.models import Severity, Source

# Defects planted in tests/fixtures/mini_repo (+ generated parts): (rule, file, line).
EXPECTED_FINDINGS = {
    ("A11Y-LANG", "index.html", 2), ("A11Y-HEADINGS", "index.html", 12),
    ("A11Y-IMG-ALT", "index.html", 13), ("A11Y-FORM-LABEL", "index.html", 15),
    ("A11Y-CONTRAST", "styles.css", 2), ("A11Y-FOCUS", "styles.css", 7),
    ("A11Y-IMG-ALT", "templates/cart.php", 3),
    ("SEC-ENV-COMMITTED", ".env", None), ("SEC-SECRET", ".env", 2), ("SEC-SECRET", ".env", 3),
    ("SEC-SECRET", "server.js", 8), ("SEC-PERMISSIVE-CONFIG", "server.js", 6),
    ("SEC-SQL-INJECTION", "server.js", 11), ("SEC-SQL-INJECTION", "api/orders.php", 3),
    ("SEC-XSS", "app.js", 6), ("SEC-XSS", "templates/cart.php", 4),
    ("SEC-VULN-DEP", "package.json", 8), ("SEC-UNPINNED-DEP", "package.json", None),
    ("SEC-UNPINNED-DEP", "package.json", 6), ("SEC-UNPINNED-DEP", "package.json", 9),
    ("GREEN-REQUEST-IN-LOOP", "app.js", 10), ("GREEN-HEAVY-ASSET", "assets/hero.png", None),
    ("GREEN-IMG-FORMAT", "assets/hero.png", None), ("GREEN-VENDORED", "node_modules", None),
    ("GREEN-THIRD-PARTY", "index.html", 6), ("GREEN-THIRD-PARTY", "index.html", 8),
    ("GREEN-IMG-LAZY", "index.html", 13), ("GREEN-HEAVY-DEP", "package.json", 7),
    ("GREEN-HEAVY-DEP", "package.json", 8),
}
EXPECTED_HINTS = {("A11Y-KEYBOARD", "index.html", 18), ("GREEN-REQUEST-IN-LOOP", "app.js", 4)}
FIXTURE_SECRETS = ("fake-password-for-tests", "fake-token-not-a-real-secret-0000")


def keys(findings):
    """Return the (rule, file, line) set of findings."""
    return {(f.rule_id, f.location.file, f.location.line) for f in findings}


# --------------------------------------------------------------------------- repo level


def inventory_with(files=(), manifests=(), skipped=()):
    """Build an inventory from parts."""
    return RepoInventory(root="/repo", files=list(files), manifests=list(manifests),
                         skipped_dirs=list(skipped))


def meta(path, kind, size):
    """Return a metadata-only file."""
    return SourceFile(path=path, kind=kind, size_bytes=size)


def test_large_assets():
    inventory = inventory_with([
        meta("a/big.jpg", FileKind.IMAGE, 1_500_000), meta("a/mid.webp", FileKind.IMAGE, 300_000),
        meta("a/small.png", FileKind.IMAGE, 50_000), meta("v/intro.mp4", FileKind.MEDIA, 8_000_000),
    ])
    found = {(f.rule_id, f.location.file, f.severity) for f in LargeAssetDetector().detect(inventory)}
    assert found == {
        ("GREEN-HEAVY-ASSET", "a/big.jpg", Severity.MAJOR),
        ("GREEN-IMG-FORMAT", "a/big.jpg", Severity.MINOR),
        ("GREEN-HEAVY-ASSET", "a/mid.webp", Severity.MINOR),
        ("GREEN-HEAVY-ASSET", "v/intro.mp4", Severity.MAJOR),
    }


def test_vendored_dirs():
    inventory = inventory_with(skipped=[
        SkippedDir(path="node_modules", reason="vendored", size_bytes=10, file_count=1),
        SkippedDir(path="front/dist", reason="vendored", size_bytes=10, file_count=1),
    ])
    severities = {f.location.file: f.severity for f in VendoredDirDetector().detect(inventory)}
    assert severities == {"node_modules": Severity.MAJOR, "front/dist": Severity.MINOR}


def test_dependencies():
    content = (
        '{\n  "dependencies": {\n    "lodash": "4.17.15",\n    "jquery": "^3.6.0",\n    "cors": "*"\n  }\n}'
    )
    file = SourceFile(path="package.json", kind=FileKind.MANIFEST, size_bytes=len(content), content=content,
                      is_text=True)
    manifest = DependencyManifest(path="package.json", ecosystem="npm",
                                  dependencies={"lodash": "4.17.15", "jquery": "^3.6.0", "cors": "*"})
    findings = DependencyDetector().detect(inventory_with([file], [manifest]))
    assert keys(findings) == {
        ("SEC-VULN-DEP", "package.json", 3), ("SEC-UNPINNED-DEP", "package.json", 5),
        ("SEC-UNPINNED-DEP", "package.json", None), ("GREEN-HEAVY-DEP", "package.json", 3),
        ("GREEN-HEAVY-DEP", "package.json", 4),
    }
    vuln = next(f for f in findings if f.rule_id == "SEC-VULN-DEP")
    assert "CVE-2021-23337" in vuln.title and vuln.confidence == 0.85


def test_requirements_pins():
    manifest = DependencyManifest(path="requirements.txt", ecosystem="pypi",
                                  dependencies={"flask": "==3.0.0", "httpx": ">=0.27"})
    findings = DependencyDetector().detect(inventory_with(manifests=[manifest]))
    assert keys(findings) == {("SEC-UNPINNED-DEP", "requirements.txt", None)}
    assert "httpx" in findings[0].title


def test_vulnerable_range_is_less_confident():
    manifest = DependencyManifest(path="requirements.txt", ecosystem="pypi",
                                  dependencies={"requests": ">=2.0"})
    vuln = [f for f in DependencyDetector().detect(inventory_with(manifests=[manifest]))
            if f.rule_id == "SEC-VULN-DEP"]
    assert len(vuln) == 1 and vuln[0].confidence == 0.5


def test_committed_env():
    files = [meta(".env", FileKind.CONFIG, 10), meta("api/.env.production", FileKind.CONFIG, 10),
             meta(".env.example", FileKind.CONFIG, 10)]
    assert {f.location.file for f in CommittedEnvDetector().detect(inventory_with(files))} == {
        ".env", "api/.env.production"}


def test_version_helpers():
    assert parse_version("^4.17.1") == (4, 17, 1) and parse_version("latest") is None
    assert version_below((4, 17), (4, 17, 21)) and not version_below((5,), (4, 17, 21))


# --------------------------------------------------------------------------- runner


@pytest.mark.parametrize("use_processes", [False, True])
async def test_mini_repo_planted_defects_are_found(mini_repo, use_processes):
    outcome = await run_static_scan(str(mini_repo), use_processes=use_processes)
    assert EXPECTED_FINDINGS <= keys(outcome.findings)
    assert EXPECTED_HINTS <= keys(outcome.hints)
    assert not any(f.location.file.startswith("node_modules/") for f in outcome.findings + outcome.hints)
    assert outcome.errors == []
    rendered = json.dumps([f.model_dump(mode="json") for f in outcome.findings], ensure_ascii=False)
    assert not any(secret in rendered for secret in FIXTURE_SECRETS)


async def test_processes_and_threads_agree(mini_repo):
    threads = await run_static_scan(str(mini_repo), use_processes=False)
    processes = await run_static_scan(str(mini_repo), use_processes=True)
    assert keys(threads.findings) == keys(processes.findings)
    assert keys(threads.hints) == keys(processes.hints)


def test_broken_detector_is_isolated(monkeypatch):
    class Broken:
        """Detector that always fails."""

        rule_id = "BROKEN"

        def applies_to(self, file):
            """Apply to every file."""
            return True

        def detect(self, file):
            """Fail."""
            raise RuntimeError("boom")

    real = registry_module.file_detectors()
    monkeypatch.setattr(registry_module, "file_detectors", lambda: (Broken(), *real))
    file = SourceFile(path="a.js", kind=FileKind.SCRIPT, language="javascript", size_bytes=20,
                      is_text=True, content="eval(userInput);\n")
    (result,) = analyze_batch([file])
    assert result.errors == ["BROKEN: RuntimeError: boom"]
    assert [f.rule_id for f in result.findings] == ["SEC-XSS"]


async def test_files_without_content_yield_empty_results():
    files = [SourceFile(path="logo.png", kind=FileKind.IMAGE, size_bytes=10),
             SourceFile(path="a.js", kind=FileKind.SCRIPT, language="javascript", size_bytes=5, is_text=True,
                        content="eval(x)")]
    with StaticAnalysisRunner(use_processes=False, batch_max_files=1) as runner:
        results = {r.path: r async for r in runner.run(files)}
    assert results["logo.png"].findings == [] and results["a.js"].findings


async def test_pool_failure_becomes_file_errors(monkeypatch):
    runner = StaticAnalysisRunner(use_processes=False)

    def broken_pool():
        """Simulate a pool that cannot run anything (e.g. BrokenProcessPool)."""
        raise RuntimeError("pool cassé")

    monkeypatch.setattr(runner, "_pool", broken_pool)
    file = SourceFile(path="a.js", kind=FileKind.SCRIPT, size_bytes=5, is_text=True, content="x")
    results = [r async for r in runner.run([file])]
    assert results[0].errors == ["analyse statique impossible : RuntimeError: pool cassé"]


def test_repo_level_errors_are_isolated(monkeypatch):
    class Broken:
        """Repository detector that always fails."""

        name = "broken"

        def detect(self, inventory):
            """Fail."""
            raise ValueError("oups")

    monkeypatch.setattr(registry_module, "repo_detectors", lambda: (Broken(),))
    result = StaticAnalysisRunner(use_processes=False).run_repo_level(inventory_with())
    assert result.errors == ["broken: ValueError: oups"]


# --------------------------------------------------------------------------- gitleaks


def test_parse_gitleaks_report(tmp_path):
    secret = "abcd" + "1234efgh5678"
    report = [{"File": str(tmp_path / "src" / "conf.js"), "StartLine": 4, "Secret": secret,
               "Match": f"key = '{secret}'", "Description": "Generic API Key", "RuleID": "generic-api-key"}]
    (finding,) = parse_gitleaks_report(report, tmp_path)
    assert (finding.location.file, finding.location.line) == ("src/conf.js", 4)
    assert finding.sources == {Source.EXTERNAL} and secret not in finding.evidence
    assert parse_gitleaks_report({"not": "a list"}, tmp_path) == []


async def test_gitleaks_missing_is_skipped(monkeypatch, tmp_path):
    monkeypatch.setattr("auditor.detectors.external.shutil.which", lambda name: None)
    runner = ExternalToolRunner()
    assert runner.available() == [] and await runner.run(tmp_path) == [] and runner.errors == []


async def test_gitleaks_fake_process(monkeypatch, tmp_path):
    monkeypatch.setattr("auditor.detectors.external.shutil.which", lambda name: "/usr/bin/gitleaks")
    secret = "zzzz" + "9999yyyy8888"

    class FakeProcess:
        """Process stub writing a report where gitleaks would."""

        returncode = 0

        def __init__(self, args):
            """Write the report at the path given after --report-path."""
            report_path = args[args.index("--report-path") + 1]
            with open(report_path, "w", encoding="utf-8") as handle:
                json.dump([{"File": str(tmp_path / ".env"), "StartLine": 1, "Secret": secret,
                            "Match": f"KEY={secret}"}], handle)

        async def communicate(self):
            """Return empty outputs."""
            return b"", b""

    async def fake_exec(*args, **kwargs):
        """Replace asyncio.create_subprocess_exec."""
        return FakeProcess(list(args))

    monkeypatch.setattr("auditor.detectors.external.asyncio.create_subprocess_exec", fake_exec)
    (finding,) = await ExternalToolRunner().run(tmp_path)
    assert finding.location.file == ".env" and secret not in finding.evidence


# --------------------------------------------------------------------------- CLI


async def test_scan_command(mini_repo):
    out = io.StringIO()
    assert await scan_command(str(mini_repo), use_processes=False, show_hints=True, out=out) == 0
    text = out.getvalue()
    assert "Accessibilité :" in text and "Sécurité :" in text and "Green IT :" in text
    assert "[CRITIQUE] SEC-SQL-INJECTION  server.js:11" in text
    assert "Indices (à confirmer par le LLM)" in text
    assert not any(secret in text for secret in FIXTURE_SECRETS)


async def test_scan_command_missing_repo(tmp_path):
    out = io.StringIO()
    assert await scan_command(str(tmp_path / "absent"), out=out) == 2
