"""History of the audits: every ``findings.json`` found under the reports directory.

Runs are addressed by an opaque id (a hash of their relative path). The server only ever opens the
paths of its own index, never a path sent by the client.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

FINDINGS_FILE = "findings.json"
MARKDOWN_FILE = "AUDIT.md"
# Everything an audit writes in its report directory (deleted with the run).
REPORT_FILES = (FINDINGS_FILE, MARKDOWN_FILE, "run.log", ".checkpoint")
MAX_REPORT_BYTES = 50 * 1024 * 1024


@dataclass
class RunSummary:
    """One audit of the history, as listed by the interface.

    Attributes:
        id: Opaque identifier.
        repo_name: Audited repository.
        report_dir: Report directory, relative to the reports directory.
        started_at: Start time (ISO).
        finished_at: End time (ISO).
        duration_s: Duration in seconds.
        partial: Whether the report is partial.
        partial_reason: Why it is partial.
        providers_used: LLM providers that worked.
        model: Configured model.
        llm_calls: LLM calls made.
        counts: Findings per axis and severity.
        reported: Findings in the report.
        low_confidence: Findings in the low-confidence annex.
        files_total: Inventoried files.
        has_markdown: Whether ``AUDIT.md`` exists.
    """

    id: str
    repo_name: str
    report_dir: str
    started_at: str
    finished_at: str
    duration_s: float
    partial: bool
    partial_reason: str
    providers_used: list[str] = field(default_factory=list)
    model: str = ""
    llm_calls: int = 0
    counts: dict[str, dict[str, int]] = field(default_factory=dict)
    reported: int = 0
    low_confidence: int = 0
    files_total: int = 0
    has_markdown: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-friendly dict."""
        return asdict(self)


def _with_offset(value: Any) -> Any:
    """Add the server's UTC offset to a naive ISO timestamp, so that browsers read it unambiguously."""
    if not isinstance(value, str):
        return value
    try:
        return datetime.fromisoformat(value).astimezone().isoformat(timespec="seconds")
    except ValueError:
        return value


def run_id(relative_dir: str) -> str:
    """Return the opaque id of a report directory."""
    return hashlib.sha256(relative_dir.encode("utf-8")).hexdigest()[:20]


