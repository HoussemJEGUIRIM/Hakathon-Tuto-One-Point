"""Tests of the OpenAI-compatible client against a mocked HTTP transport."""

import asyncio
import json

import httpx
import pytest

from auditor.config import HealthMode
from auditor.llm.client import (
    LLMAuthError,
    LLMBadRequestError,
    LLMError,
    LLMTimeoutError,
    LLMUnavailableError,
    OpenAICompatClient,
    RetryPolicy,
)

from .conftest import FAKE_KEY, MESSAGES, chat_ok, provider_config


class Recorder:
    """MockTransport handler returning scripted responses; the last one repeats forever."""

    def __init__(self, *responses):
        """Store the scripted responses or exceptions."""
        self.responses = list(responses)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request):
        """Record the request and return (or raise) the next scripted item."""
        self.requests.append(request)
        item = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(item, Exception):
            raise item
        return item


def ok(content="réponse"):
    """Return a successful chat completion response."""
    return httpx.Response(200, json=chat_ok(content))


async def test_complete_success_sends_expected_request(make_client):
    handler = Recorder(ok("salut"))
    client = make_client(handler, extra_body={"reasoning_effort": "none", "model": "ignoré"})

    response = await client.complete(MESSAGES, json_mode=True, max_tokens=200)

    assert response.content == "salut"
    assert response.provider == "proxy"
    assert response.prompt_tokens == 12 and response.completion_tokens == 3
    request = handler.requests[0]
    assert request.method == "POST"
    assert request.url.path == "/llm/v1/chat/completions"
    assert request.headers["Authorization"] == f"Bearer {FAKE_KEY}"
    body = json.loads(request.content)
    assert body["model"] == "qwen-test"  # le champ de base gagne sur extra_body
    assert body["messages"] == MESSAGES
    assert body["max_tokens"] == 200
    assert body["response_format"] == {"type": "json_object"}
    assert body["reasoning_effort"] == "none"


async def test_gemini_openai_endpoint_keeps_base_path(make_client):
    handler = Recorder(ok())
    client = make_client(
        handler,
        name="gemini",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        api_key_env="GEMINI_API_KEY",
        model="gemini-2.5-flash",
        extra_body={"reasoning_effort": "none"},
    )
    await client.complete(MESSAGES, json_mode=True, max_tokens=800)
    request = handler.requests[0]
    assert request.url.host == "generativelanguage.googleapis.com"
    assert request.url.path == "/v1beta/openai/chat/completions"
    assert request.headers["Authorization"] == f"Bearer {FAKE_KEY}"
    body = json.loads(request.content)
    assert body["model"] == "gemini-2.5-flash" and body["reasoning_effort"] == "none"


async def test_no_authorization_header_without_key(make_client):
    handler = Recorder(ok())
    client = make_client(handler, api_key=None, api_key_env=None)
    await client.complete(MESSAGES)
    assert "Authorization" not in handler.requests[0].headers
    assert "response_format" not in json.loads(handler.requests[0].content)


async def test_unresolved_config_is_refused():
    cfg = provider_config(base_url=None, base_url_env="URL")
    with pytest.raises(ValueError, match="resolve_env"):
        OpenAICompatClient(cfg)


async def test_retry_on_429_then_success(make_client, sleeps):
    handler = Recorder(httpx.Response(429, headers={"Retry-After": "5"}), ok())
    client = make_client(handler)
    response = await client.complete(MESSAGES)
    assert response.content == "réponse"
    assert len(handler.requests) == 2
    assert sleeps.delays == [5.0]


async def test_retry_on_5xx_gives_up_after_max_attempts(make_client, sleeps):
    handler = Recorder(httpx.Response(502))
    client = make_client(handler)
    with pytest.raises(LLMUnavailableError, match="502"):
        await client.complete(MESSAGES)
    assert len(handler.requests) == 3
    assert len(sleeps.delays) == 2
    assert sleeps.delays[0] < sleeps.delays[1]  # backoff exponentiel


async def test_retry_on_connection_error(make_client):
    handler = Recorder(httpx.ConnectError("refusé"), ok())
    client = make_client(handler)
    assert (await client.complete(MESSAGES)).content == "réponse"
    assert len(handler.requests) == 2


