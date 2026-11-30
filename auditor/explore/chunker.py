"""Split text files into overlapping chunks sized for a small (4B) model."""

from __future__ import annotations

from auditor.explore.models import Chunk, SourceFile

TRUNCATION_MARK = " …[tronqué]"


class Chunker:
    """Line-based chunker with overlap and a preference for cutting at blank lines.

    Args:
        max_lines: Maximum lines per chunk.
        max_chars: Maximum characters per chunk (a single longer line is truncated).
        overlap: Lines repeated at the start of the next chunk.
        soft_window: How far back from the hard limit a blank line is looked for.
    """

    def __init__(self, max_lines: int = 120, max_chars: int = 6000, overlap: int = 10,
                 soft_window: int = 20) -> None:
        """Validate and store the chunking parameters."""
        if max_lines < 1 or max_chars < 1:
            raise ValueError("max_lines et max_chars doivent être >= 1")
        if not 0 <= overlap < max_lines:
            raise ValueError("overlap doit être compris entre 0 et max_lines - 1")
        self.max_lines = max_lines
        self.max_chars = max_chars
        self.overlap = overlap
        self.soft_window = soft_window

    def split(self, file: SourceFile) -> list[Chunk]:
        """Split a file into chunks.

        Binary, too large, minified and unreadable files produce no chunk.

        Args:
            file: File with its decoded content.

        Returns:
            Chunks in file order; consecutive chunks share ``overlap`` lines.
        """
        if not file.content or not file.is_text or file.is_minified or file.too_large:
            return []
        lines = file.content.split("\n")
        if file.content.endswith("\n"):
            lines.pop()
        total = len(lines)
        chunks: list[Chunk] = []
        start = 0
        while start < total:
            end = self._hard_end(lines, start)
            if end < total:
                end = self._soft_end(lines, start, end)
            chunks.append(self._make_chunk(file, lines, start, end))
            if end >= total:
                break
            start = max(end - self.overlap, start + 1)
        return chunks

    def _hard_end(self, lines: list[str], start: int) -> int:
        """Return the exclusive end index allowed by ``max_lines`` and ``max_chars``."""
        end = start
        chars = 0
        while end < len(lines) and end - start < self.max_lines:
            size = min(len(lines[end]), self.max_chars) + 1
            if end > start and chars + size > self.max_chars:
                break
            chars += size
            end += 1
        return end

    def _soft_end(self, lines: list[str], start: int, end: int) -> int:
        """Move ``end`` back to just after a blank line found within ``soft_window`` lines."""
        lowest = max(start + 1, end - self.soft_window)
        for index in range(end - 1, lowest - 1, -1):
            if not lines[index].strip():
                return index + 1
        return end

    def _make_chunk(self, file: SourceFile, lines: list[str], start: int, end: int) -> Chunk:
        """Build the chunk covering ``lines[start:end]``, truncating oversized lines."""
        text = "\n".join(
            line if len(line) <= self.max_chars else line[: self.max_chars] + TRUNCATION_MARK
            for line in lines[start:end]
        )
        return Chunk(
            id=f"{file.path}:{start + 1}-{end}",
            path=file.path,
            kind=file.kind,
            start_line=start + 1,
            end_line=end,
            text=text,
        )
