"""Async client for an OpenAI-compatible API (the VPS proxy or a local Ollama)."""

from __future__ import annotations

import asyncio
import logging
import random
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Protocol

import httpx
from pydantic import BaseModel

from auditor.config import HealthMode, ProviderConfig

Sleep = Callable[[float], Awaitable[None]]
logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------- errors


class LLMError(Exception):
    """Base error of the LLM layer.

    Args:
        message: Human-readable message, never containing secrets.
        provider: Name of the provider that failed.
        status_code: HTTP status code, if any.
    """

    def __init__(self, message: str, *, provider: str, status_code: int | None = None) -> None:
        """Store the message, provider and status code."""
        super().__init__(message)
        self.message = message
        self.provider = provider
        self.status_code = status_code

    def __str__(self) -> str:
        """Return the message prefixed with the provider name."""
        return f"[{self.provider}] {self.message}"


class LLMAuthError(LLMError):
    """401/403: missing, invalid or revoked API key. Never retried."""


class LLMUnavailableError(LLMError):
    """Network error, 429 or 5xx: provider temporarily unavailable. Retried.

    Args:
        message: Human-readable message.
        provider: Name of the provider that failed.
        status_code: HTTP status code, if any.
        retry_after_s: Delay requested by a ``Retry-After`` header, if any.
    """

    def __init__(self, message: str, *, provider: str, status_code: int | None = None,
                 retry_after_s: float | None = None) -> None:
        """Store the error details and the optional server-requested delay."""
        super().__init__(message, provider=provider, status_code=status_code)
        self.retry_after_s = retry_after_s


class LLMTimeoutError(LLMError):
    """No response within the timeout. Retried only once, since a long call is costly."""


class LLMBadRequestError(LLMError):
    """Other 4xx (404, 405, 422...): configuration or request error. Never retried."""


# --------------------------------------------------------------------------- models


class LLMResponse(BaseModel):
    """Result of a chat completion.

    Attributes:
        content: Text of the first choice.
        provider: Name of the provider that answered.
        model: Model reported by the provider.
        latency_s: Total latency including retries, in seconds.
        prompt_tokens: Prompt tokens, if reported.
        completion_tokens: Completion tokens, if reported.
    """

    content: str
    provider: str
    model: str
    latency_s: float
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class HealthStatus(BaseModel):
    """Outcome of a provider health check.

    Attributes:
        provider: Provider name.
        ok: Whether the provider answered correctly.
        model: Configured model.
        latency_s: Duration of the check when it succeeded.
        detail: ``"OK"`` or the reason of the failure.
    """

    provider: str
    ok: bool
    model: str
    latency_s: float | None = None
    detail: str = ""


@dataclass(frozen=True)
class RetryPolicy:
    """Retry rules for LLM calls.

    Attributes:
        max_attempts: Total attempts, including the first one.
        base_delay_s: Delay before the first retry.
        max_delay_s: Upper bound of any delay.
        max_timeout_retries: Retries allowed after a read timeout.
        jitter: Random extra delay, as a fraction of the base delay.
    """

    max_attempts: int = 3
    base_delay_s: float = 2.0
    max_delay_s: float = 30.0
    max_timeout_retries: int = 1
    jitter: float = 0.25

    def delay(self, attempt: int, *, rng: Callable[[], float] = random.random) -> float:
        """Return the exponential backoff delay with jitter, bounded by ``max_delay_s``.

        Args:
            attempt: Number of the attempt that just failed, starting at 1.
            rng: Random source returning a float in [0, 1), injectable for tests.

        Returns:
            The delay in seconds.
        """
        base = min(self.max_delay_s, self.base_delay_s * (2 ** (attempt - 1)))
        return min(self.max_delay_s, base * (1 + self.jitter * rng()))

    @staticmethod
    def is_retryable(error: LLMError) -> bool:
        """Return whether this kind of error may be retried."""
        return isinstance(error, (LLMUnavailableError, LLMTimeoutError))


