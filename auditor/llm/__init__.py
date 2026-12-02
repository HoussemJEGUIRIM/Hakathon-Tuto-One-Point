"""LLM access layer: OpenAI-compatible client, circuit breaker and provider pool."""

from auditor.llm.circuit import CircuitBreaker, CircuitState
from auditor.llm.client import (
    HealthStatus,
    LLMAuthError,
    LLMBadRequestError,
    LLMClient,
    LLMError,
    LLMResponse,
    LLMTimeoutError,
    LLMUnavailableError,
    OpenAICompatClient,
    RetryPolicy,
)
from auditor.llm.pool import ProviderPool, ProviderSlot

__all__ = [
    "CircuitBreaker",
    "CircuitState",
    "HealthStatus",
    "LLMAuthError",
    "LLMBadRequestError",
    "LLMClient",
    "LLMError",
    "LLMResponse",
    "LLMTimeoutError",
    "LLMUnavailableError",
    "OpenAICompatClient",
    "ProviderPool",
    "ProviderSlot",
    "RetryPolicy",
]
