"""Tests of the web API: security layer, history, local folders, uploads and audit jobs."""

import io
import json
import time
import zipfile

import pytest
from fastapi.testclient import TestClient

from auditor.web import WebSettings, create_app
from auditor.web.history import run_id
from auditor.web.uploads import UploadLimits

from .conftest import FIXTURES

TOKEN = "jeton-de-test-0123456789"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def report(started="2026-12-03T10:00:00", repo="demo", partial=False):
    return {
        "meta": {"repo_name": repo, "started_at": started, "finished_at": "2026-12-03T10:05:00",
                 "providers_used": ["mammouth"], "model": "m", "llm_calls": 3, "partial": partial,
                 "partial_reason": "échéance atteinte" if partial else ""},
        "coverage": {"files_total": 9},
        "findings": {"reported": [{"rule_id": "SEC-XSS"}], "low_confidence": [],
                     "counts": {"security": {"critical": 1, "major": 0, "minor": 0}}},
    }


@pytest.fixture
def env(tmp_path):
    reports = tmp_path / "reports"
    (reports / "demo").mkdir(parents=True)
    (reports / "demo" / "findings.json").write_text(json.dumps(report()), encoding="utf-8")
    (reports / "demo" / "AUDIT.md").write_text("# Audit — demo\n", encoding="utf-8")
    (reports / "demo" / ".checkpoint").mkdir()
    (reports / "demo" / ".checkpoint" / "findings.json").write_text("{}", encoding="utf-8")
    (reports / "broken").mkdir()
    (reports / "broken" / "findings.json").write_text("pas du json", encoding="utf-8")
    root = tmp_path / "root"
    (root / "projet" / "sous-dossier").mkdir(parents=True)
    (root / "projet" / "index.html").write_text("<html><img src=a.png></html>", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    static = tmp_path / "dist"
    static.mkdir()
    (static / "index.html").write_text("<!doctype html><title>auditor</title>", encoding="utf-8")
    (static / "app.js").write_text("console.log(1)", encoding="utf-8")
    settings = WebSettings(
        reports_dir=reports,
        uploads_dir=tmp_path / "uploads",
        allowed_roots=[root],
        config_path=str(tmp_path / "absent.toml"),
        env_file=None,
        token=TOKEN,
        limits=UploadLimits(max_request_bytes=2 * 1024 * 1024),
        use_processes=False,
        static_dir=static,
        progress_every_s=0.05,
    )
    return {"settings": settings, "reports": reports, "root": root, "outside": outside, "tmp": tmp_path}


@pytest.fixture
def client(env):
    with TestClient(create_app(env["settings"]), base_url="http://127.0.0.1:8765") as test_client:
        yield test_client


def wait_job(client, job_id, timeout=60):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = client.get(f"/api/audits/{job_id}", headers=AUTH).json()
        if job["state"] not in ("queued", "running"):
            return job
        time.sleep(0.1)
    raise AssertionError("audit non terminé à temps")


# --------------------------------------------------------------------------- security layer


def test_api_requires_the_token(client):
    assert client.get("/api/history").status_code == 401
    assert client.get("/api/history", headers={"Authorization": "Bearer mauvais"}).status_code == 401
    assert client.get("/api/history", headers={"Authorization": TOKEN}).status_code == 401
    assert client.get("/api/nimporte", headers={}).status_code == 401  # même les routes inconnues
    assert client.get("/api/history", headers=AUTH).status_code == 200


def test_foreign_host_is_refused(client):
    response = client.get("/api/history", headers={**AUTH, "Host": "evil.example:8765"})
    assert response.status_code == 400
    assert client.get("/", headers={"Host": "rebind.attacker.test"}).status_code == 400


def test_foreign_origin_cannot_change_state(client):
    body = {"source": {"type": "local", "path": "x"}}
    response = client.post("/api/audits", json=body, headers={**AUTH, "Origin": "https://evil.example"})
    assert response.status_code == 403
    response = client.post("/api/audits", json=body, headers={**AUTH, "Origin": "http://localhost:5173"})
    assert response.status_code == 403  # passe le contrôle d'origine, refusé ensuite (hors racine)
    assert response.json()["detail"] == "dossier introuvable"


def test_security_headers(client):
    for response in (client.get("/api/history", headers=AUTH), client.get("/"), client.get("/api/history")):
        csp = response.headers["content-security-policy"]
        assert "script-src 'self'" in csp and "frame-ancestors 'none'" in csp and "unsafe-inline" not in csp
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["referrer-policy"] == "no-referrer"
    assert client.get("/api/history", headers=AUTH).headers["cache-control"] == "no-store"


def test_body_size_is_capped(client):
    response = client.post("/api/uploads", headers={**AUTH, "Content-Length": str(10 * 1024 * 1024)},
                           content=b"x")
    assert response.status_code == 413
    big = io.BytesIO(b"x" * (3 * 1024 * 1024))
    response = client.post("/api/uploads", headers=AUTH, files={"archive": ("a.zip", big, "application/zip")})
    assert response.status_code == 413


def test_frontend_is_served_without_token_and_falls_back_to_index(client, env):
    assert "auditor" in client.get("/").text
    assert client.get("/runs/abc").text == client.get("/").text
    assert client.get("/app.js").text == "console.log(1)"
    assert "auditor" in client.get("/../../reports/demo/findings.json").text  # jamais hors de dist


# --------------------------------------------------------------------------- history


def test_history_lists_valid_reports_only(client):
    runs = client.get("/api/history", headers=AUTH).json()
    assert [r["report_dir"] for r in runs] == ["demo"]
    run = runs[0]
    assert run["id"] == run_id("demo") and run["repo_name"] == "demo" and run["duration_s"] == 300
    assert run["counts"]["security"]["critical"] == 1 and run["reported"] == 1 and run["has_markdown"]


def test_history_detail_markdown_and_unknown_ids(client):
    identifier = run_id("demo")
    assert client.get(f"/api/history/{identifier}", headers=AUTH).json()["meta"]["repo_name"] == "demo"
    markdown = client.get(f"/api/history/{identifier}/audit.md", headers=AUTH)
    assert markdown.text.startswith("# Audit") and "attachment" in markdown.headers["content-disposition"]
    for bad in ("0" * 20, "..%2F..%2Fetc", "demo", run_id("demo/.checkpoint")):
        assert client.get(f"/api/history/{bad}", headers=AUTH).status_code == 404


def test_delete_run_removes_its_report_only(client, env):
    reports = env["reports"]
    nested = reports / "demo" / "20261204-101010"
    nested.mkdir()
    (nested / "findings.json").write_text(json.dumps(report(started="2026-12-04T10:10:10")), encoding="utf-8")
    (reports / "demo" / "notes.txt").write_text("à garder", encoding="utf-8")
    identifier = run_id("demo")

    assert client.delete(f"/api/history/{identifier}", headers=AUTH).status_code == 204
    assert not (reports / "demo" / "findings.json").exists() and not (reports / "demo" / "AUDIT.md").exists()
    assert not (reports / "demo" / ".checkpoint").exists()
    assert (reports / "demo" / "notes.txt").exists() and (nested / "findings.json").exists()
    runs = client.get("/api/history", headers=AUTH).json()
    assert [r["report_dir"] for r in runs] == ["demo/20261204-101010"]
    assert client.get(f"/api/history/{identifier}", headers=AUTH).status_code == 404
    assert client.delete(f"/api/history/{identifier}", headers=AUTH).status_code == 404


def test_delete_run_removes_an_emptied_folder(client, env):
    assert client.delete(f"/api/history/{run_id('demo')}", headers=AUTH).status_code == 204
    assert not (env["reports"] / "demo").exists() and env["reports"].is_dir()


def test_delete_run_is_guarded(client, env):
    for bad in ("..%2F..%2Fetc", "demo", run_id("demo/.checkpoint"), run_id("broken")):
        assert client.delete(f"/api/history/{bad}", headers=AUTH).status_code == 404
    assert client.delete(f"/api/history/{run_id('demo')}").status_code == 401
    response = client.delete(f"/api/history/{run_id('demo')}", headers={**AUTH, "Origin": "https://evil.example"})
    assert response.status_code == 403
    assert (env["reports"] / "demo" / "findings.json").exists()


def test_delete_run_refused_while_an_audit_writes_there(env):
    from auditor.web.jobs import AuditRequest

    app = create_app(env["settings"])
    with TestClient(app, base_url="http://127.0.0.1:8765") as test_client:
        job = app.state.jobs.submit(
            AuditRequest(repo_path=env["root"], repo_name="x", source="local", use_llm=False)
        )
        job.out_dir = env["reports"] / "demo"
        if job.state.value in ("queued", "running"):
            response = test_client.delete(f"/api/history/{run_id('demo')}", headers=AUTH)
            assert response.status_code == 409
            assert (env["reports"] / "demo" / "findings.json").exists()
        app.state.jobs.cancel(job.id)


# --------------------------------------------------------------------------- local folders


def test_browse_roots_and_sub_folders(client, env):
    roots = client.get("/api/fs", headers=AUTH).json()
    assert [d["path"] for d in roots["dirs"]] == [str(env["root"].resolve())]
    listing = client.get("/api/fs", params={"path": roots["dirs"][0]["path"]}, headers=AUTH).json()
    assert [d["name"] for d in listing["dirs"]] == ["projet"] and listing["parent"] is None
    sub = client.get("/api/fs", params={"path": listing["dirs"][0]["path"]}, headers=AUTH).json()
    assert [d["name"] for d in sub["dirs"]] == ["sous-dossier"]
    assert sub["parent"] == str(env["root"].resolve())


def test_browse_outside_roots_is_refused(client, env):
    for path in (str(env["outside"]), str(env["root"] / ".." / "outside"), "C:\\Windows", "/etc"):
        response = client.get("/api/fs", params={"path": path}, headers=AUTH)
        assert response.status_code == 403
    body = {"source": {"type": "local", "path": str(env["outside"])}}
    assert client.post("/api/audits", json=body, headers=AUTH).status_code == 403


# --------------------------------------------------------------------------- audits


def test_audit_local_folder_end_to_end(client, env):
    body = {"source": {"type": "local", "path": str(env["root"] / "projet")}, "use_llm": False,
            "axes": ["accessibility"]}
    created = client.post("/api/audits", json=body, headers=AUTH)
    assert created.status_code == 202
    job = wait_job(client, created.json()["id"])
    assert job["state"] == "done", job
    assert job["report_id"] and job["repo_name"] == "projet"
    run = client.get(f"/api/history/{job['report_id']}", headers=AUTH).json()
    assert run["meta"]["repo_name"] == "projet"
    assert any(f["rule_id"].startswith("A11Y") for f in run["findings"]["reported"])
    dirs = [r["report_dir"] for r in client.get("/api/history", headers=AUTH).json()]
    assert any(d.startswith("projet/") for d in dirs)  # reports/<repo>/<horodatage>/


def test_audit_uploaded_zip_end_to_end(client, env):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for path in (FIXTURES / "mini_repo").rglob("*"):
            if path.is_file():
                archive.write(path, f"mini_repo/{path.relative_to(FIXTURES / 'mini_repo').as_posix()}")
        archive.writestr("mini_repo/.git/config", "[core]\n\tfsmonitor = calc.exe\n")
    buffer.seek(0)
    uploaded = client.post("/api/uploads", headers=AUTH, files={"archive": ("mini.zip", buffer, "x/y")})
    assert uploaded.status_code == 201, uploaded.text
    info = uploaded.json()
    assert info["name"] == "mini_repo" and info["skipped"] == 1 and "root" not in info

    body = {"source": {"type": "upload", "upload_id": info["upload_id"]}, "use_llm": False}
    job = wait_job(client, client.post("/api/audits", json=body, headers=AUTH).json()["id"])
    assert job["state"] == "done", job
    run = client.get(f"/api/history/{job['report_id']}", headers=AUTH).json()
    assert run["findings"]["reported"]
    assert not any((env["tmp"] / "uploads").iterdir())  # fichiers envoyés supprimés après l'audit
    again = client.post("/api/audits", json=body, headers=AUTH)
    assert again.status_code == 404  # un envoi ne s'audite qu'une fois


def test_folder_upload_with_paths(client):
    files = [("files", ("index.html", io.BytesIO(b"<img src=a.png>"), "text/html")),
             ("files", ("app.js", io.BytesIO(b"eval(x)"), "text/javascript"))]
    data = {"paths": ["site/index.html", "site/js/app.js"]}
    response = client.post("/api/uploads", headers=AUTH, files=files, data=data)
    assert response.status_code == 201 and response.json()["name"] == "site"
    data = {"paths": ["site/index.html", "../evil.js"]}
    files = [("files", (name, io.BytesIO(b"x"), "text/plain")) for name in "ab"]
    response = client.post("/api/uploads", headers=AUTH, files=files, data=data)
    assert response.status_code == 400 and "chemin refusé" in response.json()["detail"]


def test_bad_audit_requests(client):
    for body in ({"source": {"type": "upload", "upload_id": "../../x"}},
                 {"source": {"type": "ftp", "path": "x"}},
                 {"source": {"type": "local", "path": "x"}, "max_llm_calls": -5},
                 {"source": {"type": "local", "path": "x"}, "axes": ["inconnu"]}):
        assert client.post("/api/audits", json=body, headers=AUTH).status_code == 422
    assert client.get("/api/audits/" + "f" * 32, headers=AUTH).status_code == 404
    assert client.get("/api/audits/..%2F..%2Fetc", headers=AUTH).status_code == 404


def test_healthz_needs_no_token_and_reveals_nothing(client):
    response = client.get("/healthz")
    assert response.status_code == 200 and response.json() == {"status": "ok"}


def test_allowed_host_for_reverse_proxy(env):
    env["settings"].extra_hosts = ["audit.example.org"]
    with TestClient(create_app(env["settings"]), base_url="https://audit.example.org") as proxied:
        assert proxied.get("/api/history", headers=AUTH).status_code == 200
        response = proxied.post("/api/audits", json={"source": {"type": "local", "path": "x"}},
                                headers={**AUTH, "Origin": "https://audit.example.org"})
        assert response.status_code == 403 and response.json()["detail"] == "dossier introuvable"
        assert proxied.get("/api/history", headers={**AUTH, "Host": "other.example.org"}).status_code == 400


def test_serve_refuses_a_short_fixed_token(tmp_path, monkeypatch):
    from auditor.cli import build_parser, serve_command

    monkeypatch.setenv("AUDITOR_WEB_TOKEN", "court")
    args = build_parser().parse_args(["--env-file", str(tmp_path / "absent.env"), "serve"])
    out = io.StringIO()
    assert serve_command(args, out=out) == 2
    assert "32 caractères" in out.getvalue() and "court" not in out.getvalue()


def test_cancel_queued_job(env):
    app = create_app(env["settings"])
    jobs = app.state.jobs
    from auditor.web.jobs import AuditRequest

    job = jobs.submit(AuditRequest(repo_path=env["root"], repo_name="x", source="local", use_llm=False))
    assert jobs.cancel(job.id) and job.state.value == "cancelled"
    assert not jobs.cancel(job.id)
