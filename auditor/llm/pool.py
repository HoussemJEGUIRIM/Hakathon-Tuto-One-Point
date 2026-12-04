"""Provider pool: providers grouped by priority, the best available level doing the work."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

import httpx

from auditor.config import ConfigError, ProviderConfig, Settings
from auditor.llm.circuit import CircuitBreaker, CircuitState
from auditor.llm.client import HealthStatus, LLMClient, OpenAICompatClient

ClientFactory = Callable[[ProviderConfig], LLMClient]
logger = logging.getLogger(__name__)


@dataclass
class ProviderSlot:
    """A provider with its client and its circuit breaker.

    Attributes:
        config: Resolved provider configuration.
        client: Client used to call the provider.
        breaker: Circuit breaker tracking the provider's availability.
    """

    config: ProviderConfig
    client: LLMClient
    breaker: CircuitBreaker = field(default_factory=CircuitBreaker)

    def __post_init__(self) -> None:
        """Name the circuit breaker after the provider, for the logs."""
        if self.breaker.name == "?":
            self.breaker.name = self.config.name

    @property
    def name(self) -> str:
        """Provider name."""
        return self.config.name

    @property
    def priority(self) -> int:
        """Provider priority; lower is preferred."""
        return self.config.priority

    @property
    def max_concurrency(self) -> int:
        """Maximum simultaneous requests to this provider."""
        return self.config.max_concurrency


class ProviderPool:
    """Providers sorted by priority (lower is preferred).

    :meth:`active` only returns the providers of the best priority level that is
    still available, so a provider of priority 10 is used only when every
    priority-0 provider is down.

    Args:
        slots: Providers of the pool.
        config_errors: Messages about providers skipped because of their configuration.
    """

    def __init__(self, slots: list[ProviderSlot], config_errors: list[str] | None = None) -> None:
        """Sort the slots by priority and store the configuration errors."""
        self.slots = sorted(slots, key=lambda s: s.priority)
        self.config_errors = list(config_errors or [])

    @classmethod
    def from_settings(
        cls,
        settings: Settings,
        environ: Mapping[str, str],
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        client_factory: ClientFactory | None = None,
    ) -> ProviderPool:
        """Build the pool from the settings.

        A misconfigured provider is skipped and reported in ``config_errors``.

        Args:
            settings: Loaded settings.
            environ: Environment variables used to resolve URLs and keys.
            transport: Custom httpx transport passed to the default clients (tests).
            client_factory: Custom client factory, overriding the default one.

        Returns:
            The provider pool.
        """
        factory = client_factory or (lambda cfg: OpenAICompatClient(cfg, transport=transport))
        slots: list[ProviderSlot] = []
        errors: list[str] = []
        for provider in settings.providers:
            try:
                resolved = provider.resolve_env(environ)
            except ConfigError as exc:
                logger.warning("provider ignoré : %s", exc)
                errors.append(str(exc))
                continue
            logger.debug(
                "provider %s : %s, modèle %s, priorité %d, concurrence %d, timeout %.0f s, santé %s",
                resolved.name, resolved.base_url, resolved.model, resolved.priority,
                resolved.max_concurrency, resolved.request_timeout_s, resolved.health_mode.value,
            )
            slots.append(ProviderSlot(config=resolved, client=factory(resolved)))
        return cls(slots, errors)

    async def __aenter__(self) -> ProviderPool:
        """Return the pool itself."""
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        """Close every client."""
        await self.aclose()

    async def startup_check(self, timeout: float | None = None) -> list[HealthStatus]:
        """Check every provider concurrently; a failing provider has its circuit opened.

        Args:
            timeout: Timeout of each health request, in seconds.

        Returns:
            One status per provider, in priority order.
        """
        logger.info("vérification de %d provider(s)…", len(self.slots))
        statuses = await asyncio.gather(*(slot.client.health(timeout=timeout) for slot in self.slots))
        for slot, status in zip(self.slots, statuses, strict=True):
            if status.ok:
                slot.breaker.record_success()
            else:
                slot.breaker.trip()
        active = [slot.name for slot in self.active()]
        if active:
            logger.info("provider(s) actif(s) : %s", ", ".join(active))
        else:
            logger.error("aucun provider LLM disponible")
        return list(statuses)

    def available(self) -> list[ProviderSlot]:
        """Return the providers whose circuit is not open."""
        return [s for s in self.slots if s.breaker.state is not CircuitState.OPEN]

    def active(self) -> list[ProviderSlot]:
        """Return the available providers of the best priority level, or an empty list."""
        candidates = self.available()
        if not candidates:
            return []
        best = min(s.priority for s in candidates)
        return [s for s in candidates if s.priority == best]

    def get(self, name: str) -> ProviderSlot:
        """Return the provider with the given name.

        Raises:
            KeyError: No provider has this name.
        """
        for slot in self.slots:
            if slot.name == name:
                return slot
        raise KeyError(name)

    async def aclose(self) -> None:
        """Close every client concurrently."""
        await asyncio.gather(*(slot.client.aclose() for slot in self.slots))