@pytest.mark.parametrize("status", [401, 403])
async def test_auth_error_is_not_retried_and_hides_key(make_client, sleeps, status):
    handler = Recorder(httpx.Response(status, json={"detail": "Not authenticated"}))
    client = make_client(handler)
    with pytest.raises(LLMAuthError) as excinfo:
        await client.complete(MESSAGES)
    assert len(handler.requests) == 1 and sleeps.delays == []
    message = str(excinfo.value)
    assert "AUDITOR_PROXY_API_KEY" in message
    assert FAKE_KEY not in message
    assert excinfo.value.status_code == status


async def test_405_suggests_chat_health_mode(make_client):
    client = make_client(Recorder(httpx.Response(405)))
    with pytest.raises(LLMBadRequestError, match="health_mode"):
        await client.complete(MESSAGES)


async def test_404_is_not_retried(make_client):
    handler = Recorder(httpx.Response(404))
    client = make_client(handler)
    with pytest.raises(LLMBadRequestError, match="/v1"):
        await client.complete(MESSAGES)
    assert len(handler.requests) == 1


async def test_404_includes_the_server_message(make_client):
    body = [{"error": {"code": 404, "message": "This model is no longer available to new users."}}]
    client = make_client(Recorder(httpx.Response(404, json=body)))
    with pytest.raises(LLMBadRequestError, match="no longer available to new users"):
        await client.complete(MESSAGES)


async def test_read_timeout_retried_only_once(make_client, sleeps):
    handler = Recorder(httpx.ReadTimeout("lent"))
    client = make_client(handler)
    with pytest.raises(LLMTimeoutError):
        await client.complete(MESSAGES)
    assert len(handler.requests) == 2
    assert len(sleeps.delays) == 1


async def test_malformed_response(make_client):
    client = make_client(Recorder(httpx.Response(200, json={"oops": True})))
    with pytest.raises(LLMError, match="choices"):
        await client.complete(MESSAGES)


async def test_non_json_response(make_client):
    client = make_client(Recorder(httpx.Response(200, text="<html>proxy</html>")))
    with pytest.raises(LLMError, match="non JSON"):
        await client.complete(MESSAGES)


async def test_semaphore_limits_concurrency(make_client):
    current = peak = 0

    async def handler(request):
        """Track how many requests are in flight at the same time."""
        nonlocal current, peak
        current += 1
        peak = max(peak, current)
        await asyncio.sleep(0.01)
        current -= 1
        return ok()

    client = make_client(handler, max_concurrency=2)
    await asyncio.gather(*(client.complete(MESSAGES) for _ in range(6)))
    assert peak == 2


async def test_cancellation_releases_slot(make_client):
    started = asyncio.Event()
    calls = 0

    async def handler(request):
        """Hang on the first call, answer immediately afterwards."""
        nonlocal calls
        calls += 1
        if calls == 1:
            started.set()
            await asyncio.sleep(30)
        return ok("après annulation")

    client = make_client(handler, max_concurrency=1)
    task = asyncio.create_task(client.complete(MESSAGES))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    response = await asyncio.wait_for(client.complete(MESSAGES), timeout=2)
    assert response.content == "après annulation"


async def test_health_chat_mode_uses_post_only(make_client):
    handler = Recorder(ok())
    client = make_client(handler, health_mode=HealthMode.CHAT)
    status = await client.health()
    assert status.ok and status.latency_s is not None
    assert [r.method for r in handler.requests] == ["POST"]
    assert json.loads(handler.requests[0].content)["max_tokens"] == 1


async def test_health_models_mode_checks_models_then_chat(make_client):
    handler = Recorder(httpx.Response(200, json={"data": []}), ok())
    client = make_client(handler, health_mode=HealthMode.MODELS)
    status = await client.health()
    assert status.ok
    assert [(r.method, r.url.path) for r in handler.requests] == [
        ("GET", "/llm/v1/models"),
        ("POST", "/llm/v1/chat/completions"),
    ]


async def test_health_failure_is_reported_not_raised(make_client, sleeps):
    handler = Recorder(httpx.Response(503))
    client = make_client(handler)
    status = await client.health()
    assert not status.ok
    assert "503" in status.detail
    assert len(handler.requests) == 1 and sleeps.delays == []  # pas de retry pendant le health check


def test_retry_delay_is_bounded():
    policy = RetryPolicy(base_delay_s=2, max_delay_s=30, jitter=0.25)
    assert policy.delay(1, rng=lambda: 0.0) == 2
    assert policy.delay(2, rng=lambda: 0.0) == 4
    assert policy.delay(10, rng=lambda: 1.0) == 30
