"""Logging setup: levelled logs on the console and in a rotating file, with secrets always masked."""

from __future__ import annotations

import asyncio
import logging
import logging.handlers
import sys
from pathlib import Path
from typing import TextIO

from auditor.detectors.security import mask_secrets

LEVELS = ("debug", "info", "warning", "error")
DEFAULT_LOG_FILE = Path("logs") / "auditor.log"
CONSOLE_FORMAT = "%(asctime)s %(levelname)-7s %(name)s — %(message)s"
FILE_FORMAT = "%(asctime)s.%(msecs)03d %(levelname)-7s [%(task)s] %(name)s — %(message)s"
DATE_FORMAT = "%H:%M:%S"
FILE_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"
_MANAGED = "_auditor_handler"
# Noisy third-party loggers; httpcore at DEBUG would also describe every request header.
_QUIET = ("httpx", "httpcore", "asyncio")


class SecretMaskingFormatter(logging.Formatter):
    """Formatter masking any secret in the final line, tracebacks included."""

    def format(self, record: logging.LogRecord) -> str:
        """Format the record, then mask every detectable secret."""
        if not hasattr(record, "task"):
            record.task = _task_name()
        return mask_secrets(super().format(record))


def _task_name() -> str:
    """Return the current asyncio task name (e.g. ``llm-mammouth-0``), or ``-`` outside a task."""
    try:
        task = asyncio.current_task()
    except RuntimeError:
        return "-"
    return task.get_name() if task is not None else "-"


def setup_logging(
    level: str = "warning",
    log_file: str | Path | None = DEFAULT_LOG_FILE,
    *,
    file_level: str = "debug",
    stream: TextIO | None = None,
) -> Path | None:
    """Configure the ``auditor`` loggers.

    The console shows ``level`` and above; the file keeps everything from ``file_level``, so a
    run can be investigated afterwards even when the console was quiet. Calling it again replaces
    the previous configuration.

    Args:
        level: Console level: ``debug``, ``info``, ``warning`` or ``error``.
        log_file: Rotating log file (5 MB × 3); ``None`` disables it.
        file_level: Level of the log file.
        stream: Console stream; defaults to ``sys.stderr`` so that command output stays clean.

    Returns:
        The log file path, or ``None`` if the file could not be opened or was disabled.
    """
    root = logging.getLogger("auditor")
    for handler in [h for h in root.handlers if getattr(h, _MANAGED, False)]:
        root.removeHandler(handler)
        handler.close()

    console = logging.StreamHandler(stream or sys.stderr)
    console.setLevel(_level(level))
    console.setFormatter(SecretMaskingFormatter(CONSOLE_FORMAT, DATE_FORMAT))
    setattr(console, _MANAGED, True)
    root.addHandler(console)

    path: Path | None = None
    if log_file is not None:
        path = Path(log_file)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            file_handler = logging.handlers.RotatingFileHandler(
                path, maxBytes=5_000_000, backupCount=3, encoding="utf-8"
            )
        except OSError as exc:
            root.warning("journal %s impossible à ouvrir : %s", path, exc)
            path = None
        else:
            file_handler.setLevel(_level(file_level))
            file_handler.setFormatter(SecretMaskingFormatter(FILE_FORMAT, FILE_DATE_FORMAT))
            setattr(file_handler, _MANAGED, True)
            root.addHandler(file_handler)

    levels = [_level(level)] + ([_level(file_level)] if path else [])
    root.setLevel(min(levels))
    root.propagate = False
    for name in _QUIET:
        logging.getLogger(name).setLevel(logging.WARNING)
    return path


def _level(name: str) -> int:
    """Return the numeric level of ``debug``, ``info``, ``warning`` or ``error``."""
    value = logging.getLevelName(name.upper())
    if not isinstance(value, int):
        raise ValueError(f"niveau de log inconnu : {name} (attendu : {', '.join(LEVELS)})")
    return value
