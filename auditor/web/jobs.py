"""Audit jobs launched from the web interface: a queue, one audit at a time, live progress."""

from __future__ import annotations

import asyncio
import io
import logging
import shutil
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

import httpx

from auditor.commands import prepare_audit
from auditor.detectors.security import mask_secrets
from auditor.explore import ExploreError
from auditor.logs import SecretMaskingFormatter
from auditor.models import Axis
from auditor.pipeline import AuditPipeline, ProgressSnapshot, RunOptions
from auditor.web.history import FINDINGS_FILE, HistoryIndex, run_id
from auditor.web.paths import safe_repo_name
from auditor.web.uploads import UploadInfo

logger = logging.getLogger(__name__)

LOG_LINES = 300


class JobState(StrEnum):
    """Life cycle of a job."""

    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class AuditRequest:
    """What to audit and how.

    Attributes:
        repo_path: Resolved directory to audit (already validated).
        repo_name: Safe name, used for the report directory.
        source: ``"local"`` or ``"upload"``.
        upload: The upload owned by the job, deleted at the end.
        axes: Axes to audit (empty: ``auditor.toml``).
        use_llm: Run the LLM stage.
        max_llm_calls: LLM budget (negative: ``auditor.toml``).
    """

    repo_path: Path
    repo_name: str
    source: str
    upload: UploadInfo | None = None
    axes: list[Axis] = field(default_factory=list)
    use_llm: bool = True
    max_llm_calls: int = -1


@dataclass
class Job:
    """One audit launched from the interface."""

    id: str
    request: AuditRequest
    out_dir: Path
    state: JobState = JobState.QUEUED
    created_at: datetime = field(default_factory=datetime.now)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    progress: dict[str, Any] | None = None
    log: deque[str] = field(default_factory=lambda: deque(maxlen=LOG_LINES))
    report_id: str | None = None
    partial: bool = False
    error: str = ""
    task: asyncio.Task[None] | None = None

    def public(self, *, with_log: bool = True) -> dict[str, Any]:
        """Return what the client may see (no server path)."""

        def iso(value: datetime | None) -> str | None:
            return value.astimezone().isoformat(timespec="seconds") if value else None

        data: dict[str, Any] = {
            "id": self.id,
            "repo_name": self.request.repo_name,
            "source": self.request.source,
            "axes": [axis.value for axis in self.request.axes],
            "use_llm": self.request.use_llm,
            "state": self.state.value,
            "created_at": iso(self.created_at),
            "started_at": iso(self.started_at),
            "finished_at": iso(self.finished_at),
            "progress": self.progress,
            "report_id": self.report_id,
            "partial": self.partial,
            "error": self.error,
        }
        if with_log:
            data["log"] = list(self.log)
        return data


class _LineSink(io.TextIOBase):
    """Text stream collecting masked lines into a job log (progress lines, configuration errors)."""

    def __init__(self, job: Job) -> None:
        super().__init__()
        self.job = job
        self._buffer = ""

    def writable(self) -> bool:
        return True

    def write(self, text: str) -> int:
        self._buffer += text
        *lines, self._buffer = self._buffer.split("\n")
        for line in lines:
            if line.strip():
                self.job.log.append(mask_secrets(line))
        return len(text)


