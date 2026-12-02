"""Crash-safe checkpoints: raw findings and completed LLM items, appended as JSON lines."""

from __future__ import annotations

import json
import shutil
import threading
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from auditor.models import Finding


class CheckpointState(BaseModel):
    """What a previous run already produced.

    Attributes:
        findings: Raw findings received by the aggregator.
        done_items: Identifiers of completed LLM work items.
    """

    findings: list[Finding] = Field(default_factory=list)
    done_items: set[str] = Field(default_factory=set)


class CheckpointStore:
    """Append-only JSONL files in ``<report dir>/.checkpoint``.

    Writes are serialised by a lock because they come from worker threads (``asyncio.to_thread``).

    Args:
        directory: Checkpoint directory.
    """

    def __init__(self, directory: str | Path) -> None:
        """Store the directory; files are created on first write."""
        self.directory = Path(directory)
        self.findings_path = self.directory / "findings.jsonl"
        self.done_path = self.directory / "done.jsonl"
        self._lock = threading.Lock()

    def append_findings(self, findings: list[Finding]) -> None:
        """Append raw findings, one JSON object per line."""
        if not findings:
            return
        lines = "".join(f.model_dump_json(exclude={"id"}) + "\n" for f in findings)
        self._append(self.findings_path, lines)

    def mark_done(self, item_id: str) -> None:
        """Record a completed LLM work item."""
        self._append(self.done_path, json.dumps(item_id) + "\n")

    def load(self) -> CheckpointState:
        """Load a previous run; a line truncated by a crash is ignored."""
        state = CheckpointState()
        for line in self._lines(self.findings_path):
            try:
                state.findings.append(Finding.model_validate_json(line))
            except ValidationError:
                continue
        for line in self._lines(self.done_path):
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if isinstance(value, str):
                state.done_items.add(value)
        return state

    def clear(self) -> None:
        """Delete the checkpoint of a previous run."""
        shutil.rmtree(self.directory, ignore_errors=True)

    def _append(self, path: Path, text: str) -> None:
        """Append text under the lock, creating the directory if needed."""
        with self._lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(text)

    @staticmethod
    def _lines(path: Path) -> list[str]:
        """Return the non-empty lines of a file, or nothing if it does not exist."""
        if not path.is_file():
            return []
        return [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
