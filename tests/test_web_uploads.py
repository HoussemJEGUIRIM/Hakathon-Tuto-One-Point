"""Tests of the secure ingestion of uploaded repositories (zip archives and folders)."""

import io
import stat
import zipfile

import pytest

from auditor.web.uploads import UploadError, UploadLimits, UploadStore


def make_zip(entries, *, compression=zipfile.ZIP_DEFLATED):
    """Build an in-memory zip from ``(name, bytes)`` pairs or prepared ``ZipInfo`` pairs."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression) as archive:
        for name, data in entries:
            archive.writestr(name, data)
    buffer.seek(0)
    return buffer


@pytest.fixture
def store(tmp_path):
    return UploadStore(tmp_path / "uploads")


def workspaces(store):
    return [p for p in store.base_dir.iterdir()]


def test_zip_with_single_root_folder(store):
    info = store.ingest_zip(make_zip([("monrepo/app.js", b"x"), ("monrepo/src/a.py", b"y")]), "archive.zip")
    assert info.name == "monrepo" and info.files == 2
    assert (info.root / "src" / "a.py").read_bytes() == b"y"
    assert store.get(info.id) is info
    assert "workspace" not in info.public() and str(info.root) not in str(info.public())


def test_zip_without_root_folder_is_named_after_the_archive(store):
    info = store.ingest_zip(make_zip([("app.js", b"x"), ("b.css", b"y")]), "Mon Projet.zip")
    assert info.name == "Mon-Projet" and info.root.name == "Mon-Projet"
    assert (info.root / "app.js").is_file()


@pytest.mark.parametrize("evil", ["../evil.txt", "a/../../evil.txt", "/abs.txt", "C:/win.txt", "CON.txt"])
def test_zip_slip_is_refused_and_nothing_is_left(store, tmp_path, evil):
    with pytest.raises(UploadError, match="chemin refusé"):
        store.ingest_zip(make_zip([("ok.txt", b"x"), (evil, b"pwned")]), "a.zip")
    assert workspaces(store) == []
    assert not (tmp_path / "evil.txt").exists()


def test_zip_backslash_traversal_is_refused(store):
    with pytest.raises(UploadError):
        store.ingest_zip(make_zip([("..\\..\\evil.txt", b"x")]), "a.zip")


def test_symlink_member_is_refused(store):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        link = zipfile.ZipInfo("repo/link")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive.writestr(link, "/etc/passwd")
    buffer.seek(0)
    with pytest.raises(UploadError, match="lien symbolique"):
        store.ingest_zip(buffer, "a.zip")
    assert workspaces(store) == []


def test_zip_bomb_ratio_is_refused(tmp_path):
    store = UploadStore(tmp_path / "u", UploadLimits(ratio_min_bytes=1024, max_ratio=50))
    with pytest.raises(UploadError, match="compression") as excinfo:
        store.ingest_zip(make_zip([("bomb.txt", b"\0" * 5_000_000)]), "a.zip")
    assert excinfo.value.status_code == 413
    assert workspaces(store) == []


def test_total_extracted_size_is_capped_on_real_bytes(tmp_path):
    store = UploadStore(tmp_path / "u", UploadLimits(max_extracted_bytes=100_000, max_ratio=1e9))
    entries = [(f"f{i}.txt", bytes(range(256)) * 200) for i in range(5)]  # 5 × 51 200 octets
    with pytest.raises(UploadError, match="trop volumineux"):
        store.ingest_zip(make_zip(entries, compression=zipfile.ZIP_STORED), "a.zip")


def test_too_many_files(tmp_path):
    store = UploadStore(tmp_path / "u", UploadLimits(max_files=3))
    with pytest.raises(UploadError, match="trop de fichiers"):
        store.ingest_zip(make_zip([(f"f{i}.txt", b"x") for i in range(4)]), "a.zip")


def test_fake_zip_and_wrong_extension(store):
    with pytest.raises(UploadError, match="pas une archive zip"):
        store.ingest_zip(io.BytesIO(b"MZ\x90\x00 not a zip"), "a.zip")
    with pytest.raises(UploadError, match=".zip"):
        store.ingest_zip(make_zip([("a.txt", b"x")]), "a.tar.gz")


def test_duplicate_entries_are_refused(store):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("a.txt", b"1")
        with pytest.warns(UserWarning):
            archive.writestr("a.txt", b"2")
    buffer.seek(0)
    with pytest.raises(UploadError, match="double"):
        store.ingest_zip(buffer, "a.zip")


def test_vcs_directories_are_dropped(store):
    entries = [("repo/app.js", b"x"), ("repo/.git/config", b"[core]\nfsmonitor = calc.exe"),
               ("repo/.git/hooks/pre-commit", b"rm -rf /"), ("repo/sub/.svn/entries", b"x")]
    info = store.ingest_zip(make_zip(entries), "a.zip")
    assert info.files == 1 and info.skipped == 3
    assert not (info.root / ".git").exists() and not (info.root / "sub" / ".svn").exists()


def test_empty_upload_is_refused(store):
    with pytest.raises(UploadError, match="aucun fichier"):
        store.ingest_zip(make_zip([("repo/.git/config", b"x")]), "a.zip")


def test_folder_upload(store):
    files = [("site/index.html", io.BytesIO(b"<html>")), ("site/js/app.js", io.BytesIO(b"x"))]
    info = store.ingest_files(files)
    assert info.name == "site" and info.files == 2
    assert (info.root / "js" / "app.js").read_bytes() == b"x"


def test_folder_upload_traversal_and_size(tmp_path):
    store = UploadStore(tmp_path / "u", UploadLimits(max_file_bytes=10))
    with pytest.raises(UploadError, match="chemin refusé"):
        store.ingest_files([("../../evil.js", io.BytesIO(b"x"))])
    with pytest.raises(UploadError, match="trop volumineux"):
        store.ingest_files([("big.bin", io.BytesIO(b"x" * 11))])
    assert workspaces(store) == []


def test_claim_remove_and_ids(store):
    info = store.ingest_files([("a/b.txt", io.BytesIO(b"x"))])
    assert store.get("../../etc") is None and store.claim("nope") is None
    assert store.claim(info.id) is info and store.get(info.id) is None
    other = store.ingest_files([("a/b.txt", io.BytesIO(b"x"))])
    assert store.remove(other.id) and not other.workspace.exists()


def test_purge_stale_only_touches_upload_dirs(store):
    keep = store.base_dir / "not-an-upload"
    keep.mkdir()
    stale = store.base_dir / ("a" * 32)
    stale.mkdir()
    assert store.purge_stale(max_age_s=0) == 1
    assert keep.exists() and not stale.exists()
