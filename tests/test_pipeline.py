"""Tests of step 07: end-to-end pipeline, deadline, fallback, resume, checkpoints and the LLM commands."""

import asyncio
import io
from datetime import datetime, time, timedelta

import httpx
import pytest

from auditor.commands import agent_command, audit_command, bench_command
from auditor.llm.client import LLMUnavailableError
from auditor.models import Axis, Source
from auditor.pipeline import AuditPipeline, CheckpointStore, ProgressTracker, RunOptions, resolve_deadline
from auditor.pipeline.deadline import to_loop_time

from .conftest import FAKE_KEY, FakeLLM, chat_ok, fake_pool, finding_when
from .test_aggregate import finding


def options(tmp_path, **overrides):
    """Return fast run options writing to ``tmp_path``."""
    values = dict(
        use_processes=False, out_dir=tmp_path / "report", progress_every_s=3600, report_every_s=3600
    )
    values.update(overrides)
    return RunOptions(**values)


def rule_lines(findings):
    """Return the (rule, file, line) set of findings."""
    return {(f.rule_id, f.location.file, f.location.line) for f in findings}


# --------------------------------------------------------------------------- unit pieces


def test_resolve_deadline():
    now = datetime(2026, 12, 4, 10, 0)
    assert resolve_deadline(time(16, 30), now) == datetime(2026, 12, 4, 16, 30)
    assert resolve_deadline(None, now) is None
    with pytest.raises(ValueError, match="déjà passée"):
        resolve_deadline(time(9, 0), now)
    assert to_loop_time(now + timedelta(seconds=30), now, 100.0) == 130.0


def test_checkpoint_roundtrip_and_truncated_line(tmp_path):
    store = CheckpointStore(tmp_path / "ck")
    store.append_findings([finding(), finding("SEC-XSS", "a.js", 2)])
    store.mark_done("item-1")
    store.mark_done("item-2")
    with open(store.findings_path, "a", encoding="utf-8") as handle:
        handle.write('{"axis": "security", "rule_')  # crash in the middle of a write
    state = store.load()
    assert len(state.findings) == 2 and state.done_items == {"item-1", "item-2"}
    store.clear()
    assert store.load().findings == []


def test_progress_estimate():
    ticks = iter([0.0, 60.0])
    tracker = ProgressTracker(clock=lambda: next(ticks))
    tracker.llm_started()
    now = datetime(2026, 12, 4, 12, 0)
    assert tracker.estimate_end(done=10, remaining=20, now=now) == now + timedelta(seconds=120)


# --------------------------------------------------------------------------- end to end


async def test_static_only_audit(mini_repo, tmp_path):
    outcome = await AuditPipeline(options(tmp_path, use_llm=False)).run(mini_repo)
    assert not outcome.partial
    assert {p.name for p in outcome.report_paths} == {"AUDIT.md", "findings.json"}
    reported = rule_lines(outcome.report.findings.reported)
    assert ("SEC-SQL-INJECTION", "server.js", 11) in reported
    assert ("A11Y-IMG-ALT", "index.html", 13) in reported
    assert ("GREEN-HEAVY-ASSET", "assets/hero.png", None) in reported
    assert not outcome.report.coverage.llm_enabled
    text = (tmp_path / "report" / "AUDIT.md").read_text(encoding="utf-8")
    assert "fake-password-for-tests" not in text


async def test_llm_findings_merge_with_static(mini_repo, tmp_path):
    primary = FakeLLM(
        "proxy", responder=finding_when(r"SELECT \* FROM products", "SEC-SQL-INJECTION", "critical")
    )
    pool = fake_pool((primary, 0), (FakeLLM("fallback"), 10))
    outcome = await AuditPipeline(options(tmp_path), pool=pool).run(mini_repo)
    sql = next(
        f
        for f in outcome.report.findings.reported
        if f.rule_id == "SEC-SQL-INJECTION" and f.location.file == "server.js"
    )
    assert sql.sources == {Source.STATIC, Source.LLM} and sql.confidence == 0.98
    assert outcome.report.meta.providers_used == ["proxy"]
    assert outcome.report.coverage.chunks_analyzed_by_axis["security"] > 0
    assert outcome.report.meta.llm_calls == primary.calls


