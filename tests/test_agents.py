"""Tests of step 04: response parsing, agents, scheduling, workers and provider fallback."""

import asyncio
import json

import pytest

from auditor.agents import (
    LLMBudget,
    LLMWorkerPool,
    ResponseParser,
    SecurityAgent,
    WorkItem,
    WorkScheduler,
    default_agents,
    extract_json,
    priority_of,
)
from auditor.agents.base import JSON_REMINDER
from auditor.detectors.base import make_finding
from auditor.explore.models import Chunk, FileKind, SourceFile
from auditor.llm.circuit import CircuitState
from auditor.llm.client import LLMAuthError, LLMUnavailableError
from auditor.models import Axis, Severity, Source

from .conftest import FakeLLM, fake_pool, finding_when

CODE = "\n".join(
    [
        "const express = require('express');",
        "app.get('/p', (req, res) => {",
        '  const sql = "SELECT * FROM p WHERE id = " + req.query.id;',
        "  db.query(sql);",
        "});",
    ]
)
SECRET = "Sup3r" + "S3cretValue!"


def chunk(text=CODE, start=10, path="server.js", kind=FileKind.SCRIPT):
    """Return a chunk starting at line ``start``."""
    end = start + text.count("\n")
    return Chunk(id=f"{path}:{start}-{end}", path=path, kind=kind, start_line=start, end_line=end, text=text)


def item(axis=Axis.SECURITY, hints=(), **chunk_args):
    """Return a work item on a chunk."""
    c = chunk(**chunk_args)
    return WorkItem(id=WorkItem.make_id(c, axis, "sha"), axis=axis, chunk=c, hints=list(hints))


def parse(raw, work_item=None):
    """Parse an answer with the security checklist."""
    return ResponseParser().parse(raw, work_item or item(), SecurityAgent.rules, Axis.SECURITY)


def answer(**fields):
    """Return a JSON answer holding one finding."""
    return json.dumps({"findings": [fields]})


# --------------------------------------------------------------------------- JSON extraction


@pytest.mark.parametrize(
    "raw, expected",
    [
        ('{"findings": []}', {"findings": []}),
        ('Voici le résultat : {"a": 1} merci', {"a": 1}),
        ('<think>je réfléchis {pas du json}</think>{"a": 2}', {"a": 2}),
        ('```json\n{"a": 3}\n```', {"a": 3}),
        ('{"a": [1, 2,], }', {"a": [1, 2]}),
        ('{"s": "accolade } dans une chaîne", "b": 1}', {"s": "accolade } dans une chaîne", "b": 1}),
        ('[{"rule": "X"}]', [{"rule": "X"}]),
        ("pas de JSON ici", None),
        ('{"tronqué": ', None),
    ],
)
def test_extract_json(raw, expected):
    assert extract_json(raw) == expected


# --------------------------------------------------------------------------- parser


def test_verified_finding():
    (finding,) = parse(
        answer(
            rule="SEC-SQL-INJECTION",
            line=12,
            severity="critique",
            evidence='const sql = "SELECT * FROM p WHERE id = " + req.query.id;',
            title="Injection SQL",
            fix="Requête paramétrée",
        )
    )
    assert (finding.location.file, finding.location.line) == ("server.js", 12)
    assert finding.severity is Severity.CRITICAL and finding.confidence == 0.6
    assert finding.sources == {Source.LLM} and finding.recommendation == "Requête paramétrée"


def test_wrong_line_is_corrected_from_evidence():
    (near,) = parse(answer(rule="SEC-SQL-INJECTION", line=13, evidence="db.query(sql);"))
    assert near.location.line == 13
    (far,) = parse(answer(rule="SEC-SQL-INJECTION", line=99, evidence="db.query(sql);"))
    assert far.location.line == 13 and far.confidence == 0.6


def test_invented_evidence_lowers_confidence():
    (finding,) = parse(answer(rule="SEC-XSS", line=11, evidence="el.innerHTML = x"))
    assert finding.confidence == 0.35 and finding.location.line == 11


def test_finding_outside_chunk_without_evidence_is_dropped():
    assert parse(answer(rule="SEC-XSS", line=500, evidence="")) == []


def test_unknown_rule_becomes_other_and_is_capped():
    (finding,) = parse(answer(rule="SEC-WHATEVER", line=13, evidence="db.query(sql);"))
    assert finding.rule_id == "SEC-OTHER" and finding.confidence == 0.5


def test_static_hint_confirmation():
    hint = make_finding(
        axis=Axis.SECURITY,
        rule_id="SEC-SQL-INJECTION",
        title="t",
        severity=Severity.CRITICAL,
        file="server.js",
        line=12,
        confidence=0.45,
    )
    (finding,) = parse(
        answer(rule="sec-sql-injection", line="L12", evidence="SELECT * FROM p"), item(hints=[hint])
    )
    assert finding.confidence == 0.85


