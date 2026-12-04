"""Secure ingestion of uploaded repositories (a zip archive or the files of a folder).

Threats handled here, each one covered by ``tests/test_web_uploads.py``:

* path traversal / Zip Slip: every name goes through :func:`safe_relative_path` and :func:`safe_join`;
* symlinks in archives: refused (a link could point anywhere on the disk);
* zip bombs: the real decompressed size is counted while copying, with a total cap, a per-file cap
  and a compression-ratio cap; sizes announced by the archive are never trusted;
* disk exhaustion: caps on file count, per-file size and total size;
* overwrite tricks: files are created with ``open(..., "xb")`` (never replaces nor follows a link);
* code execution: nothing is ever run; ``.git``/``.hg``/``.svn`` are dropped so no VCS command ever
  reads a hostile repository config (``core.fsmonitor``, hooks...).

On any failure the whole workspace is deleted: an upload is all or nothing.
"""

from __future__ import annotations

import logging
import re
import shutil
import stat
import threading
import time
import uuid
import zipfile
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import BinaryIO

from auditor.web.paths import UnsafePathError, safe_join, safe_relative_path, safe_repo_name

logger = logging.getLogger(__name__)

ZIP_MAGIC = b"PK\x03\x04"
DROPPED_DIRS = frozenset({".git", ".hg", ".svn"})
COPY_CHUNK = 64 * 1024
_UPLOAD_ID = re.compile(r"^[0-9a-f]{32}$")
MB = 1024 * 1024


@dataclass(frozen=True)
class UploadLimits:
    """Caps applied to one upload.

    Attributes:
        max_request_bytes: Size of the HTTP request body (compressed archive or all files).
        max_extracted_bytes: Total size written to disk.
        max_file_bytes: Size of one extracted file.
        max_files: Number of files.
        max_depth: Number of path segments.
        max_ratio: Maximum compression ratio of one archive member...
        ratio_min_bytes: ...once it is larger than this.
    """

    max_request_bytes: int = 200 * MB
    max_extracted_bytes: int = 500 * MB
    max_file_bytes: int = 50 * MB
    max_files: int = 20_000
    max_depth: int = 64
    max_ratio: float = 100.0
    ratio_min_bytes: int = 1 * MB


class UploadError(Exception):
    """An upload is refused.

    Attributes:
        status_code: HTTP status to answer (400 invalid, 413 too large).
    """

    def __init__(self, message: str, status_code: int = 400) -> None:
        """Store the message and the HTTP status."""
        super().__init__(message)
        self.status_code = status_code


@dataclass
class UploadInfo:
    """An ingested repository waiting to be audited.

    Attributes:
        id: Random identifier (32 hex characters).
        name: Safe repository name, used for the report directory.
        workspace: Directory owning everything of this upload.
        root: Directory to audit.
        files: Files written.
        bytes: Bytes written.
        skipped: Entries dropped (VCS directories).
        created_at: Upload time.
    """

    id: str
    name: str
    workspace: Path
    root: Path
    files: int = 0
    bytes: int = 0
    skipped: int = 0
    created_at: datetime = field(default_factory=datetime.now)

    def public(self) -> dict[str, object]:
        """Return what the client may see (no server path)."""
        return {"upload_id": self.id, "name": self.name, "files": self.files, "bytes": self.bytes,
                "skipped": self.skipped,
                "created_at": self.created_at.astimezone().isoformat(timespec="seconds")}


class _Budget:
    """Running totals of one upload, raising as soon as a cap is crossed."""

    def __init__(self, limits: UploadLimits) -> None:
        self.limits = limits
        self.files = 0
        self.bytes = 0
        self.skipped = 0

    def add_file(self) -> None:
        self.files += 1
        if self.files > self.limits.max_files:
            raise UploadError(f"trop de fichiers (max {self.limits.max_files})", 413)

    def add_bytes(self, amount: int, file_total: int) -> None:
        self.bytes += amount
        if file_total > self.limits.max_file_bytes:
            raise UploadError(f"fichier trop volumineux (max {self.limits.max_file_bytes // MB} Mo)", 413)
        if self.bytes > self.limits.max_extracted_bytes:
            raise UploadError(
                f"contenu décompressé trop volumineux (max {self.limits.max_extracted_bytes // MB} Mo)", 413
            )