async def test_fallback_provider_finishes_the_audit(mini_repo, tmp_path):
    down = FakeLLM("proxy", responder=lambda m: LLMUnavailableError("Wi-Fi coupé", provider="proxy"))
    pool = fake_pool((down, 0), (FakeLLM("fallback"), 10))
    outcome = await AuditPipeline(options(tmp_path), pool=pool).run(mini_repo)
    assert outcome.report.meta.providers_used == ["fallback"]
    assert not outcome.partial and outcome.report.coverage.chunks_skipped_by_axis == {}


async def test_no_provider_available_means_static_only(mini_repo, tmp_path):
    pool = fake_pool((FakeLLM("proxy", healthy=False), 0))
    outcome = await AuditPipeline(options(tmp_path), pool=pool).run(mini_repo)
    assert not outcome.report.coverage.llm_enabled
    assert any("aucun provider" in e for e in outcome.report.coverage.errors)
    assert outcome.report.findings.reported


async def test_deadline_writes_a_partial_report(mini_repo, tmp_path):
    slow = FakeLLM("proxy", delay=30)
    deadline = datetime.now() + timedelta(seconds=1.5)
    started = asyncio.get_running_loop().time()
    outcome = await AuditPipeline(options(tmp_path, deadline=deadline), pool=fake_pool((slow, 0))).run(
        mini_repo
    )
    assert asyncio.get_running_loop().time() - started < 15
    assert outcome.partial and outcome.reason == "échéance atteinte"
    assert outcome.report.coverage.skipped_items  # pending items are listed
    assert ("SEC-SQL-INJECTION", "server.js", 11) in rule_lines(outcome.report.findings.reported)
    assert "Rapport partiel" in (tmp_path / "report" / "AUDIT.md").read_text(encoding="utf-8")


async def test_past_deadline_is_rejected(mini_repo, tmp_path):
    with pytest.raises(ValueError):
        await AuditPipeline(options(tmp_path, deadline=datetime.now() - timedelta(minutes=1))).run(mini_repo)


async def test_resume_skips_completed_llm_items(mini_repo, tmp_path):
    first = FakeLLM("proxy", responder=finding_when(r"innerHTML", "SEC-XSS"))
    run1 = await AuditPipeline(options(tmp_path), pool=fake_pool((first, 0))).run(mini_repo)
    assert first.calls > 0
    second = FakeLLM("proxy", responder=finding_when(r"innerHTML", "SEC-XSS"))
    run2 = await AuditPipeline(options(tmp_path, resume=True), pool=fake_pool((second, 0))).run(mini_repo)
    assert second.calls == 0
    assert rule_lines(run2.report.findings.reported) == rule_lines(run1.report.findings.reported)
    assert run2.report.coverage.chunks_analyzed_by_axis == run1.report.coverage.chunks_analyzed_by_axis


async def test_periodic_partial_report(mini_repo, tmp_path):
    slow = FakeLLM("proxy", delay=0.3)
    pipeline = AuditPipeline(
        options(tmp_path, report_every_s=0.2, axes=[Axis.SECURITY]),
        pool=fake_pool((slow, 0), max_concurrency=1),
    )
    task = asyncio.create_task(pipeline.run(mini_repo))
    report = tmp_path / "report" / "AUDIT.md"
    for _ in range(50):
        await asyncio.sleep(0.1)
        if report.is_file():
            break
    assert "analyse en cours" in report.read_text(encoding="utf-8")
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert "interruption (Ctrl+C)" in report.read_text(encoding="utf-8")


