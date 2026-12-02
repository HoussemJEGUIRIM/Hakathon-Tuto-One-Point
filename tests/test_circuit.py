"""Tests of the circuit breaker state machine."""

import pytest

from auditor.llm.circuit import CircuitBreaker, CircuitState


class FakeClock:
    """Manually advanced clock."""

    def __init__(self) -> None:
        """Start at an arbitrary time."""
        self.now = 1000.0

    def __call__(self) -> float:
        """Return the current fake time."""
        return self.now


@pytest.fixture
def clock():
    """Provide a fake clock."""
    return FakeClock()


@pytest.fixture
def breaker(clock):
    """Provide a breaker opening after 3 failures, with a 60 s cooldown."""
    return CircuitBreaker(failure_threshold=3, cooldown_s=60, clock=clock)


def test_starts_closed(breaker):
    assert breaker.state is CircuitState.CLOSED
    assert breaker.allow()


def test_opens_after_threshold(breaker):
    breaker.record_failure()
    breaker.record_failure()
    assert breaker.state is CircuitState.CLOSED
    breaker.record_failure()
    assert breaker.state is CircuitState.OPEN
    assert not breaker.allow()


def test_success_resets_failure_count(breaker):
    breaker.record_failure()
    breaker.record_failure()
    breaker.record_success()
    breaker.record_failure()
    breaker.record_failure()
    assert breaker.state is CircuitState.CLOSED


def test_half_open_after_cooldown_allows_single_probe(breaker, clock):
    breaker.trip()
    clock.now += 59
    assert breaker.state is CircuitState.OPEN
    assert breaker.remaining_cooldown() == pytest.approx(1)
    clock.now += 1
    assert breaker.state is CircuitState.HALF_OPEN
    assert breaker.allow()
    assert not breaker.allow()  # un seul appel test à la fois


def test_probe_success_closes(breaker, clock):
    breaker.trip()
    clock.now += 60
    assert breaker.allow()
    breaker.record_success()
    assert breaker.state is CircuitState.CLOSED
    assert breaker.allow()


def test_probe_failure_reopens_for_full_cooldown(breaker, clock):
    breaker.trip()
    clock.now += 60
    assert breaker.allow()
    breaker.record_failure()
    assert breaker.state is CircuitState.OPEN
    clock.now += 59
    assert breaker.state is CircuitState.OPEN
    clock.now += 1
    assert breaker.state is CircuitState.HALF_OPEN


def test_invalid_threshold():
    with pytest.raises(ValueError):
        CircuitBreaker(failure_threshold=0)
