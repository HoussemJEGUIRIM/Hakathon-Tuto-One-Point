"""Single consumer of the findings queue: checkpoint first, then aggregate (no lock needed)."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

from auditor.aggregate.aggregator import FindingAggregator
from auditor.models import Finding

Persist = Callable[[list[Finding]], Awaitable[None]]


class FindingsConsumer:
    """Read lists of findings from a queue until a ``None`` sentinel.

    Only this coroutine mutates the aggregator, and the event loop is single-threaded, so the
    aggregator needs no lock.

    Args:
        aggregator: Aggregator to feed.
        persist: Coroutine saving raw findings before they are aggregated (checkpoint).
    """

    def __init__(self, aggregator: FindingAggregator, persist: Persist | None = None) -> None:
        """Store the aggregator and the persistence hook."""
        self.aggregator = aggregator
        self.persist = persist
        self.received = 0

    async def run(self, queue: asyncio.Queue[list[Finding] | None]) -> None:
        """Consume the queue until the ``None`` sentinel."""
        while True:
            batch = await queue.get()
            try:
                if batch is None:
                    return
                if self.persist is not None:
                    await self.persist(batch)
                self.aggregator.add_many(batch)
                self.received += len(batch)
            finally:
                queue.task_done()