async def test_on_progress_receives_snapshots(mini_repo, tmp_path):
    snapshots = []
    slow = FakeLLM("proxy", delay=0.2)
    out = io.StringIO()
    pipeline = AuditPipeline(
        options(tmp_path, progress_every_s=0.05, axes=[Axis.SECURITY]),
        pool=fake_pool((slow, 0), max_concurrency=1),
        out=out,
        on_progress=snapshots.append,
    )
    await pipeline.run(mini_repo)
    assert snapshots
    last = snapshots[-1]
    assert last.llm_enabled and last.files_total >= last.files_read > 0
    assert last.to_dict()["by_provider"] == last.by_provider
    assert out.getvalue().splitlines()[-1].endswith(last.line())  # même ligne que la console


# --------------------------------------------------------------------------- commands

TOML = """
[run]
max_llm_calls = 50

[[providers]]
name = "proxy"
base_url_env = "AUDITOR_PROXY_URL"
api_key_env = "AUDITOR_PROXY_API_KEY"
model = "qwen-test"
max_concurrency = 2
health_mode = "chat"
"""


@pytest.fixture
def config_files(tmp_path, monkeypatch):
    """Write a configuration and a .env pointing to a mocked proxy."""
    for key in ("AUDITOR_PROXY_URL", "AUDITOR_PROXY_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    config = tmp_path / "auditor.toml"
    config.write_text(TOML, encoding="utf-8")
    env = tmp_path / ".env"
    env.write_text(
        f"AUDITOR_PROXY_URL=https://vps.test/llm/v1\nAUDITOR_PROXY_API_KEY={FAKE_KEY}\n", encoding="utf-8"
    )
    return str(config), str(env)


def mocked_proxy(content='{"findings": []}'):
    """Return a transport answering every chat completion with ``content``."""
    return httpx.MockTransport(lambda request: httpx.Response(200, json=chat_ok(content)))


async def test_audit_command_static(mini_repo, tmp_path):
    out = io.StringIO()
    run = RunOptions(
        use_llm=False,
        use_processes=False,
        out_dir=tmp_path / "r",
        axes=[],
        max_llm_calls=-1,
        report_every_s=-1,
        progress_every_s=3600,
    )
    code = await audit_command(str(mini_repo), run, config_path=str(tmp_path / "absent.toml"), out=out)
    assert code == 0
    assert "Rapport final" in out.getvalue() and (tmp_path / "r" / "AUDIT.md").is_file()


async def test_audit_command_with_mocked_proxy(mini_repo, tmp_path, config_files):
    config, env = config_files
    out = io.StringIO()
    run = RunOptions(
        use_processes=False,
        out_dir=tmp_path / "r",
        axes=[],
        max_llm_calls=-1,
        report_every_s=-1,
        progress_every_s=3600,
    )
    code = await audit_command(
        str(mini_repo), run, config_path=config, env_file=env, out=out, transport=mocked_proxy()
    )
    assert code == 0 and run.max_llm_calls == 50  # taken from the configuration
    assert "Modèle : qwen-test (proxy)" in (tmp_path / "r" / "AUDIT.md").read_text(encoding="utf-8")


async def test_agent_command(mini_repo, config_files, monkeypatch):
    config, env = config_files
    monkeypatch.chdir(mini_repo)
    content = (
        '{"findings": [{"rule": "SEC-XSS", "line": 6, "evidence": "results.innerHTML", "title": "XSS"}]}'
    )
    out = io.StringIO()
    code = await agent_command(
        Axis.SECURITY, "app.js", config_path=config, env_file=env, out=out, transport=mocked_proxy(content)
    )
    text = out.getvalue()
    assert code == 0 and "JSON valide" in text and "SEC-XSS  app.js:6" in text


async def test_bench_command(mini_repo, config_files):
    config, env = config_files
    out = io.StringIO()
    code = await bench_command(
        "proxy",
        [1, 2],
        repo=str(mini_repo),
        chunks=4,
        config_path=config,
        env_file=env,
        out=out,
        transport=mocked_proxy(),
    )
    text = out.getvalue()
    assert code == 0 and "Conseil : max_concurrency" in text and "4/4" in text
