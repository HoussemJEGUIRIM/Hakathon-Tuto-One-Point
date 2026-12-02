"""Atomic report writing, and the optional commit of the report directory."""

from __future__ import annotations

import asyncio
import os
import subprocess
from collections.abc import Sequence
from pathlib import Path

from auditor.report.models import AuditReport
from auditor.report.renderers import JsonRenderer, MarkdownRenderer, Renderer


def atomic_write(path: Path, text: str) -> None:
    """Write ``text`` to a temporary file then rename it: a crash never leaves a truncated file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


class ReportWriter:
    """Render and write the report files.

    Args:
        out_dir: Output directory, e.g. ``reports/<repo>``.
        renderers: Formats to write; Markdown and JSON by default.
    """

    def __init__(self, out_dir: str | Path, renderers: Sequence[Renderer] | None = None) -> None:
        """Store the output directory and the renderers."""
        self.out_dir = Path(out_dir)
        self.renderers = list(renderers) if renderers is not None else [MarkdownRenderer(), JsonRenderer()]

    def write_sync(self, report: AuditReport) -> list[Path]:
        """Render and write every file without awaiting: safe inside a ``finally`` during cancellation."""
        paths = []
        for renderer in self.renderers:
            path = self.out_dir / renderer.filename
            atomic_write(path, renderer.render(report))
            paths.append(path)
        return paths

    async def write(self, report: AuditReport) -> list[Path]:
        """Render and write every file in a worker thread."""
        return await asyncio.to_thread(self.write_sync, report)


def git_commit_reports(out_dir: Path, message: str, cwd: Path | None = None) -> str:
    """Commit only ``out_dir`` (never pushes).

    Args:
        out_dir: Report directory to commit.
        message: Commit message.
        cwd: Repository holding the reports; defaults to the current directory.

    Returns:
        A short status message.
    """
    try:
        subprocess.run(["git", "add", "--", str(out_dir)], cwd=cwd, check=True, capture_output=True)
        result = subprocess.run(
            ["git", "commit", "-m", message, "--", str(out_dir)], cwd=cwd, capture_output=True, text=True
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        return f"commit impossible : {exc}"
    if result.returncode != 0:
        detail = (result.stdout + result.stderr).strip().splitlines()
        return f"commit non effectué : {detail[-1] if detail else 'erreur git'}"
    return "rapport commité (pense à pousser avant 17h)"
