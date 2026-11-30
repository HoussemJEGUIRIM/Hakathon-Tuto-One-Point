"""Tests of the repository explorer on the ``mini_repo`` fixture."""

import asyncio
import io
import threading
import time

import pytest

from auditor.cli import explore_command
from auditor.explore import ExploreError, ExploreOptions, FileKind, RepoExplorer
from auditor.explore.models import format_size


@pytest.fixture
async def inventory(mini_repo):
    """Provide the inventory of the ``mini_repo`` fixture."""
    return await RepoExplorer().explore(mini_repo)


async def test_classification_of_mini_repo(inventory):
    kinds = {f.path: f.kind for f in inventory.files}
    assert kinds["index.html"] is FileKind.MARKUP
    assert kinds["templates/cart.php"] is FileKind.MARKUP
    assert kinds["api/orders.php"] is FileKind.SCRIPT
    assert kinds["server.js"] is FileKind.SCRIPT
    assert kinds["styles.css"] is FileKind.STYLE
    assert kinds[".env"] is FileKind.CONFIG
    assert kinds["package.json"] is FileKind.MANIFEST
    assert kinds["assets/hero.png"] is FileKind.IMAGE
    assert kinds["README.md"] is FileKind.DOC


async def test_files_are_sorted_with_posix_paths(inventory):
    paths = [f.path for f in inventory.files]
    assert paths == sorted(paths)
    assert all("\\" not in p for p in paths)


async def test_vendored_dir_is_recorded_but_never_read(inventory):
    assert not any(f.path.startswith("node_modules/") for f in inventory.files)
    (skipped,) = inventory.skipped_dirs
    assert skipped.path == "node_modules" and skipped.reason == "vendored"
    assert skipped.file_count == 2
    assert skipped.size_bytes == len('{"name": "lodash"}') + len("module.exports = {};\n" * 50)


async def test_git_dir_is_ignored(inventory):
    assert not any(f.path.startswith(".git/") for f in inventory.files)


async def test_binary_files_have_metadata_only(inventory):
    image = inventory.get("assets/hero.png")
    assert image.size_bytes > 2 * 1024 * 1024
    assert (image.is_text, image.content, image.sha1) == (False, None, None)


async def test_text_file_content_and_hash(inventory):
    server = inventory.get("server.js")
    assert server.is_text and server.language == "javascript"
    assert server.content.startswith("const express = require('express');")
    assert server.line_count == 15
    assert len(server.sha1) == 40


async def test_crlf_is_normalised(inventory):
    crlf = inventory.get("src/crlf.js")
    assert crlf.content == "const a = 1;\nconst b = 2;\n"
    assert crlf.line_count == 2


async def test_latin1_fallback(inventory):
    assert inventory.get("docs/legacy.txt").content == "Café crème\n"


async def test_minified_file_is_flagged(inventory):
    assert inventory.get("public/vendor.min.js").is_minified
    assert not inventory.get("server.js").is_minified


async def test_manifest_is_parsed(inventory):
    (manifest,) = inventory.manifests
    assert manifest.path == "package.json"
    assert manifest.dependencies["moment"] == "^2.29.1"
    assert manifest.dev_dependencies == {"nodemon": "^2.0.0"}
    assert not manifest.has_lockfile


async def test_stats(inventory):
    stats = inventory.stats()
    assert stats["files"] == len(inventory.files)
    assert stats["by_kind"]["image"]["files"] == 1
    assert stats["minified"] == 1 and stats["errors"] == 0 and stats["skipped_dirs"] == 1


async def test_utf8_bom_is_stripped(tmp_path):
    (tmp_path / "bom.js").write_bytes(b"\xef\xbb\xbfconst x = 1;\n")
    inventory = await RepoExplorer().explore(tmp_path)
    assert inventory.get("bom.js").content == "const x = 1;\n"


async def test_nul_byte_marks_text_extension_as_binary(tmp_path):
    (tmp_path / "data.json").write_bytes(b'{"a": 1}\x00\x01\x02')
    file = (await RepoExplorer().explore(tmp_path)).get("data.json")
    assert file.kind is FileKind.BINARY and file.content is None