class HistoryIndex:
    """Index of the reports, refreshed on demand and cached by file modification time.

    Args:
        reports_dir: Reports directory (``reports``).
        max_depth: Maximum depth of a report directory under ``reports_dir``.
    """

    def __init__(self, reports_dir: Path, max_depth: int = 3) -> None:
        """Store the location; nothing is read before :meth:`scan`."""
        self.reports_dir = Path(reports_dir)
        self.max_depth = max_depth
        self._cache: dict[str, tuple[float, RunSummary]] = {}
        self._dirs: dict[str, Path] = {}
        self._lock = threading.Lock()

    def scan(self) -> list[RunSummary]:
        """Find every report, most recent first."""
        found: dict[str, tuple[float, RunSummary]] = {}
        dirs: dict[str, Path] = {}
        for report_dir in self._report_dirs():
            relative = report_dir.relative_to(self.reports_dir).as_posix()
            identifier = run_id(relative)
            findings = report_dir / FINDINGS_FILE
            try:
                mtime = findings.stat().st_mtime
            except OSError:
                continue
            cached = self._cache.get(identifier)
            if cached and cached[0] == mtime:
                summary: RunSummary | None = cached[1]
            else:
                summary = self._summarize(identifier, relative, report_dir)
            if summary is None:
                continue
            found[identifier] = (mtime, summary)
            dirs[identifier] = report_dir
        with self._lock:
            self._cache, self._dirs = found, dirs
        return sorted((s for _, s in found.values()), key=lambda s: s.started_at, reverse=True)

    def report_dir(self, identifier: str) -> Path | None:
        """Return the directory of a known run (scanning once if needed)."""
        with self._lock:
            known = self._dirs.get(identifier)
        if known is None:
            self.scan()
            with self._lock:
                known = self._dirs.get(identifier)
        return known

    def load(self, identifier: str) -> dict[str, Any] | None:
        """Return the full ``findings.json`` of a run, or ``None`` if unknown."""
        report_dir = self.report_dir(identifier)
        data = _read_json(report_dir / FINDINGS_FILE) if report_dir else None
        meta = data.get("meta") if isinstance(data, dict) else None
        if isinstance(meta, dict):
            for key in ("started_at", "finished_at"):
                meta[key] = _with_offset(meta.get(key))
        return data

    def delete(self, identifier: str) -> bool:
        """Delete the report files of a known run; ``False`` if the run is unknown.

        Only the files the auditor writes are removed, so that a report nested in a sub-folder (another
        run of the same repository) is kept. The folder itself goes when nothing else is left in it.
        """
        report_dir = self.report_dir(identifier)
        if report_dir is None:
            return False
        for name in REPORT_FILES:
            path = report_dir / name
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            elif path.exists() or path.is_symlink():
                path.unlink()
        if report_dir != self.reports_dir and not any(report_dir.iterdir()):
            report_dir.rmdir()
        with self._lock:
            self._cache.pop(identifier, None)
            self._dirs.pop(identifier, None)
        logger.info("rapport supprimé : %s", report_dir.relative_to(self.reports_dir).as_posix())
        return True

    def markdown(self, identifier: str) -> str | None:
        """Return ``AUDIT.md`` of a run, or ``None`` if unknown or missing."""
        report_dir = self.report_dir(identifier)
        path = report_dir / MARKDOWN_FILE if report_dir else None
        if path is None or not path.is_file() or path.stat().st_size > MAX_REPORT_BYTES:
            return None
        return path.read_text(encoding="utf-8", errors="replace")

    def _report_dirs(self) -> list[Path]:
        """Directories holding a ``findings.json``, without following links nor hidden folders."""
        if not self.reports_dir.is_dir():
            return []
        result = []
        base_depth = len(self.reports_dir.parts)
        for current, dirnames, filenames in os.walk(self.reports_dir, followlinks=False):
            path = Path(current)
            depth = len(path.parts) - base_depth
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and depth < self.max_depth]
            if FINDINGS_FILE in filenames and not (path / FINDINGS_FILE).is_symlink():
                result.append(path)
        return result

    def _summarize(self, identifier: str, relative: str, report_dir: Path) -> RunSummary | None:
        """Read the metadata and counts of one report; ``None`` when it is not a valid report."""
        data = _read_json(report_dir / FINDINGS_FILE)
        try:
            meta = data["meta"]  # type: ignore[index]
            findings = data.get("findings") or {}  # type: ignore[union-attr]
            coverage = data.get("coverage") or {}  # type: ignore[union-attr]
            started = datetime.fromisoformat(meta["started_at"])
            finished = datetime.fromisoformat(meta["finished_at"])
            return RunSummary(
                id=identifier,
                repo_name=str(meta.get("repo_name") or report_dir.name),
                report_dir=relative,
                started_at=started.astimezone().isoformat(timespec="seconds"),
                finished_at=finished.astimezone().isoformat(timespec="seconds"),
                duration_s=round((finished - started).total_seconds(), 1),
                partial=bool(meta.get("partial")),
                partial_reason=str(meta.get("partial_reason") or ""),
                providers_used=[str(p) for p in meta.get("providers_used") or []],
                model=str(meta.get("model") or ""),
                llm_calls=int(meta.get("llm_calls") or 0),
                counts={str(axis): {str(k): int(v) for k, v in row.items()}
                        for axis, row in (findings.get("counts") or {}).items()},
                reported=len(findings.get("reported") or []),
                low_confidence=len(findings.get("low_confidence") or []),
                files_total=int(coverage.get("files_total") or 0),
                has_markdown=(report_dir / MARKDOWN_FILE).is_file(),
            )
        except (TypeError, KeyError, ValueError, AttributeError) as exc:
            logger.warning("rapport ignoré (format inattendu) : %s — %s", relative, exc)
            return None


def _read_json(path: Path) -> dict[str, Any] | None:
    """Read a JSON report, refusing huge or unreadable files."""
    try:
        if path.stat().st_size > MAX_REPORT_BYTES:
            logger.warning("rapport trop volumineux ignoré : %s", path)
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        logger.warning("rapport illisible : %s — %s", path, exc)
        return None
    return data if isinstance(data, dict) else None
