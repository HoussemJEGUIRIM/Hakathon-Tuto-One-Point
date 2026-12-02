"""Repository exploration: walk the tree in a thread, read files concurrently, build the inventory."""

from __future__ import annotations

import asyncio
import hashlib
import os
from collections import defaultdict
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from pathlib import Path

from auditor.explore.classifier import FileClassifier
from auditor.explore.manifests import ManifestParser
from auditor.explore.models import (
    DependencyManifest,
    FileKind,
    RepoInventory,
    SkippedDir,
    SourceFile,
)

DEFAULT_IGNORED_DIRS = frozenset({
    ".git", ".hg", ".svn", ".idea", ".vscode", "__pycache__", ".pytest_cache", ".mypy_cache",
    ".ruff_cache", ".tox", ".gradle", ".DS_Store",
})
DEFAULT_VENDORED_DIRS = frozenset({
    "node_modules", "bower_components", "vendor", "dist", "build", ".venv", "venv",
    ".next", ".nuxt", ".svelte-kit", ".parcel-cache", "coverage", "target",
})

MINIFIED_AVG_LINE_LENGTH = 500
_METADATA_ONLY_KINDS = frozenset({FileKind.IMAGE, FileKind.FONT, FileKind.MEDIA, FileKind.BINARY})


class ExploreError(Exception):
    """The repository cannot be explored (missing or not a directory)."""


@dataclass(frozen=True)
class ExploreOptions:
    """Exploration settings.

    Attributes:
        ignored_dirs: Directory names never walked (VCS, IDE, caches).
        vendored_dirs: Directory names recorded as :class:`SkippedDir` but never read.
        max_text_bytes: Text files above this size keep their metadata only.
        read_concurrency: Maximum files read at the same time.
        head_bytes: Bytes inspected to detect binaries and classify PHP files.
    """

    ignored_dirs: frozenset[str] = DEFAULT_IGNORED_DIRS
    vendored_dirs: frozenset[str] = DEFAULT_VENDORED_DIRS
    max_text_bytes: int = 1_000_000
    read_concurrency: int = 32
    head_bytes: int = 8192


@dataclass(frozen=True)
class PathEntry:
    """A file found by the walk.

    Attributes:
        path: POSIX path relative to the repository root.
        abs_path: Absolute path on disk.
        size: Size in bytes.
    """

    path: str
    abs_path: Path
    size: int


@dataclass
class WalkResult:
    """Output of the walk: files to read and directories that were skipped.

    Attributes:
        root: Absolute path of the repository.
        entries: Files to read, sorted by path.
        skipped_dirs: Vendored directories, sorted by path.
    """

    root: Path
    entries: list[PathEntry] = field(default_factory=list)
    skipped_dirs: list[SkippedDir] = field(default_factory=list)


