"""Circuit breaker: stop calling a failing provider, then probe it again after a cooldown."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from enum import StrEnum

logger = logging.getLogger(__name__)


class CircuitState(StrEnum):
    """State of a circuit breaker."""

    CLOSED = "closed"        # calls allowed
    OPEN = "open"            # provider considered down, no call
    HALF_OPEN = "half_open"  # cooldown elapsed, a single probe call is allowed


class CircuitBreaker:
    """Circuit breaker for one provider.

    Single-threaded by design: it is meant to be used from one asyncio event loop,
    so it needs no lock.

    Args:
        failure_threshold: Consecutive failures that open the circuit.
        cooldown_s: Time the circuit stays open before a probe is allowed.
        clock: Monotonic clock, injectable for tests.
        name: Provider name, used in logs.
    """

    def __init__(
        self,
        failure_threshold: int = 3,
        cooldown_s: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
        name: str = "?",
    ) -> None:
        """Create a closed circuit breaker."""
        if failure_threshold < 1:
            raise ValueError("failure_threshold doit être >= 1")
        self.name = name
        self.failure_threshold = failure_threshold
        self.cooldown_s = cooldown_s
        self._clock = clock
        self._state = CircuitState.CLOSED
        self._failures = 0
        self._opened_at = 0.0
        self._probe_in_flight = False

    @property
    def state(self) -> CircuitState:
        """Current state; an open circuit becomes half-open once the cooldown has elapsed."""
        if self._state is CircuitState.OPEN and self._clock() - self._opened_at >= self.cooldown_s:
            self._state = CircuitState.HALF_OPEN
            self._probe_in_flight = False
            logger.info("[%s] circuit semi-ouvert : un appel de test est autorisé", self.name)
        return self._state

    def remaining_cooldown(self) -> float:
        """Return the seconds left before a probe is allowed (0 if the circuit is not open)."""
        if self.state is not CircuitState.OPEN:
            return 0.0
        return max(0.0, self.cooldown_s - (self._clock() - self._opened_at))

    def allow(self) -> bool:
        """Return whether a call may be sent now.

        When half-open, only one probe call is allowed at a time.
        """
        state = self.state
        if state is CircuitState.CLOSED:
            return True
        if state is CircuitState.HALF_OPEN and not self._probe_in_flight:
            self._probe_in_flight = True
            return True
        return False

    def record_success(self) -> None:
        """Close the circuit and reset the failure count."""
        if self._state is not CircuitState.CLOSED:
            logger.info("[%s] circuit refermé : provider de nouveau utilisé", self.name)
        self._state = CircuitState.CLOSED
        self._failures = 0
        self._probe_in_flight = False

    def record_failure(self) -> None:
        """Count a failure; open the circuit at the threshold or when a probe fails."""
        if self.state is CircuitState.HALF_OPEN:
            self._open()
            return
        self._failures += 1
        logger.debug("[%s] échec %d/%d", self.name, self._failures, self.failure_threshold)
        if self._failures >= self.failure_threshold:
            self._open()

    def trip(self) -> None:
        """Open the circuit immediately (rejected key, provider down at startup)."""
        self._open()

    def _open(self) -> None:
        """Switch to the open state and start the cooldown."""
        logger.warning("[%s] circuit ouvert : provider écarté pendant %.0f s", self.name, self.cooldown_s)
        self._state = CircuitState.OPEN
        self._opened_at = self._clock()
        self._failures = 0
        self._probe_in_flight = False