async def test_large_text_file_keeps_metadata_only(mini_repo):
    inventory = await RepoExplorer(ExploreOptions(max_text_bytes=200)).explore(mini_repo)
    server = inventory.get("server.js")
    assert server.size_bytes > 200
    assert server.too_large and server.is_text and server.content is None
    assert inventory.get(".env").size_bytes <= 200
    assert inventory.get(".env").content is not None  # small files are still read


async def test_read_error_is_reported_and_exploration_continues(mini_repo, monkeypatch):
    explorer = RepoExplorer()
    original = explorer._read_sync

    def flaky(entry):
        """Fail on one file, read the others normally."""
        if entry.path == "server.js":
            raise PermissionError("accès refusé")
        return original(entry)

    monkeypatch.setattr(explorer, "_read_sync", flaky)
    inventory = await explorer.explore(mini_repo)
    assert inventory.get("server.js").error == "PermissionError: accès refusé"
    assert inventory.get("app.js").content is not None


async def test_files_are_yielded_as_soon_as_read(mini_repo, monkeypatch):
    explorer = RepoExplorer()
    original = explorer._read_sync

    def slow_on_readme(entry):
        """Make the first file in path order the slowest to read."""
        if entry.path == ".env":
            time.sleep(0.3)
        return original(entry)

    monkeypatch.setattr(explorer, "_read_sync", slow_on_readme)
    walk = await explorer.walk(mini_repo)
    assert walk.entries[0].path == ".env"
    order = [file.path async for file in explorer.iter_files(walk)]
    assert order[-1] == ".env"  # completion order, not path order
    assert sorted(order) == [e.path for e in walk.entries]


async def test_read_concurrency_is_bounded(mini_repo, monkeypatch):
    explorer = RepoExplorer(ExploreOptions(read_concurrency=3))
    original = explorer._read_sync
    lock = threading.Lock()
    current = peak = 0

    def tracked(entry):
        """Record how many reads run at the same time."""
        nonlocal current, peak
        with lock:
            current += 1
            peak = max(peak, current)
        time.sleep(0.02)
        with lock:
            current -= 1
        return original(entry)

    monkeypatch.setattr(explorer, "_read_sync", tracked)
    await explorer.explore(mini_repo)
    assert 1 < peak <= 3


async def test_breaking_early_cancels_pending_reads(mini_repo):
    explorer = RepoExplorer(ExploreOptions(read_concurrency=1))
    walk = await explorer.walk(mini_repo)
    async for _file in explorer.iter_files(walk):
        break
    await asyncio.sleep(0)  # no hang, no "task was destroyed" warning


async def test_symlinks_are_not_followed(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("hors dépôt", encoding="utf-8")
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "a.js").write_text("1\n", encoding="utf-8")
    try:
        (repo / "link").symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("création de lien symbolique non autorisée sur cette machine")
    inventory = await RepoExplorer().explore(repo)
    assert [f.path for f in inventory.files] == ["a.js"]


async def test_missing_repository():
    with pytest.raises(ExploreError, match="introuvable"):
        await RepoExplorer().explore("nexiste/pas")


async def test_tree_summary(inventory):
    tree = inventory.tree_summary()
    lines = tree.split("\n")
    assert "api/" in lines and "  orders.php" in lines
    assert any(line.startswith("node_modules/ (non lu : 2 fichiers") for line in lines)
    assert lines.index("api/") < lines.index("index.html")  # directories first
    truncated = inventory.tree_summary(max_lines=3).split("\n")
    assert len(truncated) == 4 and truncated[-1].startswith("… (")


@pytest.mark.parametrize(
    "size, expected",
    [(0, "0 o"), (1023, "1023 o"), (1024, "1.0 Ko"), (5 * 1024 * 1024, "5.0 Mo"), (3 * 1024**3, "3.0 Go")],
)
def test_format_size(size, expected):
    assert format_size(size) == expected


async def test_explore_command(mini_repo):
    out = io.StringIO()
    assert await explore_command(str(mini_repo), out=out) == 0
    text = out.getvalue()
    assert "markup" in text and "image" in text
    assert "node_modules  2 fichiers" in text
    assert "package.json (npm) : 5 dépendances, 1 de dev, lockfile : non" in text
    assert "minifiés : 1" in text


async def test_explore_command_missing_repo(tmp_path):
    out = io.StringIO()
    assert await explore_command(str(tmp_path / "absent"), out=out) == 2
    assert "introuvable" in out.getvalue()