class _JobLogHandler(logging.Handler):
    """Copy the warnings of the ``auditor`` logger into the log of the running job."""

    def __init__(self, job: Job) -> None:
        super().__init__(logging.WARNING)
        self.job = job
        self.setFormatter(SecretMaskingFormatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.job.log.append(self.format(record).splitlines()[0][:500])
        except Exception:  # noqa: BLE001 - a log handler must never raise
            self.handleError(record)


class JobManager:
    """Queue of audit jobs, run one at a time (the LLM providers share their rate limits).

    Args:
        reports_dir: Reports directory; each job writes into ``<repo>/<timestamp>/`` below it.
        history: History index, refreshed after each job.
        config_path: Path to ``auditor.toml``.
        env_file: Path to ``.env``.
        keep_uploads: Keep the uploaded files after the audit.
        use_processes: Static analysis in processes (``False``: threads).
        progress_every_s: Interval between progress snapshots.
        transport: Custom httpx transport (tests).
    """

    def __init__(
        self,
        *,
        reports_dir: Path,
        history: HistoryIndex,
        config_path: str = "auditor.toml",
        env_file: str | None = ".env",
        keep_uploads: bool = False,
        use_processes: bool = True,
        progress_every_s: float = 2.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        """Store the settings; call :meth:`start` to launch the worker."""
        self.reports_dir = Path(reports_dir)
        self.history = history
        self.config_path = config_path
        self.env_file = env_file
        self.keep_uploads = keep_uploads
        self.use_processes = use_processes
        self.progress_every_s = progress_every_s
        self.transport = transport
        self._jobs: dict[str, Job] = {}
        self._queue: asyncio.Queue[Job] = asyncio.Queue()
        self._worker: asyncio.Task[None] | None = None

    # ------------------------------------------------------------------ life cycle

    def start(self) -> None:
        """Launch the worker."""
        if self._worker is None:
            self._worker = asyncio.create_task(self._run_loop(), name="web-jobs")

    async def stop(self) -> None:
        """Cancel the running job (its partial report is written) and the worker."""
        for job in self._jobs.values():
            if job.task is not None and not job.task.done():
                job.task.cancel()
                await asyncio.wait({job.task})
        if self._worker is not None:
            self._worker.cancel()
            await asyncio.gather(self._worker, return_exceptions=True)
            self._worker = None
        for job in self._jobs.values():
            if job.state is JobState.QUEUED:
                self._finish(job, JobState.CANCELLED, "serveur arrêté")

    # ------------------------------------------------------------------ public API

    def submit(self, request: AuditRequest) -> Job:
        """Queue an audit and return its job."""
        job_id = uuid.uuid4().hex
        job = Job(id=job_id, request=request, out_dir=self._out_dir(request.repo_name))
        self._jobs[job_id] = job
        self._queue.put_nowait(job)
        logger.info("audit %s en file : %s (%s)", job_id, request.repo_name, request.source)
        return job

    def get(self, job_id: str) -> Job | None:
        """Return a job by id."""
        return self._jobs.get(job_id)

    def list(self) -> list[Job]:
        """Return every job, most recent first."""
        return sorted(self._jobs.values(), key=lambda job: job.created_at, reverse=True)

    def cancel(self, job_id: str) -> bool:
        """Cancel a queued or running job; return whether it was still active."""
        job = self._jobs.get(job_id)
        if job is None or job.state not in (JobState.QUEUED, JobState.RUNNING):
            return False
        if job.state is JobState.QUEUED:
            self._finish(job, JobState.CANCELLED, "annulé avant le démarrage")
        elif job.task is not None:
            job.task.cancel()
        return True

    def writes_to(self, report_dir: Path) -> bool:
        """Whether a queued or running job writes its report in ``report_dir``."""
        target = report_dir.resolve()
        return any(job.state in (JobState.QUEUED, JobState.RUNNING) and job.out_dir.resolve() == target
                   for job in self._jobs.values())

    # ------------------------------------------------------------------ internals

    def _out_dir(self, repo_name: str) -> Path:
        """Return a fresh report directory ``<reports>/<repo>/<YYYYMMDD-HHMMSS>``."""
        base = self.reports_dir / safe_repo_name(repo_name)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        candidate, index = base / stamp, 2
        while candidate.exists() or any(job.out_dir == candidate for job in self._jobs.values()):
            candidate, index = base / f"{stamp}-{index}", index + 1
        if not candidate.resolve().is_relative_to(self.reports_dir.resolve()):
            raise ValueError("dossier de rapport hors de reports/")
        return candidate

    async def _run_loop(self) -> None:
        """Run the queued jobs one after the other."""
        while True:
            job = await self._queue.get()
            if job.state is not JobState.QUEUED:
                continue
            job.task = asyncio.create_task(self._run(job), name=f"audit-{job.id[:8]}")
            await asyncio.wait({job.task})

    async def _run(self, job: Job) -> None:
        """Run one audit, never raising (the outcome goes into the job)."""
        job.state = JobState.RUNNING
        job.started_at = datetime.now()
        sink = _LineSink(job)
        handler = _JobLogHandler(job)
        logging.getLogger("auditor").addHandler(handler)
        pool = None
        state, error = JobState.FAILED, ""
        try:
            request = job.request
            options = RunOptions(
                axes=list(request.axes),
                use_llm=request.use_llm,
                max_llm_calls=request.max_llm_calls,
                use_processes=self.use_processes,
                report_every_s=-1,
                progress_every_s=self.progress_every_s,
                out_dir=job.out_dir,
            )
            prepared = await prepare_audit(options, config_path=self.config_path, env_file=self.env_file,
                                           out=sink, transport=self.transport)
            if prepared is None:
                error = "configuration invalide (voir le journal)"
                return
            options, pool = prepared

            def on_progress(snapshot: ProgressSnapshot) -> None:
                job.progress = snapshot.to_dict()

            pipeline = AuditPipeline(options, pool=pool, out=sink, on_progress=on_progress)
            outcome = await pipeline.run(request.repo_path)
            job.partial = outcome.partial
            state = JobState.DONE
        except asyncio.CancelledError:
            state, error = JobState.CANCELLED, "annulé : rapport partiel écrit"
            job.partial = True
        except (ExploreError, ValueError) as exc:
            error = mask_secrets(str(exc))
        except Exception:
            logger.exception("audit %s : erreur inattendue", job.id)
            error = "erreur inattendue (détails dans logs/auditor.log)"
        finally:
            logging.getLogger("auditor").removeHandler(handler)
            if pool is not None:
                await pool.aclose()
            self._finish(job, state, error)

    def _finish(self, job: Job, state: JobState, error: str) -> None:
        """Record the outcome, link the report and delete the uploaded files."""
        job.state = state
        job.error = error
        job.finished_at = datetime.now()
        if (job.out_dir / FINDINGS_FILE).is_file():
            self.history.scan()
            job.report_id = run_id(job.out_dir.relative_to(self.reports_dir).as_posix())
        upload = job.request.upload
        if upload is not None and not self.keep_uploads:
            shutil.rmtree(upload.workspace, ignore_errors=True)
        logger.info("audit %s : %s%s", job.id, state.value, f" — {error}" if error else "")
