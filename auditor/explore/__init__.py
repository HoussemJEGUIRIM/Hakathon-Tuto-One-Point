"""Repository exploration: inventory, classification, chunking and dependency manifests."""

from auditor.explore.chunker import Chunker
from auditor.explore.classifier import FileClassifier
from auditor.explore.explorer import ExploreError, ExploreOptions, PathEntry, RepoExplorer, WalkResult
from auditor.explore.manifests import ManifestParser
from auditor.explore.models import (
    Chunk,
    DependencyManifest,
    FileKind,
    RepoInventory,
    SkippedDir,
    SourceFile,
    format_size,
)

__all__ = [
    "Chunk",
    "Chunker",
    "DependencyManifest",
    "ExploreError",
    "ExploreOptions",
    "FileClassifier",
    "FileKind",
    "ManifestParser",
    "PathEntry",
    "RepoExplorer",
    "RepoInventory",
    "SkippedDir",
    "SourceFile",
    "WalkResult",
    "format_size",
]
