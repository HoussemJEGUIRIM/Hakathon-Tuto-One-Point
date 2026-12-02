"""Data models produced by the repository exploration step."""

from __future__ import annotations

from enum import StrEnum
from pathlib import PurePosixPath
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class FileKind(StrEnum):
    """Main role of a file in the audited repository."""

    MARKUP = "markup"
    STYLE = "style"
    SCRIPT = "script"
    CONFIG = "config"
    MANIFEST = "manifest"
    LOCKFILE = "lockfile"
    IMAGE = "image"
    FONT = "font"
    MEDIA = "media"
    DOC = "doc"
    BINARY = "binary"
    OTHER = "other"


class SourceFile(BaseModel):
    """A file of the audited repository, with its content when it is readable text.

    Attributes:
        path: POSIX path relative to the repository root.
        kind: Main role of the file.
        language: Language or format (``"javascript"``, ``"html"``...), empty if unknown.
        size_bytes: Size on disk.
        line_count: Number of lines of the decoded content (0 when not loaded).
        is_text: Whether the file is text.
        is_minified: Whether the file looks minified (never sent to the LLM).
        too_large: Text file above the size limit: metadata only.
        sha1: SHA-1 of the raw bytes, when the content was loaded.
        content: Decoded content with LF line endings, when loaded.
        error: Read error, if any; the file is then metadata only.
    """

    path: str
    kind: FileKind
    language: str = ""
    size_bytes: int = Field(ge=0)
    line_count: int = Field(default=0, ge=0)
    is_text: bool = False
    is_minified: bool = False
    too_large: bool = False
    sha1: str | None = None
    content: str | None = None
    error: str | None = None

    @property
    def name(self) -> str:
        """File name without its directory."""
        return PurePosixPath(self.path).name

    @property
    def directory(self) -> str:
        """Parent directory as a POSIX path, ``""`` for the repository root."""
        parent = PurePosixPath(self.path).parent.as_posix()
        return "" if parent == "." else parent

    @property
    def has_content(self) -> bool:
        """Whether the decoded content is available."""
        return self.content is not None


class Chunk(BaseModel):
    """A slice of a text file small enough for one LLM call.

    Attributes:
        id: ``"{path}:{start_line}-{end_line}"``.
        path: Path of the source file.
        kind: Kind of the source file.
        start_line: First line, 1-based.
        end_line: Last line, 1-based and inclusive.
        text: Lines of the slice joined with LF line endings.
    """

    model_config = ConfigDict(frozen=True)

    id: str
    path: str
    kind: FileKind
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    text: str

    def numbered(self) -> str:
        """Return the text with each line prefixed by its number (``"42| code"``)."""
        width = len(str(self.end_line))
        return "\n".join(
            f"{number:>{width}}| {line}"
            for number, line in enumerate(self.text.split("\n"), start=self.start_line)
        )


class DependencyManifest(BaseModel):
    """Dependencies declared by a manifest file.

    Attributes:
        path: Path of the manifest.
        ecosystem: ``npm``, ``pypi``, ``composer``, ``maven``, ``go`` or ``rubygems``.
        dependencies: Runtime dependencies, name to version specifier (``""`` if unpinned).
        dev_dependencies: Development or optional dependencies.
        has_lockfile: Whether a lockfile of the same ecosystem sits in the same directory.
        error: Parse error, if the manifest could not be read.
    """

    path: str
    ecosystem: str
    dependencies: dict[str, str] = Field(default_factory=dict)
    dev_dependencies: dict[str, str] = Field(default_factory=dict)
    has_lockfile: bool = False
    error: str | None = None


class SkippedDir(BaseModel):
    """A vendored or generated directory that was inventoried but not read.

    Attributes:
        path: POSIX path relative to the repository root.
        reason: Why the directory was skipped (``"vendored"``).
        size_bytes: Total size of its files.
        file_count: Number of files it contains.
    """

    path: str
    reason: str
    size_bytes: int = Field(ge=0)
    file_count: int = Field(ge=0)


class RepoInventory(BaseModel):
    """Everything the exploration step learned about a repository.

    Attributes:
        root: Absolute path of the repository.
        files: Inventoried files, sorted by path.
        manifests: Parsed dependency manifests.
        skipped_dirs: Vendored or generated directories that were not read.
    """

    root: str
    files: list[SourceFile] = Field(default_factory=list)
    manifests: list[DependencyManifest] = Field(default_factory=list)
    skipped_dirs: list[SkippedDir] = Field(default_factory=list)

    def by_kind(self, kind: FileKind) -> list[SourceFile]:
        """Return the files of the given kind."""
        return [f for f in self.files if f.kind is kind]

    def get(self, path: str) -> SourceFile:
        """Return the file with the given path.

        Raises:
            KeyError: No file has this path.
        """
        for file in self.files:
            if file.path == path:
                return file
        raise KeyError(path)

    def stats(self) -> dict[str, Any]:
        """Return aggregated counters about the inventory."""
        by_kind: dict[str, dict[str, int]] = {}
        for file in self.files:
            entry = by_kind.setdefault(file.kind.value, {"files": 0, "bytes": 0})
            entry["files"] += 1
            entry["bytes"] += file.size_bytes
        return {
            "files": len(self.files),
            "bytes": sum(f.size_bytes for f in self.files),
            "by_kind": by_kind,
            "text_files": sum(1 for f in self.files if f.is_text),
            "too_large": sum(1 for f in self.files if f.too_large),
            "minified": sum(1 for f in self.files if f.is_minified),
            "errors": sum(1 for f in self.files if f.error),
            "skipped_dirs": len(self.skipped_dirs),
        }

    def tree_summary(self, max_lines: int = 200) -> str:
        """Render the directory tree, skipped directories included, as indented text.

        Args:
            max_lines: Maximum number of lines; the rest is summarised in a last line.

        Returns:
            The tree as text, directories first.
        """
        tree: dict[str, Any] = {}
        for file in self.files:
            node = tree
            *dirs, name = file.path.split("/")
            for part in dirs:
                node = node.setdefault(f"{part}/", {})
            node[name] = None
        for skipped in self.skipped_dirs:
            node = tree
            *dirs, name = skipped.path.split("/")
            for part in dirs:
                node = node.setdefault(f"{part}/", {})
            node[f"{name}/"] = (
                f"(non lu : {skipped.file_count} fichiers, {format_size(skipped.size_bytes)})"
            )

        lines: list[str] = []

        def render(node: dict[str, Any], depth: int) -> None:
            """Append the lines of ``node`` and its children."""
            for name in sorted(node, key=lambda n: (not n.endswith("/"), n.lower())):
                value = node[name]
                indent = "  " * depth
                if isinstance(value, dict):
                    lines.append(f"{indent}{name}")
                    render(value, depth + 1)
                elif isinstance(value, str):
                    lines.append(f"{indent}{name} {value}")
                else:
                    lines.append(f"{indent}{name}")

        render(tree, 0)
        if len(lines) > max_lines:
            hidden = len(lines) - max_lines
            lines = [*lines[:max_lines], f"… ({hidden} lignes de plus)"]
        return "\n".join(lines)


def format_size(size_bytes: int) -> str:
    """Format a size in bytes with French units (``o``, ``Ko``, ``Mo``, ``Go``)."""
    if size_bytes < 1024:
        return f"{size_bytes} o"
    value = float(size_bytes)
    for unit in ("Ko", "Mo", "Go"):
        value /= 1024
        if value < 1024 or unit == "Go":
            return f"{value:.1f} {unit}"
    raise AssertionError("unreachable")