NO_RETRY = RetryPolicy(max_attempts=1, max_timeout_retries=0)


class LLMClient(Protocol):
    """Interface of an LLM client, implemented by :class:`OpenAICompatClient` and test fakes."""

    name: str

    async def complete(self, messages: list[dict[str, str]], *, json_mode: bool = False,
                       max_tokens: int | None = None, temperature: float = 0.1) -> LLMResponse:
        """Send a chat completion and return the first choice."""
        ...

    async def health(self, timeout: float | None = None) -> HealthStatus:
        """Check that the provider answers; never raises."""
        ...

    async def aclose(self) -> None:
        """Release network resources."""
        ...


# --------------------------------------------------------------------------- client


class OpenAICompatClient:
    """Client for ``POST {base_url}/chat/completions`` with bounded concurrency and retries.

    Args:
        cfg: Resolved provider configuration.
        retry: Retry policy; defaults to :class:`RetryPolicy`.
        transport: Custom httpx transport, used by tests.
        sleep: Sleep function, injectable for tests.
        clock: Clock used to measure latency.

    Raises:
        ValueError: The configuration has not been resolved with ``resolve_env``.
    """

    def __init__(
        self,
        cfg: ProviderConfig,
        *,
        retry: RetryPolicy | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: Sleep = asyncio.sleep,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        """Create the HTTP client and the concurrency semaphore."""
        if not cfg.is_resolved:
            raise ValueError(
                f"provider '{cfg.name}' non résolu : appeler ProviderConfig.resolve_env() d'abord"
            )
        self.cfg = cfg
        self.name = cfg.name
        self._retry = retry or RetryPolicy()
        self._sleep = sleep
        self._clock = clock
        self._slots = asyncio.Semaphore(cfg.max_concurrency)

        headers = {"Accept": "application/json"}
        if cfg.api_key is not None:
            headers["Authorization"] = f"Bearer {cfg.api_key.get_secret_value()}"
        self._http = httpx.AsyncClient(
            base_url=str(cfg.base_url),
            headers=headers,
            timeout=httpx.Timeout(connect=10.0, read=cfg.request_timeout_s, write=30.0, pool=None),
            limits=httpx.Limits(max_connections=cfg.max_concurrency,
                                max_keepalive_connections=cfg.max_concurrency),
            transport=transport,
        )

    async def __aenter__(self) -> OpenAICompatClient:
        """Return the client itself."""
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        """Close the client."""
        await self.aclose()

    async def aclose(self) -> None:
        """Close the underlying HTTP connections."""
        await self._http.aclose()

    # ------------------------------------------------------------------ public API

    async def complete(self, messages: list[dict[str, str]], *, json_mode: bool = False,
                       max_tokens: int | None = None, temperature: float = 0.1) -> LLMResponse:
        """Send a chat completion, retrying according to the retry policy.

        Args:
            messages: OpenAI-style messages (``role`` and ``content``).
            json_mode: Ask for a JSON object via ``response_format``.
            max_tokens: Maximum completion tokens, if any.
            temperature: Sampling temperature.

        Returns:
            The first choice of the completion.

        Raises:
            LLMError: A subclass describing why the call failed.
        """
        payload = self._chat_payload(messages, json_mode=json_mode, max_tokens=max_tokens,
                                     temperature=temperature)
        size = sum(len(m.get("content", "")) for m in messages)
        logger.debug("[%s] chat → %s : %d messages, %d caractères, max_tokens=%s, json=%s",
                     self.name, self.cfg.model, len(messages), size, max_tokens, json_mode)
        start = self._clock()
        data = await self._post_json("chat/completions", payload, retry=self._retry)
        response = self._parse_chat(data, latency_s=self._clock() - start)
        logger.debug("[%s] chat ← %.1f s, tokens prompt=%s réponse=%s, %d caractères",
                     self.name, response.latency_s, response.prompt_tokens, response.completion_tokens,
                     len(response.content))
        if not response.content.strip():
            logger.warning("[%s] réponse vide du modèle %s (max_tokens trop bas ou réflexion trop longue ?)",
                           self.name, self.cfg.model)
        return response

    async def health(self, timeout: float | None = None) -> HealthStatus:
        """Check that the provider answers, accepts the key and has the model loaded.

        In ``models`` mode it first calls ``GET /models``; in ``chat`` mode it only
        sends a 1-token completion over POST. No retry is made.

        Args:
            timeout: Timeout of each request, in seconds; defaults to the provider's.

        Returns:
            The health status; errors are reported in it instead of being raised.
        """
        start = self._clock()
        try:
            if self.cfg.health_mode is HealthMode.MODELS:
                response = await self._send("GET", "models", timeout=timeout)
                if not response.is_success:
                    raise self._status_error(response)
            payload = self._chat_payload([{"role": "user", "content": "ping"}], json_mode=False,
                                         max_tokens=1, temperature=0.0)
            data = await self._post_json("chat/completions", payload, retry=NO_RETRY, timeout=timeout)
            self._parse_chat(data, latency_s=0.0)
        except LLMError as err:
            logger.warning("[%s] santé KO : %s", self.name, err.message)
            return HealthStatus(provider=self.name, ok=False, model=self.cfg.model, detail=err.message)
        latency = self._clock() - start
        logger.info("[%s] santé OK (%s, %.1f s)", self.name, self.cfg.model, latency)
        return HealthStatus(provider=self.name, ok=True, model=self.cfg.model, latency_s=latency, detail="OK")

    # ------------------------------------------------------------------ internals

    def _chat_payload(self, messages: list[dict[str, str]], *, json_mode: bool,
                      max_tokens: int | None, temperature: float) -> dict[str, Any]:
        """Build the request body; core fields override ``extra_body``."""
        payload: dict[str, Any] = dict(self.cfg.extra_body)
        payload.update(model=self.cfg.model, messages=messages, temperature=temperature)
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        return payload

    async def _post_json(self, path: str, payload: dict[str, Any], *, retry: RetryPolicy,
                         timeout: float | None = None) -> Any:
        """POST a JSON body and return the decoded response, retrying retryable errors."""
        attempt = 0
        timeouts = 0
        while True:
            attempt += 1
            try:
                response = await self._send("POST", path, json=payload, timeout=timeout)
                if response.is_success:
                    return self._decode(response)
                raise self._status_error(response)
            except LLMError as err:
                error = err

            if isinstance(error, LLMTimeoutError):
                timeouts += 1
                retryable = timeouts <= retry.max_timeout_retries
            else:
                retryable = retry.is_retryable(error)
            if not retryable or attempt >= retry.max_attempts:
                logger.debug("[%s] POST %s abandonné après %d tentative(s) : %s",
                             self.name, path, attempt, error.message)
                raise error
            delay = self._retry_delay(error, attempt, retry)
            logger.warning("[%s] %s — nouvel essai %d/%d dans %.1f s",
                           self.name, error.message, attempt + 1, retry.max_attempts, delay)
            await self._sleep(delay)

    async def _send(self, method: str, path: str, *, json: Any = None,
                    timeout: float | None = None) -> httpx.Response:
        """Send one request while holding a concurrency slot; map transport errors."""
        kwargs: dict[str, Any] = {}
        if timeout is not None:
            kwargs["timeout"] = timeout
        try:
            # The slot is released even if the task is cancelled (deadline, Ctrl+C).
            async with self._slots:
                started = time.perf_counter()
                response = await self._http.request(method, path, json=json, **kwargs)
                logger.debug("[%s] %s %s → HTTP %d en %.2f s", self.name, method, response.request.url,
                             response.status_code, time.perf_counter() - started)
                if not response.is_success:
                    logger.debug("[%s] corps de l'erreur : %s", self.name, response.text[:500])
                return response
        except httpx.ConnectTimeout as exc:
            raise LLMUnavailableError("délai de connexion dépassé (réseau ou serveur injoignable)",
                                      provider=self.name) from exc
        except httpx.TimeoutException as exc:
            limit = timeout if timeout is not None else self.cfg.request_timeout_s
            raise LLMTimeoutError(f"pas de réponse après {limit:.0f} s", provider=self.name) from exc
        except httpx.TransportError as exc:
            raise LLMUnavailableError(f"connexion impossible ({type(exc).__name__})",
                                      provider=self.name) from exc

    def _decode(self, response: httpx.Response) -> Any:
        """Decode a JSON body or raise an LLMError."""
        try:
            return response.json()
        except ValueError as exc:
            raise LLMError("réponse non JSON", provider=self.name,
                           status_code=response.status_code) from exc

    def _parse_chat(self, data: Any, *, latency_s: float) -> LLMResponse:
        """Extract the first choice and token usage from a chat completion body."""
        try:
            content = data["choices"][0]["message"].get("content") or ""
        except (KeyError, IndexError, TypeError, AttributeError) as exc:
            raise LLMError("réponse inattendue : pas de choices[0].message", provider=self.name) from exc
        usage = data.get("usage") or {}
        return LLMResponse(
            content=content,
            provider=self.name,
            model=data.get("model") or self.cfg.model,
            latency_s=latency_s,
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
        )

    def _status_error(self, response: httpx.Response) -> LLMError:
        """Map an unsuccessful HTTP status to a typed error with an actionable message."""
        status = response.status_code
        name = self.name
        if status in (401, 403):
            hint = f" — vérifie la variable {self.cfg.api_key_env}" if self.cfg.api_key_env else ""
            return LLMAuthError(f"clé API refusée (HTTP {status}){hint}", provider=name, status_code=status)
        if status == 404:
            server = _error_message(response)
            return LLMBadRequestError(
                f"endpoint ou modèle introuvable (HTTP 404) — vérifie base_url (…/v1 ou …/openai) "
                f"et que le modèle '{self.cfg.model}' existe" + (f" ; serveur : {server}" if server else ""),
                provider=name, status_code=status)
        if status == 405:
            return LLMBadRequestError(
                "méthode HTTP refusée (HTTP 405) — l'endpoint n'accepte pas cette méthode ; "
                "passe health_mode à \"chat\" si GET /models n'est pas relayé",
                provider=name, status_code=status)
        if status == 429:
            return LLMUnavailableError("trop de requêtes (HTTP 429)", provider=name, status_code=status,
                                       retry_after_s=_parse_retry_after(response))
        if status in (502, 503, 504):
            return LLMUnavailableError(f"backend du provider indisponible (HTTP {status})",
                                       provider=name, status_code=status)
        if status >= 500:
            return LLMUnavailableError(f"erreur serveur (HTTP {status})", provider=name, status_code=status)
        snippet = response.text[:200].replace("\n", " ")
        return LLMBadRequestError(f"requête refusée (HTTP {status}) : {snippet}", provider=name,
                                  status_code=status)

    @staticmethod
    def _retry_delay(error: LLMError, attempt: int, retry: RetryPolicy) -> float:
        """Return the delay before the next attempt, honouring ``Retry-After`` when present."""
        if isinstance(error, LLMUnavailableError) and error.retry_after_s is not None:
            return min(retry.max_delay_s, error.retry_after_s)
        return retry.delay(attempt)


def _error_message(response: httpx.Response) -> str:
    """Return the server's error message (OpenAI or Google shape), shortened; empty if none."""
    try:
        data = response.json()
    except ValueError:
        return response.text.strip()[:200]
    if isinstance(data, list) and data:
        data = data[0]
    error = data.get("error") if isinstance(data, dict) else None
    message = error.get("message") if isinstance(error, dict) else error
    return str(message or "").strip()[:200]


def _parse_retry_after(response: httpx.Response) -> float | None:
    """Return the ``Retry-After`` header in seconds, or ``None`` if absent or not numeric."""
    value = response.headers.get("Retry-After")
    if value is None:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        return None