def test_invalid_entries_are_skipped_and_default_severity_used():
    raw = json.dumps(
        {"findings": ["texte", {"line": 12}, {"rule": "SEC-SQL-INJECTION", "line": 12, "evidence": "SELECT"}]}
    )
    (finding,) = parse(raw)
    assert finding.severity is Severity.CRITICAL  # rule default


def test_secrets_are_masked_in_llm_output():
    code = f'const password = "{SECRET}";'
    (finding,) = parse(
        answer(rule="SEC-SECRET", line=1, evidence=code, fix=f"retirer {SECRET}"), item(text=code, start=1)
    )
    assert SECRET not in finding.evidence and SECRET not in finding.recommendation


def test_secrets_never_reach_the_model():
    aws = "AKIA" + "Z" * 16
    code = f'const password = "{SECRET}";\nconst key = "{aws}";'
    _, user = SecurityAgent().build_messages(item(text=code, start=1))
    assert SECRET not in user["content"] and aws not in user["content"]
    assert '1| const password = "' in user["content"] and "****" in user["content"]


def test_masked_evidence_from_the_model_is_still_verified():
    code = f'const x = 1;\nconst password = "{SECRET}";'
    work_item = item(text=code, start=1)
    _, user = SecurityAgent().build_messages(work_item)
    masked_line = user["content"].splitlines()[-1].split("| ", 1)[1]  # what the model saw
    (finding,) = parse(answer(rule="SEC-SECRET", line=2, evidence=masked_line), work_item)
    assert finding.location.line == 2 and finding.confidence == 0.6
    assert SECRET not in finding.evidence


def test_unparsable_and_empty_answers():
    assert parse("désolé, je ne peux pas") is None
    assert parse('{"findings": []}') == []
    assert parse('{"autre": 1}') == []


# --------------------------------------------------------------------------- agents


def test_prompt_contains_checklist_hints_and_numbered_code():
    hint = make_finding(
        axis=Axis.SECURITY,
        rule_id="SEC-XSS",
        title="t",
        severity=Severity.MAJOR,
        file="server.js",
        line=11,
        confidence=0.45,
    )
    system, user = SecurityAgent().build_messages(item(hints=[hint]))
    assert "SEC-SQL-INJECTION" in system["content"] and '{"findings":[' in system["content"]
    assert "Static analysis suspects: line 11 SEC-XSS" in user["content"]
    assert "12|   const sql" in user["content"]


async def test_analyze_retries_once_on_invalid_json():
    answers = iter(["pas du json", answer(rule="SEC-SQL-INJECTION", line=12, evidence="SELECT")])
    client = FakeLLM(responder=lambda messages: next(answers))
    result = await SecurityAgent().analyze(client, item())
    assert result.parse_ok and result.calls == 2 and len(result.findings) == 1
    assert client.seen[1][-1]["content"].startswith("Your previous answer was not valid JSON")


async def test_analyze_retry_after_empty_answer_has_no_empty_assistant_turn():
    # Mistral rejects an assistant message without content (HTTP 400 invalid_request_assistant_message).
    answers = iter(["", answer(rule="SEC-SQL-INJECTION", line=12, evidence="SELECT")])
    client = FakeLLM(responder=lambda messages: next(answers))
    result = await SecurityAgent().analyze(client, item())
    assert result.parse_ok and result.calls == 2 and len(result.findings) == 1
    retry = client.seen[1]
    assert [m["role"] for m in retry] == ["system", "user"]
    assert retry[-1]["content"].endswith(JSON_REMINDER)


async def test_analyze_gives_up_after_second_invalid_answer():
    result = await SecurityAgent().analyze(FakeLLM(responder=lambda m: "toujours pas"), item())
    assert not result.parse_ok and result.findings == [] and result.calls == 2


def test_default_agents_and_relevance():
    agents = default_agents([Axis.ACCESSIBILITY, Axis.GREEN_IT])
    assert set(agents) == {Axis.ACCESSIBILITY, Axis.GREEN_IT}
    assert not agents[Axis.ACCESSIBILITY].is_relevant(chunk(kind=FileKind.SCRIPT))
    assert agents[Axis.ACCESSIBILITY].is_relevant(chunk(kind=FileKind.STYLE))


# --------------------------------------------------------------------------- scheduler


def source(path, content, kind, sha="abc"):
    """Return a readable source file."""
    return SourceFile(
        path=path,
        kind=kind,
        size_bytes=len(content),
        is_text=True,
        content=content,
        sha1=sha,
        line_count=content.count("\n") + 1,
    )


def test_budget():
    budget = LLMBudget(2)
    assert budget.try_take() and budget.try_take() and not budget.try_take()
    budget.refund()
    assert budget.remaining == 1


def test_priority():
    serious = make_finding(
        axis=Axis.SECURITY,
        rule_id="SEC-XSS",
        title="t",
        severity=Severity.MAJOR,
        file="a.js",
        line=1,
        confidence=0.45,
    )
    assert (
        priority_of(Axis.SECURITY, chunk(path="src/util.js"), [serious])
        < priority_of(Axis.SECURITY, chunk(path="routes/user.js"), [])
        < priority_of(Axis.SECURITY, chunk(path="src/util.js"), [])
        < priority_of(Axis.SECURITY, chunk(path="tests/util.js"), [])
    )


