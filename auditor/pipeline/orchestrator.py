"""The audit pipeline: every stage runs concurrently, connected by queues, under a deadline."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import subprocess
from collections import Counter
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from datetime import datetime, time
from pathlib import Path
from typing import Any, TextIO

from auditor.agents import LLMBudget, LLMWorkerPool, WorkScheduler, default_agents
from auditor.agents.base import AgentResult, WorkItem
from auditor.aggregate import FindingAggregator, FindingsConsumer
from auditor.detectors import ExternalToolRunner, StaticAnalysisRunner
from auditor.explore import Chunker, RepoExplorer, RepoInventory, SourceFile
from auditor.explore.explorer import WalkResult
from auditor.llm.pool import ProviderPool
from auditor.models import Axis, Finding
from auditor.pipeline.checkpoint import CheckpointState, CheckpointStore
from auditor.pipeline.deadline import resolve_deadline, to_loop_time
from auditor.pipeline.progress import ProgressSnapshot, ProgressTracker
from auditor.report import AuditReport, Coverage, ReportWriter, RunMetadata, git_commit_reports

logger = logging.getLogger(__name__)

FindingsQueue = asyncio.Queue[list[Finding] | None]


@dataclass
class RunOptions:
    """Options of one audit run.

    Attributes:
        axes: Axes to audit.
        use_llm: Run the LLM stage.
        deadline: Time of day or datetime at which the analysis stops.
        max_llm_calls: LLM call budget.
        resume: Reuse the checkpoint of a previous run.
        use_processes: Static analysis in processes (``False``: threads).
        report_every_s: Interval between partial reports.
        progress_every_s: Interval between progress lines.
        out_dir: Report directory; defaults to ``reports/<repo name>``.
        git_commit: Commit the report directory at the end (never pushes).
    """

    axes: list[Axis] = field(default_factory=lambda: list(Axis))
    use_llm: bool = True
    deadline: time | datetime | None = None
    max_llm_calls: int = 400
    resume: bool = False
    use_processes: bool = True
    report_every_s: float = 300.0
    progress_every_s: float = 10.0
    out_dir: Path | None = None
    git_commit: bool = False


@dataclass
class AuditOutcome:
    """Result of a run.

    Attributes:
        report_paths: Written report files.
        partial: Whether the analysis was interrupted.
        reason: Why it was interrupted.
        report: The final report data.
        commit_status: Outcome of ``--git-commit``, if requested.
    """

    report_paths: list[Path]
    partial: bool
    reason: str
    report: AuditReport
    commit_status: str = ""


@dataclass
class _RunState:
    """Mutable state shared by the stages of one run."""

    started_at: datetime
    repo_path: Path
    walk: WalkResult | None = None
    files: list[SourceFile] = field(default_factory=list)
    static_done: int = 0
    errors: list[str] = field(default_factory=list)
    external_tools: list[str] = field(default_factory=list)
    llm_enabled: bool = False
    llm_note: str = ""


class AuditPipeline:
    """Explore, analyse statically, ask the LLM and aggregate, all at the same time.

    Args:
        options: Run options.
        pool: LLM providers; ``None`` runs a static-only audit.
        explorer: Repository explorer.
        chunker: Chunker for LLM work items.
        external: External tools runner.
        out: Stream for progress lines; ``None`` to stay silent.
        clock: Wall clock, injectable for tests.
        on_progress: Called with a :class:`ProgressSnapshot` at every progress tick (web interface).
    """

    def __init__(
        self,
        options: RunOptions,
        *,
        pool: ProviderPool | None = None,
        explorer: RepoExplorer | None = None,
        chunker: Chunker | None = None,
        external: ExternalToolRunner | None = None,
        out: TextIO | None = None,
        clock: Callable[[], datetime] = datetime.now,
        on_progress: Callable[[ProgressSnapshot], None] | None = None,
    ) -> None:
        """Store the collaborators."""
        self.options = options
        self.pool = pool
        self.explorer = explorer or RepoExplorer()
        self.chunker = chunker or Chunker()
        self.external = external or ExternalToolRunner()
        self.out = out
        self.clock = clock
        self.on_progress = on_progress

    # ------------------------------------------------------------------ run

    async def run(self, repo: str | Path) -> AuditOutcome:
        """Audit a repository and write the report.

        Args:
            repo: Repository directory.

        Returns:
            The outcome; the report is written even when the deadline interrupts the analysis.

        Raises:
            ExploreError: The repository cannot be explored.
            ValueError: The deadline is already past.
        """
        now = self.clock()
        deadline = resolve_deadline(self.options.deadline, now)
        repo_path = Path(repo).resolve()
        out_dir = self.options.out_dir or Path("reports") / repo_path.name
        state = _RunState(started_at=now, repo_path=repo_path)
        logger.info(
            "audit de %s → %s (axes %s, LLM %s, budget %d appels, échéance %s, reprise %s)",
            repo_path, out_dir, ",".join(a.value for a in self.options.axes),
            "oui" if self.options.use_llm else "non", self.options.max_llm_calls,
            f"{deadline:%H:%M}" if deadline else "aucune", "oui" if self.options.resume else "non",
        )

        checkpoint = CheckpointStore(out_dir / ".checkpoint")
        previous = checkpoint.load() if self.options.resume else CheckpointState()
        if self.options.resume:
            logger.info("reprise : %d constat(s) et %d morceau(x) déjà faits",
                        len(previous.findings), len(previous.done_items))
        else:
            checkpoint.clear()
        aggregator = FindingAggregator()
        aggregator.add_many(previous.findings)

        findings_q: FindingsQueue = asyncio.Queue()

        async def persist(batch: list[Finding]) -> None:
            """Checkpoint raw findings before aggregating them."""
            await asyncio.to_thread(checkpoint.append_findings, batch)

        consumer = FindingsConsumer(aggregator, persist=persist)
        writer = ReportWriter(out_dir)
        progress = ProgressTracker()
        agents = default_agents(self.options.axes)
        scheduler = WorkScheduler(
            agents, self.chunker, LLMBudget(self.options.max_llm_calls), skip_ids=previous.done_items
        )
        workers = await self._prepare_llm(state, scheduler, agents, findings_q, checkpoint)

        consumer_task = asyncio.create_task(consumer.run(findings_q), name="aggregator")
        background = [
            asyncio.create_task(
                self._report_ticker(writer, aggregator, scheduler, workers, state), name="report-ticker"
            ),
        ]
        if self.out is not None or self.options.progress_every_s:
            render = self._progress_renderer(state, scheduler, workers, aggregator, progress, deadline)
            background.append(
                asyncio.create_task(
                    progress.run_printer(
                        render, self.options.progress_every_s, self.out, out_dir / "run.log"
                    ),
                    name="progress",
                )
            )

        partial_reason = ""
        try:
            limit = (
                asyncio.timeout_at(to_loop_time(deadline, self.clock(), asyncio.get_running_loop().time()))
                if deadline
                else contextlib.nullcontext()
            )
            async with limit:
                await self._analysis(state, scheduler, workers, findings_q, progress)
        except TimeoutError:
            partial_reason = "échéance atteinte"
            logger.warning("échéance atteinte : %d morceau(x) non analysé(s), rapport partiel",
                           scheduler.queue.qsize())
        except asyncio.CancelledError:
            # Ctrl+C: write what we have synchronously (no await is safe here), then propagate.
            logger.warning("interruption : écriture du rapport partiel")
            self._drain_now(findings_q, aggregator)
            report = self._build_report(aggregator, scheduler, workers, state, "interruption (Ctrl+C)")
            paths = writer.write_sync(report)
            logger.warning("rapport partiel écrit : %s (relancer avec --resume)", paths[0])
            raise
        except Exception:
            logger.exception("échec de l'analyse")
            raise
        finally:
            for task in background:
                task.cancel()
            await asyncio.gather(*background, return_exceptions=True)

        await findings_q.put(None)
        try:
            await asyncio.wait_for(consumer_task, timeout=60)
        except TimeoutError:
            consumer_task.cancel()
            self._drain_now(findings_q, aggregator)

        report = self._build_report(aggregator, scheduler, workers, state, partial_reason)
        paths = await writer.write(report)
        logger.info("rapport %s écrit : %s — %d constat(s) retenu(s), %d en annexe, %.0f s",
                    "partiel" if partial_reason else "final", ", ".join(map(str, paths)),
                    len(report.findings.reported), len(report.findings.low_confidence),
                    report.meta.duration_s)
        commit_status = ""
        if self.options.git_commit:
            commit_status = await asyncio.to_thread(git_commit_reports, out_dir, f"audit: {repo_path.name}")
            logger.info("git : %s", commit_status)
        return AuditOutcome(
            report_paths=paths,
            partial=bool(partial_reason),
            reason=partial_reason,
            report=report,
            commit_status=commit_status,
        )

    # ------------------------------------------------------------------ stages

    async def _prepare_llm(
        self,
        state: _RunState,
        scheduler: WorkScheduler,
        agents: dict,
        findings_q: FindingsQueue,
        checkpoint: CheckpointStore,
    ) -> LLMWorkerPool | None:
        """Check the providers and build the workers; fall back to a static-only audit if none answers."""
        if not self.options.use_llm or self.pool is None or not self.pool.slots:
            state.llm_note = "LLM désactivé"
            logger.info("LLM désactivé : analyse statique seule")
            return None
        if self.options.max_llm_calls <= 0:
            state.llm_note = "budget LLM nul"
            logger.info("budget LLM nul : analyse statique seule")
            return None
        statuses = await self.pool.startup_check()
        for status in statuses:
            if not status.ok:
                state.errors.append(f"provider {status.provider} indisponible : {status.detail}")
        if not any(status.ok for status in statuses):
            state.llm_note = "aucun provider LLM disponible"
            logger.error("aucun provider LLM ne répond : l'audit continue en analyse statique seule")
            return None
        state.llm_enabled = True

        async def on_done(item: WorkItem, result: AgentResult) -> None:
            """Checkpoint a completed item."""
            await asyncio.to_thread(checkpoint.mark_done, item.id)

        return LLMWorkerPool(self.pool, scheduler, agents, findings_q, on_done=on_done)

    async def _analysis(
        self,
        state: _RunState,
        scheduler: WorkScheduler,
        workers: LLMWorkerPool | None,
        findings_q: FindingsQueue,
        progress: ProgressTracker,
    ) -> None:
        """Stream files through static analysis into the LLM queue, then wait for the LLM to finish."""
        walk = await self.explorer.walk(state.repo_path)
        state.walk = walk
        logger.info("exploration : %d fichier(s), dossiers ignorés : %s", len(walk.entries),
                    ", ".join(d.path for d in walk.skipped_dirs) or "aucun")
        by_path: dict[str, SourceFile] = {}

        async def tee() -> AsyncIterator[SourceFile]:
            """Keep every file for the inventory while streaming it to the static analysis."""
            async for file in self.explorer.iter_files(walk):
                state.files.append(file)
                by_path[file.path] = file
                progress.incr("files")
                if file.error:
                    logger.warning("%s : lecture impossible (%s)", file.path, file.error)
                else:
                    logger.debug("%s : lu (%s, %d octets)", file.path, file.kind.value, file.size_bytes)
                yield file

        external_task = asyncio.create_task(self.external.run(walk.root), name="external-tools")
        if workers is not None:
            workers.start()
            progress.llm_started()
        try:
            with StaticAnalysisRunner(use_processes=self.options.use_processes) as runner:
                async for result in runner.run(tee()):
                    state.static_done += 1
                    state.errors += [f"{result.path} : {error}" for error in result.errors]
                    for error in result.errors:
                        logger.error("%s : détecteur en échec — %s", result.path, error)
                    logger.debug("%s : statique %d constat(s), %d indice(s)",
                                 result.path, len(result.findings), len(result.hints))
                    if result.findings or result.hints:
                        await findings_q.put(result.findings + result.hints)
                    file = by_path.get(result.path)
                    if workers is not None and file is not None and file.content:
                        scheduler.submit(file, result.hints)
                state.files.sort(key=lambda f: f.path)
                inventory = RepoInventory(
                    root=str(walk.root),
                    files=state.files,
                    manifests=self.explorer.parse_manifests(state.files),
                    skipped_dirs=walk.skipped_dirs,
                )
                repo_result = runner.run_repo_level(inventory)
                state.errors += repo_result.errors
                for error in repo_result.errors:
                    logger.error("détecteur de dépôt en échec — %s", error)
                if repo_result.findings or repo_result.hints:
                    await findings_q.put(repo_result.findings + repo_result.hints)
            logger.info("analyse statique terminée : %d fichier(s)", state.static_done)
            external = await external_task
            state.external_tools = self.external.available()
            state.errors += self.external.errors
            for error in self.external.errors:
                logger.warning("outil externe : %s", error)
            logger.info("outils externes : %s, %d constat(s)",
                        ", ".join(state.external_tools) or "aucun installé", len(external))
            if external:
                await findings_q.put(external)
            scheduler.close()
            if workers is not None:
                logger.info("attente de la fin du LLM : %d morceau(x) en file", scheduler.queue.qsize())
                await scheduler.join()
                logger.info("LLM terminé")
        finally:
            if not external_task.done():
                external_task.cancel()
            if workers is not None:
                await workers.stop()

    async def _report_ticker(
        self,
        writer: ReportWriter,
        aggregator: FindingAggregator,
        scheduler: WorkScheduler,
        workers: LLMWorkerPool | None,
        state: _RunState,
    ) -> None:
        """Rewrite a partial report periodically, so that something is always ready to commit."""
        while True:
            await asyncio.sleep(self.options.report_every_s)
            report = self._build_report(aggregator, scheduler, workers, state, "analyse en cours")
            try:
                await writer.write(report)
                logger.info("rapport intermédiaire écrit (%d constat(s))", len(report.findings.reported))
            except OSError as exc:
                logger.warning("rapport partiel non écrit : %s", exc)

    # ------------------------------------------------------------------ report

    @staticmethod
    def _drain_now(findings_q: FindingsQueue, aggregator: FindingAggregator) -> None:
        """Move findings still queued into the aggregator, without awaiting."""
        while not findings_q.empty():
            batch = findings_q.get_nowait()
            if batch:
                aggregator.add_many(batch)

    def _build_report(
        self,
        aggregator: FindingAggregator,
        scheduler: WorkScheduler,
        workers: LLMWorkerPool | None,
        state: _RunState,
        partial_reason: str,
    ) -> AuditReport:
        """Assemble the report from the current state (works mid-run for partial reports)."""
        analysed: Counter[str] = Counter({axis.value: count for axis, count in scheduler.resumed.items()})
        if workers is not None:
            analysed.update({axis.value: count for axis, count in workers.stats.done_by_axis.items()})
        not_done = [(item, reason) for item, reason in scheduler.skipped]
        if partial_reason and state.llm_enabled:
            not_done += [(item, partial_reason) for item in scheduler.pending_items()]
        skipped: Counter[str] = Counter(item.axis.value for item, _ in not_done)
        providers = sorted(workers.stats.by_provider) if workers is not None else []
        model = (
            next((slot.config.model for slot in self.pool.slots if slot.name in providers), "")
            if self.pool is not None and providers
            else ""
        )
        meta = RunMetadata(
            repo_name=state.repo_path.name,
            repo_path=str(state.repo_path),
            repo_commit=_git_head(state.repo_path),
            started_at=state.started_at,
            finished_at=self.clock(),
            providers_used=providers,
            model=model,
            llm_calls=workers.stats.calls if workers is not None else 0,
            llm_failures=workers.stats.failures if workers is not None else 0,
            partial=bool(partial_reason),
            partial_reason=partial_reason,
        )
        coverage = Coverage(
            files_total=len(state.walk.entries) if state.walk else len(state.files),
            files_static_scanned=state.static_done,
            chunks_analyzed_by_axis=dict(analysed),
            chunks_skipped_by_axis=dict(skipped),
            skipped_items=[f"{item.chunk.id} ({item.axis.value}) : {reason}" for item, reason in not_done],
            skipped_dirs=[d.path for d in state.walk.skipped_dirs] if state.walk else [],
            external_tools=state.external_tools,
            errors=[*state.errors, *([state.llm_note] if state.llm_note and self.options.use_llm else [])],
            llm_enabled=state.llm_enabled,
        )
        return AuditReport(meta=meta, coverage=coverage, findings=aggregator.snapshot())

    def _progress_renderer(
        self,
        state: _RunState,
        scheduler: WorkScheduler,
        workers: LLMWorkerPool | None,
        aggregator: FindingAggregator,
        progress: ProgressTracker,
        deadline: datetime | None,
    ) -> Callable[[], str]:
        """Return the function rendering the progress line (and notifying :attr:`on_progress`)."""

        def snapshot() -> ProgressSnapshot:
            """State of every stage."""
            total = len(state.walk.entries) if state.walk else 0
            llm: dict[str, Any] = {}
            if workers is not None:
                done = sum(workers.stats.done_by_axis.values())
                llm = {
                    "llm_enabled": True,
                    "llm_done": done,
                    "llm_scheduled": sum(scheduler.scheduled.values()),
                    "llm_queued": scheduler.queue.qsize(),
                    "llm_failures": workers.stats.failures,
                    "by_provider": dict(workers.stats.by_provider),
                    "eta": progress.estimate_end(done, scheduler.queue.qsize(), self.clock()),
                }
            return ProgressSnapshot(
                files_read=progress.counters["files"],
                files_total=total,
                static_done=state.static_done,
                raw_findings=len(aggregator),
                deadline=deadline,
                **llm,
            )

        def render() -> str:
            """One-line status of every stage."""
            snap = snapshot()
            if self.on_progress is not None:
                try:
                    self.on_progress(snap)
                except Exception:  # a listener must never break the audit
                    logger.exception("on_progress a échoué")
            return snap.line()

        return render


def _git_head(repo: Path) -> str | None:
    """Return the commit of the audited repository, if it is a git checkout."""
    if not (repo / ".git").exists():
        return None
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=5
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() or None if result.returncode == 0 else None
