"""Tests of the chunker."""

import pytest

from auditor.explore.chunker import TRUNCATION_MARK, Chunker
from auditor.explore.models import FileKind, SourceFile


def text_file(content, path="src/app.js", **overrides):
    """Return a text source file with the given content."""
    values = dict(path=path, kind=FileKind.SCRIPT, size_bytes=len(content), is_text=True,
                  content=content, line_count=content.count("\n"))
    values.update(overrides)
    return SourceFile(**values)


def numbered_lines(count):
    """Return ``count`` lines whose text is their own line number."""
    return "".join(f"line {i}\n" for i in range(1, count + 1))


def test_small_file_is_one_chunk():
    chunks = Chunker().split(text_file("a\nb\nc\n"))
    assert len(chunks) == 1
    chunk = chunks[0]
    assert (chunk.start_line, chunk.end_line, chunk.text) == (1, 3, "a\nb\nc")
    assert chunk.id == "src/app.js:1-3"
    assert chunk.kind is FileKind.SCRIPT


def test_file_without_trailing_newline():
    chunks = Chunker().split(text_file("a\nb"))
    assert (chunks[0].end_line, chunks[0].text) == (2, "a\nb")


def test_long_file_chunks_respect_limits_overlap_and_cover_all_lines():
    chunker = Chunker(max_lines=50, max_chars=10_000, overlap=5, soft_window=0)
    chunks = chunker.split(text_file(numbered_lines(200)))
    assert chunks[0].start_line == 1 and chunks[-1].end_line == 200
    for previous, current in zip(chunks, chunks[1:], strict=False):
        assert current.start_line == previous.end_line - 5 + 1  # 5 lines of overlap
    for chunk in chunks:
        lines = chunk.text.split("\n")
        assert len(lines) == chunk.end_line - chunk.start_line + 1 <= 50
        assert lines[0] == f"line {chunk.start_line}"  # line numbers match the content
        assert lines[-1] == f"line {chunk.end_line}"


def test_max_chars_limits_chunk_size():
    chunker = Chunker(max_lines=1000, max_chars=100, overlap=0)
    chunks = chunker.split(text_file("x" * 19 + "\n" * 1 + ("y" * 19 + "\n") * 20))
    assert len(chunks) > 1
    assert all(len(chunk.text) <= 100 for chunk in chunks)


def test_soft_boundary_cuts_after_blank_line():
    content = "".join(f"a{i}\n" for i in range(1, 9)) + "\n" + "".join(f"b{i}\n" for i in range(1, 20))
    chunker = Chunker(max_lines=12, max_chars=10_000, overlap=0, soft_window=5)
    first = chunker.split(text_file(content))[0]
    assert first.end_line == 9  # the blank line, instead of the hard limit at 12


def test_oversized_line_is_truncated():
    chunker = Chunker(max_chars=50)
    chunks = chunker.split(text_file("short\n" + "z" * 500 + "\nend\n"))
    texts = "\n".join(chunk.text for chunk in chunks)
    assert "z" * 50 + TRUNCATION_MARK in texts
    assert "z" * 51 not in texts
    assert chunks[-1].end_line == 3


@pytest.mark.parametrize(
    "overrides",
    [
        {"content": None},
        {"is_text": False},
        {"is_minified": True},
        {"too_large": True},
    ],
)
def test_unchunkable_files(overrides):
    file = text_file("a\nb\n").model_copy(update=overrides)
    assert Chunker().split(file) == []


def test_empty_file():
    assert Chunker().split(text_file("")) == []


def test_single_empty_line():
    (chunk,) = Chunker().split(text_file("\n"))
    assert (chunk.start_line, chunk.end_line, chunk.text) == (1, 1, "")


def test_numbered_output():
    chunker = Chunker(max_lines=5, overlap=0, soft_window=0)
    chunk = chunker.split(text_file(numbered_lines(12)))[1]
    assert chunk.numbered().split("\n")[0] == " 6| line 6"
    assert chunk.numbered().split("\n")[-1] == "10| line 10"


def test_invalid_parameters():
    with pytest.raises(ValueError):
        Chunker(max_lines=10, overlap=10)
    with pytest.raises(ValueError):
        Chunker(max_lines=0)
