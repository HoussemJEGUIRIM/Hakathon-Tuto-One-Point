"""Tests of the logging setup: levels, log file, secret masking, and what the pipeline logs."""

import io
import logging

import httpx
import pytest

from auditor.llm.circuit import CircuitBreaker
from auditor.logs import setup_logging

from .conftest import MESSAGES, chat_ok

SECRET = "Hunter" + "2Secret!Value"


@pytest.fixture(autouse=True)
def restore_logging():
    """Undo ``setup_logging`` after each test so that other tests keep the default logging."""
    root = logging.getLogger("auditor")
    yield
    for handler in list(root.handlers):
        root.removeHandler(handler)
        handler.close()
    root.setLevel(logging.NOTSET)
    root.propagate = True


def test_console_level_and_debug_file(tmp_path):
    console = io.StringIO()
    path = setup_logging("warning", tmp_path / "logs" / "auditor.log", stream=console)
    log = logging.getLogger("auditor.test")
    log.debug("détail")
    log.info("étape")
    log.warning("attention")
    assert "attention" in console.getvalue() and "étape" not in console.getvalue()
    content = path.read_text(encoding="utf-8")
    assert "DEBUG" in content and "détail" in content and "WARNING" in content


def test_verbose_console_and_no_file(tmp_path):
    console = io.StringIO()
    assert setup_logging("debug", None, stream=console) is None
    logging.getLogger("auditor.test").debug("détail")
    assert "DEBUG" in console.getvalue() and "détail" in console.getvalue()


def test_secrets_are_masked_in_messages_and_tracebacks(tmp_path):
    console = io.StringIO()
    path = setup_logging("debug", tmp_path / "auditor.log", stream=console)
    log = logging.getLogger("auditor.test")
    log.info('réponse : password = "%s"', SECRET)
    try:
        raise ValueError(f'token = "{SECRET}"')
    except ValueError:
        log.exception("échec")
    for text in (console.getvalue(), path.read_text(encoding="utf-8")):
        assert SECRET not in text and "****" in text


def test_reconfiguring_does_not_duplicate_lines():
    console = io.StringIO()
    setup_logging("info", None, stream=console)
    setup_logging("info", None, stream=console)
    logging.getLogger("auditor.test").info("une fois")
    assert console.getvalue().count("une fois") == 1


def test_unknown_level_is_rejected():
    with pytest.raises(ValueError, match="niveau de log inconnu"):
        setup_logging("bavard", None)


def test_circuit_breaker_transitions_are_logged():
    console = io.StringIO()
    setup_logging("info", None, stream=console)
    now = [0.0]
    breaker = CircuitBreaker(failure_threshold=1, cooldown_s=10, clock=lambda: now[0], name="mammouth")
    breaker.record_failure()
    now[0] = 11
    assert breaker.allow()
    breaker.record_success()
    text = console.getvalue()
    assert "[mammouth] circuit ouvert" in text
    assert "[mammouth] circuit semi-ouvert" in text
    assert "[mammouth] circuit refermé" in text


async def test_client_logs_requests_and_retries(make_client):
    console = io.StringIO()
    setup_logging("debug", None, stream=console)
    responses = iter([httpx.Response(503), httpx.Response(200, json=chat_ok("ok"))])
    client = make_client(lambda request: next(responses))
    await client.complete(MESSAGES)
    text = console.getvalue()
    assert "HTTP 503" in text and "nouvel essai 2/3" in text
    assert "chat ← " in text and "sk-test" not in text  # the API key never appears
