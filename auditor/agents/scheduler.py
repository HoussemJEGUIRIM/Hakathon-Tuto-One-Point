"""Work scheduling: chunks to prioritised work items, call budget, skipped items."""

from __future__ import annotations

import asyncio
import itertools
import logging
import re
from collections import Counter
from collections.abc import Iterable

from auditor.agents.base import AxisAgent, WorkItem
from auditor.explore.chunker import Chunker
from auditor.explore.models import Chunk, FileKind, SourceFile
from auditor.models import Axis, Finding, Severity

logger = logging.getLogger(__name__)

_ENTRY_POINT_RE =re.compile(
    r"(?i)(^|/)(index\.(html?|php|jsx?|tsx?)|app\.\w+|server\.\w+|main\.\w+)$|(^|/)(routes|api|controllers)/"
)
_LOW_VALUE_RE = re.compile(r"(?i)(^|/)(tests?|__tests__|spec|docs?|examples?|fixtures?)/")
_PRIMARY_KIND = {
    Axis.ACCESSIBILITY: FileKind.MARKUP,
    Axis.SECURITY: FileKind.SCRIPT,
    Axis.GREEN_IT: FileKind.SCRIPT,
}

QueueEntry = tuple[int, int, WorkItem]


class LLMBudget:
    """Upper bound on the number of LLM calls of a run.

    Args:
        max_calls: Maximum calls; 0 disables the LLM entirely.
    """

    def __init__(self, max_calls: int) -> None:
        """Start with no call used."""
        self.max_calls = max_calls
        self.used = 0

    @property
    def remaining(self) -> int:
        """Calls still available."""
        return max(0, self.max_calls - self.used)

    def try_take(self, calls: int = 1) -> bool:
        """Reserve ``calls`` calls; return ``False`` when the budget is exhausted."""
        if self.used + calls > self.max_calls:
            return False
        self.used += calls
        return True

    def refund(self, calls: int = 1) -> None:
        """Give back calls that were reserved but not usefully spent."""
        self.used = max(0, self.used - calls)


def priority_of(axis: Axis, chunk: Chunk, hints: Iterable[Finding]) -> int:
    """Return the priority of a work item (lower is more urgent).

    Chunks with serious static hints come first, then entry points and the axis' main file kind;
    tests, docs and examples come last.
    """
    score = 100
    if any(h.severity in (Severity.CRITICAL, Severity.MAJOR) for h in hints):
        score -= 50
    if _ENTRY_POINT_RE.search(chunk.path):
        score -= 20
    if chunk.kind is _PRIMARY_KIND[axis]:
        score -= 10
    if _LOW_VALUE_RE.search(chunk.path):
        score += 30
    return score


class WorkScheduler:
    """Turn analysed files into prioritised work items on a shared queue.

    Args:
        agents: Agent per axis; only these axes are scheduled.
        chunker: Chunker splitting files.
        budget: LLM call budget, consumed by the workers.
        skip_ids: Identifiers of items already completed (resume).
    """

    def __init__(
        self,
        agents: dict[Axis, AxisAgent],
        chunker: Chunker | None = None,
        budget: LLMBudget | None = None,
        skip_ids: Iterable[str] = (),
    ) -> None:
        """Create an empty priority queue."""
        self.agents = agents
        self.chunker = chunker or Chunker()
        self.budget = budget or LLMBudget(400)
        self.skip_ids = set(skip_ids)
        self.queue: asyncio.PriorityQueue[QueueEntry] = asyncio.PriorityQueue()
        self.closed = False
        self.scheduled: Counter[Axis] = Counter()
        self.resumed: Counter[Axis] = Counter()
        self.skipped: list[tuple[WorkItem, str]] = []
        self._seq = itertools.count()

    def submit(self, file: SourceFile, hints: Iterable[Finding] = ()) -> int:
        """Schedule every relevant (chunk, axis) pair of a file.

        Args:
            file: Analysed file with its content.
            hints: Static hints of the file, attached to the chunks that contain them.

        Returns:
            The number of items queued.

        Raises:
            RuntimeError: The scheduler is closed.
        """
        if self.closed:
            raise RuntimeError("le planificateur est fermé")
        hints = list(hints)
        queued = 0
        for chunk in self.chunker.split(file):
            for axis, agent in self.agents.items():
                if not agent.is_relevant(chunk):
                    continue
                chunk_hints = [
                    h
                    for h in hints
                    if h.axis is axis
                    and h.location.line is not None
                    and chunk.start_line <= h.location.line <= chunk.end_line
                ]
                item = WorkItem(
                    id=WorkItem.make_id(chunk, axis, file.sha1 or ""),
                    priority=priority_of(axis, chunk, chunk_hints),
                    axis=axis,
                    chunk=chunk,
                    file_sha1=file.sha1 or "",
                    hints=chunk_hints,
                )
                if item.id in self.skip_ids:
                    self.resumed[axis] += 1
                    continue
                self._put(item)
                self.scheduled[axis] += 1
                queued += 1
        logger.debug("%s : %d morceau(x) planifié(s) pour le LLM (file : %d)",
                     file.path, queued, self.queue.qsize())
        return queued

    def requeue(self, item: WorkItem, *, count_attempt: bool = True) -> None:
        """Put an item back on the queue, counting a failed attempt unless told otherwise."""
        if count_attempt:
            item = item.model_copy(update={"attempts": item.attempts + 1})
            logger.debug("%s (%s) remis en file, tentative %d", item.chunk.id, item.axis.value, item.attempts)
        self._put(item)

    def record_skipped(self, item: WorkItem, reason: str) -> None:
        """Record an item that will not be analysed (budget, repeated failures, no provider)."""
        if not self.skipped or self.skipped[-1][1] != reason:
            logger.warning("morceaux non analysés par le LLM : %s", reason)
        logger.debug("%s (%s) non analysé : %s", item.chunk.id, item.axis.value, reason)
        self.skipped.append((item, reason))

    def close(self) -> None:
        """Refuse further submissions (the queue may still hold items)."""
        logger.info("planification terminée : %s, %d repris d'un checkpoint",
                    {axis.value: count for axis, count in self.scheduled.items()} or "rien",
                    sum(self.resumed.values()))
        self.closed = True

    def pending_items(self) -> list[WorkItem]:
        """Return the items still queued, without removing them."""
        return [entry[2] for entry in list(self.queue._queue)]  # noqa: SLF001 - read-only snapshot

    async def join(self) -> None:
        """Wait until every queued item has been processed."""
        await self.queue.join()

    def _put(self, item: WorkItem) -> None:
        """Queue an item; the sequence number breaks ties without comparing items."""
        self.queue.put_nowait((item.priority, next(self._seq), item))
