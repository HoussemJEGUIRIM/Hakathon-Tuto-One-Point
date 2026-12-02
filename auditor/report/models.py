"""Report data: run metadata, coverage and aggregated findings."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from auditor.aggregate.aggregator import AggregatedFindings


class RunMetadata(BaseModel):
    """How the audit was run.

    Attributes:
        repo_name: Name of the audited repository.
        repo_path: Absolute path of the audited repository.
        repo_commit: Commit of the audited repository, if it is a git checkout.
        started_at: Start time.
        finished_at: End time (or time of the partial report).
        providers_used: LLM providers that completed at least one item.
        model: Configured model.
        llm_calls: LLM calls made.
        llm_failures: Failed LLM calls.
        partial: Whether the analysis was interrupted.
        partial_reason: Why it was interrupted.
    """

    repo_name: str
    repo_path: str = ""
    repo_commit: str | None = None
    started_at: datetime
    finished_at: datetime
    providers_used: list[str] = Field(default_factory=list)
    model: str = ""
    llm_calls: int = 0
    llm_failures: int = 0
    partial: bool = False
    partial_reason: str = ""

    @property
    def duration_s(self) -> float:
        """Duration of the run, in seconds."""
        return (self.finished_at - self.started_at).total_seconds()


class Coverage(BaseModel):
    """What was analysed and what was not.

    Attributes:
        files_total: Inventoried files.
        files_static_scanned: Files analysed by the static detectors.
        chunks_analyzed_by_axis: LLM items completed per axis.
        chunks_skipped_by_axis: LLM items not analysed per axis (budget, deadline, failures).
        skipped_items: Short descriptions of the items not analysed.
        skipped_dirs: Directories inventoried but not read.
        external_tools: External tools that ran.
        errors: Detector and tool errors.
        llm_enabled: Whether the LLM stage ran.
    """

    files_total: int = 0
    files_static_scanned: int = 0
    chunks_analyzed_by_axis: dict[str, int] = Field(default_factory=dict)
    chunks_skipped_by_axis: dict[str, int] = Field(default_factory=dict)
    skipped_items: list[str] = Field(default_factory=list)
    skipped_dirs: list[str] = Field(default_factory=list)
    external_tools: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    llm_enabled: bool = False


class AuditReport(BaseModel):
    """Everything rendered in the report.

    Attributes:
        meta: Run metadata.
        coverage: Analysis coverage.
        findings: Aggregated findings.
    """

    meta: RunMetadata
    coverage: Coverage
    findings: AggregatedFindings
