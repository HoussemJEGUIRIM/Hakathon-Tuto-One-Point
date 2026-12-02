"""LLM workers: coroutines consuming the shared queue, one group per provider, with fallback."""

from __future__ import annotations

import asyncio
import logging
import time
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from auditor.agents.base import AgentResult, AxisAgent, WorkItem
from auditor.agents.scheduler import WorkScheduler
from auditor.llm.client import LLMAuthError, LLMError
from auditor.llm.pool import ProviderPool, ProviderSlot
from auditor.models import Axis, Finding

logger = logging.getLogger(__name__)

OnDone = Callable[[WorkItem, AgentResult], Awaitable[None]]


@dataclass
class WorkerStats:
    """Counters of the LLM stage.

    Attributes:
        calls: LLM calls made (JSON reminders included).
        failures: Failed calls (network, timeout, server).
        parse_failures: Items whose answers were never valid JSON.
        done_by_axis: Completed items per axis.
        by_provider: Completed items per provider.
        failed: Items given up, with the reason.
        latencies: Latency of every completed item.
    """

    calls: int = 0
    failures: int = 0
    parse_failures: int = 0
    done_by_axis: Counter[Axis] = field(default_factory=Counter)
    by_provider: Counter[str] = field(default_factory=Counter)
    failed: list[tuple[WorkItem, str]] = field(default_factory=list)
    latencies: list[float] = field(default_factory=list)


class LLMWorkerPool:
    """Run ``max_concurrency`` workers per provider on the scheduler's queue.

    Only providers returned by :meth:`ProviderPool.active` take work: the local fallback stays idle
    while the primary provider is healthy and takes over as soon as its circuit opens.

    Args:
        pool: Providers.
        scheduler: Source of work items.
        agents: Agent per axis.
        out_queue: Queue receiving lists of findings.
        on_done: Coroutine called after each completed item (checkpoint).
        max_attempts: Failed attempts before an item is given up.
        idle_poll_s: Sleep of an idle worker before checking again.
        give_up_after_s: Time without any available provider after which queued items are given up.
    """

    def __init__(
        self,
        pool: ProviderPool,
        scheduler: WorkScheduler,
        agents: dict[Axis, AxisAgent],
        out_queue: asyncio.Queue[list[Finding] | None],
        *,
        on_done: OnDone | None = None,
        max_attempts: int = 3,
        idle_poll_s: float = 1.0,
        give_up_after_s: float = 600.0,
    ) -> None:
        """Store the collaborators; call :meth:`start` to launch the workers."""
        self.pool = pool
        self.scheduler = scheduler
        self.agents = agents
        self.out_queue = out_queue
        self.on_done = on_done
        self.max_attempts = max_attempts
        self.idle_poll_s = idle_poll_s
        self.give_up_after_s = give_up_after_s
        self.stats = WorkerStats()
        self._tasks: list[asyncio.Task[None]] = []
        self._no_provider_since: float | None = None

    def start(self) -> list[asyncio.Task[None]]:
        """Launch the workers and return their tasks."""
        for slot in self.pool.slots:
            for index in range(slot.max_concurrency):
                name = f"llm-{slot.name}-{index}"
                self._tasks.append(asyncio.create_task(self._worker(slot), name=name))
        logger.info("workers LLM lancés : %s",
                    ", ".join(f"{s.name}×{s.max_concurrency}" for s in self.pool.slots))
        return self._tasks

    async def stop(self) -> None:
        """Cancel every worker and wait for them to finish."""
        logger.info("arrêt des workers LLM : %d appel(s), %d échec(s), %d abandon(s), par provider %s",
                    self.stats.calls, self.stats.failures, len(self.stats.failed),
                    dict(self.stats.by_provider) or "aucun")
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()

    def _is_active(self, slot: ProviderSlot) -> bool:
        """Return whether ``slot`` belongs to the providers currently allowed to work."""
        return any(active is slot for active in self.pool.active())

    async def _worker(self, slot: ProviderSlot) -> None:
        """Consume work items while the provider is active; sleep otherwise."""
        while True:
            if not self._is_active(slot):
                self._give_up_if_stranded()
                await asyncio.sleep(self.idle_poll_s)
                continue
            self._no_provider_since = None
            _, _, item = await self.scheduler.queue.get()
            logger.debug("%s prend %s (%s), %d restant(s) en file",
                         slot.name, item.chunk.id, item.axis.value, self.scheduler.queue.qsize())
            try:
                await self._process(slot, item)
            finally:
                self.scheduler.queue.task_done()

    async def _process(self, slot: ProviderSlot, item: WorkItem) -> None:
        """Analyse one item with ``slot``; requeue it or give it up on failure."""
        if not slot.breaker.allow():
            self.scheduler.requeue(item, count_attempt=False)
            await asyncio.sleep(min(5.0, max(self.idle_poll_s, slot.breaker.remaining_cooldown())))
            return
        if not self.scheduler.budget.try_take():
            self.scheduler.record_skipped(item, "budget d'appels LLM atteint")
            return
        agent = self.agents[item.axis]
        try:
            result = await agent.analyze(slot.client, item)
        except LLMAuthError as exc:
            slot.breaker.trip()
            self.scheduler.budget.refund()
            logger.error("%s — provider écarté", exc)
            self.scheduler.requeue(item, count_attempt=False)
            return
        except LLMError as exc:
            slot.breaker.record_failure()
            self.scheduler.budget.refund()
            self.stats.failures += 1
            logger.warning("%s (tentative %d)", exc, item.attempts + 1)
            if item.attempts + 1 >= self.max_attempts:
                self._fail(item, f"échec après {self.max_attempts} tentatives : {exc.message}")
            else:
                self.scheduler.requeue(item)
            return

        slot.breaker.record_success()
        if result.calls > 1:
            self.scheduler.budget.try_take(result.calls - 1)  # the JSON reminder also counts
        self.stats.calls += result.calls
        self.stats.done_by_axis[item.axis] += 1
        self.stats.by_provider[slot.name] += 1
        self.stats.latencies.append(result.latency_s)
        if not result.parse_ok:
            self.stats.parse_failures += 1
        if result.findings:
            await self.out_queue.put(result.findings)
        if self.on_done is not None:
            await self.on_done(item, result)

    def _fail(self, item: WorkItem, reason: str) -> None:
        """Give an item up."""
        logger.error("%s (%s) abandonné : %s", item.chunk.id, item.axis.value, reason)
        self.stats.failed.append((item, reason))
        self.scheduler.record_skipped(item, reason)

    def _give_up_if_stranded(self) -> None:
        """Give up every queued item when no provider has been available for too long."""
        if self.pool.active():
            return
        now = time.monotonic()
        if self._no_provider_since is None:
            self._no_provider_since = now
            logger.warning(
                "aucun provider LLM disponible : les morceaux en file seront abandonnés dans %.0f s "
                "si aucun ne revient",
                self.give_up_after_s,
            )
            return
        if now - self._no_provider_since < self.give_up_after_s:
            return
        while not self.scheduler.queue.empty():
            _, _, item = self.scheduler.queue.get_nowait()
            self._fail(item, "aucun provider LLM disponible")
            self.scheduler.queue.task_done()
