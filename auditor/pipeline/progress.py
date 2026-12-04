"""Progress counters and a periodic one-line status printer."""

from __future__ import annotations

import asyncio
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, TextIO


@dataclass(frozen=True)
class ProgressSnapshot:
    """State of every stage at one instant, for the progress line and the web interface.

    Attributes:
        files_read: Files read by the explorer.
        files_total: Files found by the walk.
        static_done: Files analysed statically.
        llm_enabled: Whether the LLM stage runs.
        llm_done: LLM work items completed.
        llm_scheduled: LLM work items scheduled so far.
        llm_queued: LLM work items waiting in the queue.
        llm_failures: Failed LLM calls.
        by_provider: Completed items per provider.
        raw_findings: Findings collected before deduplication.
        eta: Estimated end of the LLM stage.
        deadline: Deadline of the run.
    """

    files_read: int = 0
    files_total: int = 0
    static_done: int = 0
    llm_enabled: bool = False
    llm_done: int = 0
    llm_scheduled: int = 0
    llm_queued: int = 0
    llm_failures: int = 0
    by_provider: dict[str, int] = field(default_factory=dict)
    raw_findings: int = 0
    eta: datetime | None = None
    deadline: datetime | None = None

    def line(self) -> str:
        """Render the one-line status of every stage."""
        parts = [
            f"fichiers {self.files_read}/{self.files_total}",
            f"statique {self.static_done}/{self.files_total}",
        ]
        if self.llm_enabled:
            providers = ", ".join(f"{name} {count}" for name, count in self.by_provider.items())
            parts.append(f"LLM {self.llm_done}/{self.llm_scheduled} "
                         f"({providers or 'aucun'}, échecs {self.llm_failures})")
            if self.eta:
                parts.append(f"fin estimée {self.eta:%H:%M}")
        parts.append(f"constats bruts {self.raw_findings}")
        if self.deadline:
            parts.append(f"échéance {self.deadline:%H:%M}")
        return " · ".join(parts)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-friendly dict (datetimes as ISO strings)."""
        data = {name: getattr(self, name) for name in self.__dataclass_fields__}
        data["by_provider"] = dict(self.by_provider)
        for key in ("eta", "deadline"):
            data[key] = data[key].astimezone().isoformat(timespec="seconds") if data[key] else None
        return data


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