async def test_scheduler_submit_routes_axes_and_resume():
    scheduler = WorkScheduler(default_agents())
    html = source("index.html", "<html>\n<img src='a.png'>\n", FileKind.MARKUP)
    assert scheduler.submit(html) == 3  # markup matters for the three axes
    css = source("s.css", "a { color: red }\n", FileKind.STYLE)
    assert scheduler.submit(css) == 2  # accessibility and green IT
    done = WorkItem.make_id(
        Chunk(
            id="index.html:1-2", path="index.html", kind=FileKind.MARKUP, start_line=1, end_line=2, text=""
        ),
        Axis.SECURITY,
        "abc",
    )
    resumed = WorkScheduler(default_agents(), skip_ids={done})
    assert resumed.submit(html) == 2 and resumed.resumed[Axis.SECURITY] == 1


async def test_scheduler_orders_by_priority_and_closes():
    scheduler = WorkScheduler(default_agents([Axis.SECURITY]))
    scheduler.submit(source("tests/a.js", "x = 1\n", FileKind.SCRIPT))
    scheduler.submit(source("server.js", "x = 1\n", FileKind.SCRIPT))
    first = (await scheduler.queue.get())[2]
    assert first.chunk.path == "server.js"
    scheduler.close()
    with pytest.raises(RuntimeError):
        scheduler.submit(source("b.js", "x\n", FileKind.SCRIPT))


# --------------------------------------------------------------------------- workers


def scheduled(count, axis=Axis.SECURITY, budget=100):
    """Return a scheduler holding ``count`` security items on distinct files."""
    scheduler = WorkScheduler(default_agents([axis]), budget=LLMBudget(budget))
    for index in range(count):
        scheduler.submit(source(f"src/f{index}.js", "db.query(sql);\n", FileKind.SCRIPT, sha=str(index)))
    return scheduler


async def run_workers(pool, scheduler, timeout=5, **kwargs):
    """Run the workers until the queue is drained; return the pool, findings and completed ids."""
    out: asyncio.Queue = asyncio.Queue()
    done_ids = []

    async def on_done(work_item, result):
        """Record completed items."""
        done_ids.append(work_item.id)

    workers = LLMWorkerPool(
        pool, scheduler, scheduler.agents, out, on_done=on_done, idle_poll_s=0.01, **kwargs
    )
    workers.start()
    try:
        await asyncio.wait_for(scheduler.join(), timeout)
    finally:
        await workers.stop()
    findings = []
    while not out.empty():
        findings += out.get_nowait()
    return workers, findings, done_ids


async def test_primary_does_the_work_while_fallback_stays_idle():
    primary = FakeLLM("proxy", responder=finding_when(r"db\.query", "SEC-SQL-INJECTION"))
    fallback = FakeLLM("fallback")
    pool = fake_pool((primary, 0), (fallback, 10))
    workers, findings, done = await run_workers(pool, scheduled(6))
    assert primary.calls == 6 and fallback.calls == 0
    assert len(done) == len(set(done)) == 6 and len(findings) == 6
    assert workers.stats.by_provider == {"proxy": 6}


async def test_fallback_takes_over_when_primary_fails():
    primary = FakeLLM("proxy", responder=lambda m: LLMUnavailableError("Wi-Fi coupé", provider="proxy"))
    fallback = FakeLLM("fallback")
    pool = fake_pool((primary, 0), (fallback, 10))
    workers, _, done = await run_workers(pool, scheduled(8))
    assert pool.get("proxy").breaker.state is CircuitState.OPEN
    assert len(done) == len(set(done)) == 8  # every item analysed exactly once
    assert workers.stats.by_provider["fallback"] == 8 and workers.stats.failures >= 3


async def test_auth_error_trips_the_provider_immediately():
    primary = FakeLLM("proxy", responder=lambda m: LLMAuthError("clé refusée", provider="proxy"))
    fallback = FakeLLM("fallback")
    pool = fake_pool((primary, 0), (fallback, 10), max_concurrency=1)
    workers, _, done = await run_workers(pool, scheduled(3))
    assert primary.calls == 1 and len(done) == 3 and workers.stats.failures == 0


async def test_budget_exhaustion_skips_remaining_items():
    scheduler = scheduled(5, budget=2)
    workers, _, done = await run_workers(fake_pool((FakeLLM(), 0)), scheduler)
    assert len(done) == 2
    assert [reason for _, reason in scheduler.skipped] == ["budget d'appels LLM atteint"] * 3


async def test_items_are_given_up_when_no_provider_is_left():
    broken = FakeLLM("proxy", responder=lambda m: LLMUnavailableError("panne", provider="proxy"))
    scheduler = scheduled(4)
    workers, _, done = await run_workers(
        fake_pool((broken, 0), max_concurrency=1), scheduler, give_up_after_s=0.05
    )
    assert done == []
    assert len(scheduler.skipped) == 4 and len(workers.stats.failed) == 4
