"""Tests of the path validation used by the web interface."""

import os
from pathlib import Path, PurePosixPath

import pytest

from auditor.web.paths import (
    UnsafePathError,
    resolve_allowed_dir,
    safe_join,
    safe_relative_path,
    safe_repo_name,
)


@pytest.mark.parametrize(
    "name",
    [
        "../evil.txt",
        "a/../../b",
        "a/./b",
        "/etc/passwd",
        "\\Windows\\system32",
        "C:\\Windows\\win.ini",
        "C:relative",
        "\\\\server\\share\\x",
        "a//b",
        "",
        "a\x00b",
        "a\nb",
        "CON",
        "con.txt",
        "dir/NUL.json",
        "COM1",
        "lpt9.log",
        "file.",
        "file ",
        "a/b:stream",
        "what?.txt",
        "x" * 256,
        "/".join(["d"] * 65),
    ],
)
def test_safe_relative_path_refuses(name):
    with pytest.raises(UnsafePathError):
        safe_relative_path(name)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("src/app.js", "src/app.js"),
        ("src\\win\\style.css", "src/win/style.css"),
        ("repo/", "repo"),
        ("docs/été/ünïcode.md", "docs/été/ünïcode.md"),
        (".env", ".env"),
        ("console.js", "console.js"),
        ("a/.hidden/b", "a/.hidden/b"),
    ],
)
def test_safe_relative_path_accepts(name, expected):
    assert safe_relative_path(name) == PurePosixPath(expected)


def test_safe_join_stays_inside(tmp_path):
    assert safe_join(tmp_path, PurePosixPath("a/b.txt")) == (tmp_path / "a" / "b.txt").resolve()


def test_safe_join_refuses_escaping_symlink(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    dest = tmp_path / "dest"
    dest.mkdir()
    try:
        os.symlink(outside, dest / "link", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks indisponibles sur ce système")
    with pytest.raises(UnsafePathError):
        safe_join(dest, PurePosixPath("link/x.txt"))


def test_resolve_allowed_dir(tmp_path):
    root = tmp_path / "root"
    (root / "repo" / "sub").mkdir(parents=True)
    (root / "file.txt").write_text("x")
    other = tmp_path / "other"
    other.mkdir()
    assert resolve_allowed_dir(str(root / "repo" / "sub"), [root]) == (root / "repo" / "sub").resolve()
    assert resolve_allowed_dir(str(root), [root]) == root.resolve()
    escaping = str(root / "repo" / ".." / "..")
    for bad in (str(other), str(root / "missing"), str(root / "file.txt"), escaping, ""):
        with pytest.raises(UnsafePathError):
            resolve_allowed_dir(bad, [root])


def test_resolve_allowed_dir_refuses_symlink_out_of_root(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    secret = tmp_path / "secret"
    secret.mkdir()
    try:
        os.symlink(secret, root / "link", target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks indisponibles sur ce système")
    with pytest.raises(UnsafePathError, match="hors des racines"):
        resolve_allowed_dir(str(root / "link"), [root])


def test_error_messages_do_not_echo_the_path(tmp_path):
    with pytest.raises(UnsafePathError) as excinfo:
        resolve_allowed_dir(str(tmp_path / "very-secret-name"), [Path(tmp_path / "root")])
    assert "very-secret-name" not in str(excinfo.value)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("GreenHub-AI", "GreenHub-AI"),
        ("mon dépôt (v2)", "mon-d-p-t-v2"),
        ("..", "depot"),
        ("../../etc", "etc"),
        (".hidden", "hidden"),
        ("", "depot"),
        ("CON", "depot"),
        ("a" * 100, "a" * 64),
    ],
)
def test_safe_repo_name(name, expected):
    assert safe_repo_name(name) == expected
