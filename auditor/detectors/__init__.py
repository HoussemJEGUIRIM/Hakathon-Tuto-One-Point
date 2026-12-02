"""Static analysis: rule-based detectors for accessibility, security and Green IT."""

from auditor.detectors.base import (
    HINT_THRESHOLD,
    Detector,
    FileScanResult,
    RepoDetector,
    RepoScanResult,
    mask_secret,
)
from auditor.detectors.external import ExternalToolRunner
from auditor.detectors.registry import file_detectors, repo_detectors
from auditor.detectors.runner import StaticAnalysisRunner, analyze_batch, analyze_file

__all__ = [
    "HINT_THRESHOLD",
    "Detector",
    "ExternalToolRunner",
    "FileScanResult",
    "RepoDetector",
    "RepoScanResult",
    "StaticAnalysisRunner",
    "analyze_batch",
    "analyze_file",
    "file_detectors",
    "mask_secret",
    "repo_detectors",
]
