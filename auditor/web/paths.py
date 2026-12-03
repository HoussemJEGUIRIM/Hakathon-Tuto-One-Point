"""Path validation for the web interface: uploaded names, local folders and report names.

Every path that comes from the browser goes through this module before touching the disk.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path, PurePosixPath

WINDOWS_RESERVED_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
    | {f"COM{i}" for i in range(10)}
    | {f"LPT{i}" for i in range(10)}
)
"""Device names Windows maps to devices whatever the extension (``NUL.txt`` is ``NUL``)."""

FORBIDDEN_CHARS = frozenset('<>:"|?*')
"""Characters Windows refuses in names; ``:`` also blocks drive letters and NTFS alternate streams."""

MAX_SEGMENT_BYTES = 255
DEFAULT_MAX_DEPTH = 64
_REPO_NAME_CHARS = re.compile(r"[^A-Za-z0-9._-]+")


class UnsafePathError(ValueError):
    """A path from the client is refused."""


def safe_relative_path(name: str, *, max_depth: int = DEFAULT_MAX_DEPTH) -> PurePosixPath:
    """Validate a relative path sent by the client (zip member or uploaded file).

    Backslashes count as separators. A single trailing ``/`` (zip directory entries) is accepted.

    Args:
        name: The path as sent.
        max_depth: Maximum number of segments.

    Returns:
        The normalised relative path.

    Raises:
        UnsafePathError: Absolute path, drive letter, UNC path, ``..`` or ``.`` segment, empty segment,
            control or forbidden character, Windows device name, trailing dot or space, segment over
            255 bytes, or path too deep.
    """
    if not name or "\x00" in name:
        raise UnsafePathError("chemin vide ou octet nul")
    normalized = name.replace("\\", "/")
    if normalized.endswith("/"):
        normalized = normalized[:-1]
    if normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized):
        raise UnsafePathError("chemin absolu refusé")
    parts = normalized.split("/")
    if len(parts) > max_depth:
        raise UnsafePathError(f"arborescence trop profonde (> {max_depth} niveaux)")
    for part in parts:
        _check_segment(part)
    return PurePosixPath(*parts)


def _check_segment(part: str) -> None:
    """Refuse one unsafe path segment."""
    if part in ("", ".", ".."):
        raise UnsafePathError("segment vide, « . » ou « .. » refusé")
    if any(ord(char) < 32 or char in FORBIDDEN_CHARS for char in part):
        raise UnsafePathError("caractère interdit dans un nom")
    if part != part.rstrip(". "):
        raise UnsafePathError("nom terminé par un point ou une espace")
    if part.split(".")[0].upper().rstrip(" ") in WINDOWS_RESERVED_NAMES:
        raise UnsafePathError("nom réservé par Windows")
    if len(part.encode("utf-8")) > MAX_SEGMENT_BYTES:
        raise UnsafePathError("nom trop long")


def safe_join(root: Path, relative: PurePosixPath) -> Path:
    """Join a validated relative path to ``root`` and check the result stays inside it.

    Args:
        root: Destination directory.
        relative: Path validated by :func:`safe_relative_path`.

    Returns:
        The absolute destination path.

    Raises:
        UnsafePathError: The resolved path escapes ``root`` (for example through a symlink).
    """
    base = root.resolve()
    target = base.joinpath(*relative.parts).resolve()
    if not target.is_relative_to(base) or target == base:
        raise UnsafePathError("chemin hors du dossier de destination")
    return target


def resolve_allowed_dir(path: str, roots: Sequence[Path]) -> Path:
    """Resolve a local folder chosen by the user and check it lies under an allowed root.

    Symlinks are resolved first, so a link pointing outside the roots is refused.

    Args:
        path: Folder path as typed or picked in the browser.
        roots: Allowed root folders.

    Returns:
        The resolved folder.

    Raises:
        UnsafePathError: Empty path, missing folder, not a folder, or outside every root. The message
            never echoes the path, so it cannot leak anything about the disk.
    """
    if not path or "\x00" in path:
        raise UnsafePathError("chemin vide")
    try:
        resolved = Path(path).resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise UnsafePathError("dossier introuvable") from exc
    if not resolved.is_dir():
        raise UnsafePathError("ce n'est pas un dossier")
    for root in roots:
        try:
            if resolved.is_relative_to(root.resolve(strict=True)):
                return resolved
        except (OSError, RuntimeError):
            continue
    raise UnsafePathError("dossier hors des racines autorisées")


def safe_repo_name(name: str, *, default: str = "depot") -> str:
    """Turn any name into a safe directory name for ``reports/``.

    Args:
        name: Folder or archive name.
        default: Name used when nothing usable is left.

    Returns:
        ``[A-Za-z0-9._-]`` only, at most 64 characters, never starting with ``.`` or ``-``.
    """
    cleaned = _REPO_NAME_CHARS.sub("-", name).strip(".-")[:64].strip(".-")
    if not cleaned or cleaned.split(".")[0].upper() in WINDOWS_RESERVED_NAMES:
        return default
    return cleaned
