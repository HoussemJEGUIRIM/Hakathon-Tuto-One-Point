"""Deadline handling: local wall-clock time to event-loop time."""

from __future__ import annotations

from datetime import datetime, time


def resolve_deadline(deadline: time | datetime | None, now: datetime) -> datetime | None:
    """Turn a deadline into an absolute local datetime.

    Args:
        deadline: Time of day (today) or absolute datetime; ``None`` for no deadline.
        now: Current local time.

    Returns:
        The absolute deadline, or ``None``.

    Raises:
        ValueError: The deadline is already past.
    """
    if deadline is None:
        return None
    target = deadline if isinstance(deadline, datetime) else datetime.combine(now.date(), deadline)
    if target <= now:
        raise ValueError(f"échéance déjà passée ({target:%H:%M:%S})")
    return target


def to_loop_time(target: datetime, now: datetime, loop_now: float) -> float:
    """Convert an absolute deadline to the event loop clock (for ``asyncio.timeout_at``)."""
    return loop_now + (target - now).total_seconds()
