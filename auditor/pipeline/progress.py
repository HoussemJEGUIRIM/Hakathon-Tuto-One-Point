"""Progress counters and a periodic one-line status printer."""

from __future__ import annotations

import asyncio
import time
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import TextIO


class ProgressTracker:
    """Counters updated by the pipeline and rendered as one status line.

    Args:
        clock: Monotonic clock, injectable for tests.
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        """Start the counters at zero."""
        self.counters: Counter[str] = Counter()
        self._clock = clock
        self._llm_started: float | None = None

    def incr(self, name: str, amount: int = 1) -> None:
        """Increase a counter."""
        self.counters[name] += amount

    def llm_started(self) -> None:
        """Mark the start of the LLM stage, for the throughput estimate."""
        if self._llm_started is None:
            self._llm_started = self._clock()

    def estimate_end(self, done: int, remaining: int, now: datetime) -> datetime | None:
        """Estimate when the LLM stage ends from its throughput so far."""
        if self._llm_started is None or done == 0:
            return None
        elapsed = self._clock() - self._llm_started
        return now + timedelta(seconds=elapsed / done * remaining)

    async def run_printer(
        self, render: Callable[[], str], interval_s: float, out: TextIO | None, log_path: Path | None = None
    ) -> None:
        """Print ``render()`` every ``interval_s`` seconds, and append it to ``log_path``.

        Runs until cancelled.
        """
        while True:
            await asyncio.sleep(interval_s)
            line = f"[{datetime.now():%H:%M:%S}] {render()}"
            if out is not None:
                print(line, file=out, flush=True)
            if log_path is not None:
                await asyncio.to_thread(_append_line, log_path, line)


def _append_line(path: Path, line: str) -> None:
    """Append one line to a log file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(line + "\n")