class RepoExplorer:
    """Explore a repository.

    The walk runs in one thread; files are then read concurrently in threads, bounded by
    ``read_concurrency``, and yielded as soon as each read completes.

    Args:
        options: Exploration settings.
        classifier: File classifier.
        manifest_parser: Dependency manifest parser.
    """

    def __init__(self, options: ExploreOptions | None = None, classifier: FileClassifier | None = None,
                 manifest_parser: ManifestParser | None = None) -> None:
        """Store the collaborators, using defaults when omitted."""
        self.options = options or ExploreOptions()
        self.classifier = classifier or FileClassifier()
        self.manifest_parser = manifest_parser or ManifestParser()

    # ------------------------------------------------------------------ public API

    async def walk(self, root: str | Path) -> WalkResult:
        """Walk the repository tree in a worker thread.

        Args:
            root: Repository directory.

        Returns:
            The files to read and the skipped directories.

        Raises:
            ExploreError: ``root`` does not exist or is not a directory.
        """
        path = Path(root)
        if not path.is_dir():
            raise ExploreError(f"dossier introuvable : {path}")
        return await asyncio.to_thread(self._walk_sync, path.resolve())

    async def iter_files(self, walk: WalkResult) -> AsyncIterator[SourceFile]:
        """Read the walked files concurrently and yield them in completion order.

        Leaving the loop early cancels the reads that have not completed yet.

        Args:
            walk: Result of :meth:`walk`.

        Yields:
            One :class:`SourceFile` per entry; read errors are reported in ``error``.
        """
        slots = asyncio.Semaphore(self.options.read_concurrency)

        async def read(entry: PathEntry) -> SourceFile:
            """Read one file in a thread while holding a read slot."""
            async with slots:
                try:
                    return await asyncio.to_thread(self._read_sync, entry)
                except Exception as exc:  # a bug in one file must not stop the exploration
                    kind, language = self.classifier.classify(entry.path)
                    return SourceFile(path=entry.path, kind=kind, language=language,
                                      size_bytes=entry.size, error=f"{type(exc).__name__}: {exc}")

        tasks = [asyncio.create_task(read(entry)) for entry in walk.entries]
        try:
            for next_done in asyncio.as_completed(tasks):
                yield await next_done
        finally:
            for task in tasks:
                task.cancel()

    async def explore(self, root: str | Path) -> RepoInventory:
        """Walk, read every file and parse the manifests.

        Args:
            root: Repository directory.

        Returns:
            The full inventory, files sorted by path.

        Raises:
            ExploreError: ``root`` does not exist or is not a directory.
        """
        walk = await self.walk(root)
        files = [file async for file in self.iter_files(walk)]
        files.sort(key=lambda f: f.path)
        return RepoInventory(root=str(walk.root), files=files, manifests=self.parse_manifests(files),
                             skipped_dirs=walk.skipped_dirs)

    def read_file(self, path: str | Path, root: str | Path | None = None) -> SourceFile:
        """Read and classify a single file, outside of a full exploration.

        Args:
            path: File to read.
            root: Directory the reported path is relative to; defaults to the file's directory.

        Returns:
            The file, with its content when it is readable text.
        """
        file_path = Path(path).resolve()
        base = Path(root).resolve() if root is not None else file_path.parent
        entry = PathEntry(path=file_path.relative_to(base).as_posix(), abs_path=file_path,
                          size=file_path.stat().st_size)
        return self._read_sync(entry)

    def parse_manifests(self, files: list[SourceFile]) -> list[DependencyManifest]:
        """Parse every manifest among ``files``, using sibling names to detect lockfiles."""
        siblings: dict[str, set[str]] = defaultdict(set)
        for file in files:
            siblings[file.directory].add(file.name)
        manifests = []
        for file in files:
            if file.kind is FileKind.MANIFEST and file.content is not None:
                manifest = self.manifest_parser.parse(file, siblings[file.directory])
                if manifest is not None:
                    manifests.append(manifest)
        return manifests

    # ------------------------------------------------------------------ worker-thread code

    def _walk_sync(self, root: Path) -> WalkResult:
        """Walk the tree without following symbolic links (runs in a worker thread)."""
        result = WalkResult(root=root)
        stack = [root]
        while stack:
            current = stack.pop()
            try:
                with os.scandir(current) as iterator:
                    items = list(iterator)
            except OSError:
                continue
            for item in items:
                try:
                    if item.name in self.options.ignored_dirs or item.is_symlink():
                        continue
                    relative = Path(item.path).relative_to(root).as_posix()
                    if item.is_dir(follow_symlinks=False):
                        if item.name in self.options.vendored_dirs:
                            size, count = _dir_usage(Path(item.path))
                            result.skipped_dirs.append(SkippedDir(path=relative, reason="vendored",
                                                                  size_bytes=size, file_count=count))
                        else:
                            stack.append(Path(item.path))
                    elif item.is_file(follow_symlinks=False):
                        size = item.stat(follow_symlinks=False).st_size
                        result.entries.append(PathEntry(path=relative, abs_path=Path(item.path), size=size))
                except OSError:
                    continue
        result.entries.sort(key=lambda e: e.path)
        result.skipped_dirs.sort(key=lambda d: d.path)
        return result

    def _read_sync(self, entry: PathEntry) -> SourceFile:
        """Read and decode one file (runs in a worker thread)."""
        kind, language = self.classifier.classify(entry.path)
        if self.classifier.is_binary_extension(entry.path):
            return SourceFile(path=entry.path, kind=kind, language=language, size_bytes=entry.size)

        too_large = entry.size > self.options.max_text_bytes
        try:
            with open(entry.abs_path, "rb") as handle:
                data = handle.read(self.options.head_bytes if too_large else -1)
        except OSError as exc:
            return SourceFile(path=entry.path, kind=kind, language=language, size_bytes=entry.size,
                              error=f"{type(exc).__name__}: {exc.strerror or exc}")

        head = data[: self.options.head_bytes]
        kind, language = self.classifier.classify(entry.path, head)
        if b"\x00" in head:  # binary content behind a text-like extension
            if kind not in _METADATA_ONLY_KINDS:
                kind = FileKind.BINARY
            return SourceFile(path=entry.path, kind=kind, language=language, size_bytes=entry.size)
        if too_large:
            return SourceFile(path=entry.path, kind=kind, language=language, size_bytes=entry.size,
                              is_text=True, too_large=True)

        content = _decode(data)
        line_count = content.count("\n") + (0 if not content or content.endswith("\n") else 1)
        return SourceFile(
            path=entry.path,
            kind=kind,
            language=language,
            size_bytes=entry.size,
            line_count=line_count,
            is_text=True,
            is_minified=line_count > 0 and len(content) / line_count > MINIFIED_AVG_LINE_LENGTH,
            sha1=hashlib.sha1(data).hexdigest(),
            content=content,
        )


def _decode(data: bytes) -> str:
    """Decode as UTF-8 (BOM stripped), falling back to Latin-1, and normalise line endings."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _dir_usage(path: Path) -> tuple[int, int]:
    """Return the total size and file count of a directory, without following links."""
    size = 0
    count = 0
    for dirpath, _dirnames, filenames in os.walk(path, followlinks=False):
        for name in filenames:
            try:
                size += os.lstat(os.path.join(dirpath, name)).st_size
                count += 1
            except OSError:
                continue
    return size, count
