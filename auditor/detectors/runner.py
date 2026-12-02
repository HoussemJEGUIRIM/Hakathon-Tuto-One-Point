"""Run the static detectors on every core: batches of files sent to a process pool."""

from __future__ import annotations

import asyncio
import os
import time
from collections.abc import AsyncIterable, AsyncIterator, Iterable
from concurrent.futures import Executor, ProcessPoolExecutor, ThreadPoolExecutor

from auditor.detectors import registry
from auditor.detectors.base import FileScanResult, RepoScanResult, split_by_confidence
from auditor.explore.models import RepoInventory, SourceFile
from auditor.models import Finding


def analyze_file(file: SourceFile) -> FileScanResult:
    """Run every applicable detector on one file; a failing detector is recorded, not raised."""
    start = time.perf_counter()
    findings: list[Finding] = []
    errors: list[str] = []
    for detector in registry.file_detectors():
        try:
            if detector.applies_to(file):
                findings.extend(detector.detect(file))
        except Exception as exc:  # noqa: BLE001 - one broken rule must not stop the audit
            errors.append(f"{detector.rule_id}: {type(exc).__name__}: {exc}")
    confident, hints = split_by_confidence(findings)
    return FileScanResult(path=file.path, findings=confident, hints=hints, errors=errors,
                          duration_s=time.perf_counter() - start)


def analyze_batch(files: list[SourceFile]) -> list[FileScanResult]:
    """Analyse a batch of files. Module-level so that worker processes can import and run it."""
    return [analyze_file(file) for file in files]


def default_workers() -> int:
    """Return the number of worker processes: every core but one, left to the event loop and the LLM."""
    return max(1, (os.cpu_count() or 2) - 1)


async def _aiter(files: AsyncIterable[SourceFile] | Iterable[SourceFile]) -> AsyncIterator[SourceFile]:
    """Iterate over a sync or async iterable of files."""
    if isinstance(files, AsyncIterable):
        async for file in files:
            yield file
    else:
        for file in files:
            yield file


class StaticAnalysisRunner:
    """Run the file detectors in parallel and the repository detectors in the calling process.

    Files are grouped in batches (at most ``batch_max_files`` files or ``batch_max_bytes`` of content)
    to amortise the cost of sending them to another process.

    Args:
        use_processes: Use a process pool (real CPU parallelism); ``False`` uses threads, handy
            for debugging.
        max_workers: Pool size; defaults to :func:`default_workers`.
        batch_max_files: Maximum files per batch.
        batch_max_bytes: Maximum content bytes per batch.
    """

    def __init__(self, *, use_processes: bool = True, max_workers: int | None = None,
                 batch_max_files: int = 25, batch_max_bytes: int = 2_000_000) -> None:
        """Store the settings; the pool is created on first use."""
        self.use_processes = use_processes
        self.max_workers = max_workers or default_workers()
        self.batch_max_files = batch_max_files
        self.batch_max_bytes = batch_max_bytes
        self._executor: Executor | None = None

    def __enter__(self) -> StaticAnalysisRunner:
        """Return the runner itself."""
        return self

    def __exit__(self, *exc_info: object) -> None:
        """Shut the pool down."""
        self.shutdown()

    def _pool(self) -> Executor:
        """Return the pool, creating it once (starting processes is slow, especially on Windows)."""
        if self._executor is None:
            pool_class = ProcessPoolExecutor if self.use_processes else ThreadPoolExecutor
            self._executor = pool_class(max_workers=self.max_workers)
        return self._executor

    def shutdown(self) -> None:
        """Stop the worker pool, cancelling batches that have not started."""
        if self._executor is not None:
            self._executor.shutdown(wait=True, cancel_futures=True)
            self._executor = None

    async def run(
        self, files: AsyncIterable[SourceFile] | Iterable[SourceFile]
    ) -> AsyncIterator[FileScanResult]:
        """Analyse files as they arrive and yield results as batches complete.

        Files without readable content get an empty result immediately, so that consumers can
        track every file.

        Args:
            files: Files to analyse, typically :meth:`RepoExplorer.iter_files`.

        Yields:
            One :class:`FileScanResult` per input file, in completion order.
        """
        pending: set[asyncio.Task[list[FileScanResult]]] = set()
        batch: list[SourceFile] = []
        batch_bytes = 0
        try:
            async for file in _aiter(files):
                if not file.content:
                    yield FileScanResult(path=file.path)
                    continue
                batch.append(file)
                batch_bytes += len(file.content)
                if len(batch) >= self.batch_max_files or batch_bytes >= self.batch_max_bytes:
                    pending.add(asyncio.create_task(self._analyze(batch)))
                    batch, batch_bytes = [], 0
                for task in [t for t in pending if t.done()]:
                    pending.discard(task)
                    for result in task.result():
                        yield result
            if batch:
                pending.add(asyncio.create_task(self._analyze(batch)))
            for next_done in asyncio.as_completed(pending):
                for result in await next_done:
                    yield result
        finally:
            for task in pending:
                task.cancel()

    async def _analyze(self, batch: list[SourceFile]) -> list[FileScanResult]:
        """Send one batch to the pool; a pool failure becomes an error on each file of the batch."""
        loop = asyncio.get_running_loop()
        try:
            return await loop.run_in_executor(self._pool(), analyze_batch, batch)
        except Exception as exc:  # noqa: BLE001 - e.g. BrokenProcessPool: report, do not crash
            message = f"analyse statique impossible : {type(exc).__name__}: {exc}"
            return [FileScanResult(path=file.path, errors=[message]) for file in batch]

    def run_repo_level(self, inventory: RepoInventory) -> RepoScanResult:
        """Run the repository-level detectors (cheap: metadata and manifests only).

        Args:
            inventory: Explored repository.

        Returns:
            Findings, hints and detector errors.
        """
        findings: list[Finding] = []
        errors: list[str] = []
        for detector in registry.repo_detectors():
            try:
                findings.extend(detector.detect(inventory))
            except Exception as exc:  # noqa: BLE001 - one broken rule must not stop the audit
                errors.append(f"{detector.name}: {type(exc).__name__}: {exc}")
        confident, hints = split_by_confidence(findings)
        return RepoScanResult(findings=confident, hints=hints, errors=errors)