class UploadStore:
    """Workspaces of uploaded repositories under one base directory.

    Args:
        base_dir: Directory holding every workspace (``.auditor-uploads``), ignored by git.
        limits: Caps applied to each upload.
    """

    def __init__(self, base_dir: Path, limits: UploadLimits | None = None) -> None:
        """Create the base directory."""
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.limits = limits or UploadLimits()
        self._uploads: dict[str, UploadInfo] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ public API

    def ingest_zip(self, data: BinaryIO, filename: str) -> UploadInfo:
        """Extract a zip archive into a new workspace.

        Args:
            data: Seekable binary stream of the archive.
            filename: Name of the archive, used as repository name when it has no single root folder.

        Returns:
            The upload.

        Raises:
            UploadError: Invalid or dangerous archive, or a cap is crossed.
        """
        if not filename.lower().endswith(".zip"):
            raise UploadError("seules les archives .zip sont acceptées")
        if data.read(4) != ZIP_MAGIC:
            raise UploadError("ce fichier n'est pas une archive zip valide")
        data.seek(0)
        fallback = safe_repo_name(Path(filename.replace("\\", "/")).stem)
        return self._ingest(lambda dest, budget: self._extract_zip(data, dest, budget), fallback)

    def ingest_files(self, files: Iterable[tuple[str, BinaryIO]], name: str = "") -> UploadInfo:
        """Write the files of an uploaded folder into a new workspace.

        Args:
            files: ``(relative path, stream)`` pairs, as sent by the browser.
            name: Repository name when the files have no single root folder.

        Returns:
            The upload.

        Raises:
            UploadError: Dangerous path or a cap is crossed.
        """
        fallback = safe_repo_name(name) if name else "depot"
        return self._ingest(lambda dest, budget: self._write_files(files, dest, budget), fallback)

    def get(self, upload_id: str) -> UploadInfo | None:
        """Return an upload by id; malformed ids are never looked up."""
        if not _UPLOAD_ID.match(upload_id or ""):
            return None
        with self._lock:
            return self._uploads.get(upload_id)

    def claim(self, upload_id: str) -> UploadInfo | None:
        """Hand an upload over to an audit job: it leaves the index, so it is audited only once.

        The job deletes the workspace when it ends.
        """
        if not _UPLOAD_ID.match(upload_id or ""):
            return None
        with self._lock:
            return self._uploads.pop(upload_id, None)

    def remove(self, upload_id: str) -> bool:
        """Delete an upload and its workspace; return whether it existed."""
        with self._lock:
            info = self._uploads.pop(upload_id, None) if _UPLOAD_ID.match(upload_id or "") else None
        if info is None:
            return False
        shutil.rmtree(info.workspace, ignore_errors=True)
        logger.info("upload %s supprimé", upload_id)
        return True

    def purge_stale(self, max_age_s: float = 24 * 3600) -> int:
        """Delete workspaces left by a previous server older than ``max_age_s``; return how many.

        Only directories named like an upload id are touched.
        """
        removed = 0
        now = time.time()
        with self._lock:
            known = set(self._uploads)
        for child in self.base_dir.iterdir():
            if not child.is_dir() or not _UPLOAD_ID.match(child.name) or child.name in known:
                continue
            if now - child.stat().st_mtime >= max_age_s:
                shutil.rmtree(child, ignore_errors=True)
                removed += 1
        if removed:
            logger.info("%d upload(s) périmé(s) supprimé(s)", removed)
        return removed

    # ------------------------------------------------------------------ internals

    def _ingest(self, fill: Callable[[Path, _Budget], None], fallback_name: str) -> UploadInfo:
        """Create a workspace, fill it, pick the audit root; delete everything on failure."""
        upload_id = uuid.uuid4().hex
        workspace = self.base_dir / upload_id
        src = workspace / "src"
        src.mkdir(parents=True)
        budget = _Budget(self.limits)
        try:
            fill(src, budget)
            if budget.files == 0:
                raise UploadError("aucun fichier à auditer dans l'envoi")
            root, name = self._pick_root(src, fallback_name)
        except UploadError:
            shutil.rmtree(workspace, ignore_errors=True)
            raise
        except UnsafePathError as exc:
            shutil.rmtree(workspace, ignore_errors=True)
            raise UploadError(f"chemin refusé : {exc}") from exc
        except (OSError, zipfile.BadZipFile, EOFError, RuntimeError) as exc:
            shutil.rmtree(workspace, ignore_errors=True)
            logger.warning("upload refusé : %s", exc)
            raise UploadError("archive ou fichiers illisibles") from exc
        info = UploadInfo(id=upload_id, name=name, workspace=workspace, root=root,
                          files=budget.files, bytes=budget.bytes, skipped=budget.skipped)
        with self._lock:
            self._uploads[upload_id] = info
        logger.info("upload %s : %s, %d fichier(s), %d octet(s), %d ignoré(s)",
                    upload_id, name, info.files, info.bytes, info.skipped)
        return info

    def _destination(self, name: str, dest: Path, budget: _Budget) -> Path | None:
        """Validate one entry name; return its path, or ``None`` when it is dropped."""
        relative = safe_relative_path(name, max_depth=self.limits.max_depth)
        if any(part.lower() in DROPPED_DIRS for part in relative.parts):
            budget.skipped += 1
            return None
        return safe_join(dest, relative)

    def _extract_zip(self, data: BinaryIO, dest: Path, budget: _Budget) -> None:
        """Extract every member one by one, checking each before and while writing it."""
        with zipfile.ZipFile(data) as archive:
            members = archive.infolist()
            if len(members) > self.limits.max_files * 2:  # files + directories
                raise UploadError(f"trop d'entrées dans l'archive (max {self.limits.max_files})", 413)
            for member in members:
                if member.flag_bits & 0x1:
                    raise UploadError("archive chiffrée refusée")
                mode = member.external_attr >> 16
                if stat.S_ISLNK(mode):
                    raise UploadError("lien symbolique refusé dans l'archive")
                target = self._destination(member.filename, dest, budget)
                if target is None:
                    continue
                if member.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                budget.add_file()
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as source:
                    self._copy(source, target, budget, compressed=member.compress_size)

    def _write_files(self, files: Iterable[tuple[str, BinaryIO]], dest: Path, budget: _Budget) -> None:
        """Write uploaded files under their validated relative paths."""
        for name, stream in files:
            target = self._destination(name, dest, budget)
            if target is None:
                continue
            budget.add_file()
            target.parent.mkdir(parents=True, exist_ok=True)
            self._copy(stream, target, budget, compressed=None)

    def _copy(self, source: BinaryIO, target: Path, budget: _Budget, *, compressed: int | None) -> None:
        """Stream ``source`` into a new file, enforcing the size and ratio caps on real bytes."""
        written = 0
        try:
            handle = open(target, "xb")  # noqa: SIM115 - "x" refuses to overwrite or follow a link
        except FileExistsError as exc:
            raise UploadError("entrée en double dans l'envoi") from exc
        with handle:
            while chunk := source.read(COPY_CHUNK):
                written += len(chunk)
                budget.add_bytes(len(chunk), written)
                if (compressed is not None and written > self.limits.ratio_min_bytes
                        and written > self.limits.max_ratio * max(compressed, 1)):
                    raise UploadError("taux de compression suspect (bombe zip ?)", 413)
                handle.write(chunk)

    @staticmethod
    def _pick_root(src: Path, fallback_name: str) -> tuple[Path, str]:
        """Audit the single top folder when there is one (``repo/...``), else the whole upload.

        In the second case the folder is renamed after the repository, since the report takes its
        name from the audited folder.
        """
        children = list(src.iterdir())
        if len(children) == 1 and children[0].is_dir():
            return children[0], safe_repo_name(children[0].name, default=fallback_name)
        named = src.parent / fallback_name
        if fallback_name != src.name:
            src.rename(named)
        return named, fallback_name
