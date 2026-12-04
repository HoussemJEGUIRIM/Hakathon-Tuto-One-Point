"""FastAPI application of the web interface: history, local folders, uploads and audit jobs."""

from __future__ import annotations

import asyncio
import logging
import re
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any, Literal

import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field
from starlette.datastructures import UploadFile

from auditor import __version__
from auditor.config import ConfigError, Settings
from auditor.models import Axis
from auditor.web.history import HistoryIndex
from auditor.web.jobs import AuditRequest, JobManager
from auditor.web.paths import UnsafePathError, resolve_allowed_dir, safe_repo_name
from auditor.web.security import SecurityMiddleware
from auditor.web.uploads import UploadError, UploadLimits, UploadStore

logger = logging.getLogger(__name__)

DEFAULT_STATIC_DIR = Path(__file__).resolve().parents[2] / "frontend" / "dist"
MAX_LISTED_DIRS = 1000
_RUN_ID = re.compile(r"^[0-9a-f]{20}$")
_JOB_ID = re.compile(r"^[0-9a-f]{32}$")


@dataclass
class WebSettings:
    """Settings of the web server.

    Attributes:
        reports_dir: Reports directory (history and output of the audits).
        uploads_dir: Workspaces of uploaded repositories (git-ignored).
        allowed_roots: Local folders that may be browsed and audited (with their sub-folders).
        config_path: Path to ``auditor.toml``.
        env_file: Path to ``.env``.
        token: Session token required by the API.
        limits: Upload caps.
        keep_uploads: Keep the uploaded files after the audit.
        use_processes: Static analysis in processes (``False``: threads).
        static_dir: Built frontend (``frontend/dist``).
        extra_hosts: Host names accepted besides loopback ones.
        progress_every_s: Interval between progress snapshots.
    """

    reports_dir: Path = Path("reports")
    uploads_dir: Path = Path(".auditor-uploads")
    allowed_roots: list[Path] = field(default_factory=lambda: [Path("dossier_a_auditer")])
    config_path: str = "auditor.toml"
    env_file: str | None = ".env"
    token: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    limits: UploadLimits = field(default_factory=UploadLimits)
    keep_uploads: bool = False
    use_processes: bool = True
    static_dir: Path = DEFAULT_STATIC_DIR
    extra_hosts: list[str] = field(default_factory=list)
    progress_every_s: float = 2.0


class LocalSource(BaseModel):
    """Audit a folder of the machine, under an allowed root."""

    type: Literal["local"]
    path: str = Field(min_length=1, max_length=4096)


class UploadSource(BaseModel):
    """Audit a previously uploaded repository."""

    type: Literal["upload"]
    upload_id: str = Field(pattern=r"^[0-9a-f]{32}$")


class AuditCreate(BaseModel):
    """Body of ``POST /api/audits``."""

    source: Annotated[LocalSource | UploadSource, Field(discriminator="type")]
    axes: list[Axis] = Field(default_factory=list)
    use_llm: bool = True
    max_llm_calls: int | None = Field(default=None, ge=0, le=10_000)


def create_app(settings: WebSettings | None = None, *,
               transport: httpx.AsyncBaseTransport | None = None) -> FastAPI:
    """Build the application.

    Args:
        settings: Server settings.
        transport: Custom httpx transport for the LLM clients (tests).

    Returns:
        The ASGI application, wrapped in :class:`SecurityMiddleware`.
    """
    settings = settings or WebSettings()
    history = HistoryIndex(settings.reports_dir)
    uploads = UploadStore(settings.uploads_dir, settings.limits)
    jobs = JobManager(
        reports_dir=settings.reports_dir,
        history=history,
        config_path=settings.config_path,
        env_file=settings.env_file,
        keep_uploads=settings.keep_uploads,
        use_processes=settings.use_processes,
        progress_every_s=settings.progress_every_s,
        transport=transport,
    )
    roots = [root.resolve() for root in settings.allowed_roots]

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        uploads.purge_stale()
        jobs.start()
        yield
        await jobs.stop()

    app = FastAPI(title="auditor", version=__version__, lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    app.state.history = history
    app.state.uploads = uploads
    app.state.jobs = jobs
    app.add_middleware(SecurityMiddleware, token=settings.token,  # type: ignore[arg-type]
                       upload_limit=settings.limits.max_request_bytes, extra_hosts=settings.extra_hosts)

    # ------------------------------------------------------------------ health

    @app.get("/healthz", include_in_schema=False)
    def liveness() -> dict[str, str]:
        """Container healthcheck: no token, no information."""
        return {"status": "ok"}

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        providers: list[str] = []
        try:
            providers = [p.name for p in Settings.load(settings.config_path).providers]
        except ConfigError:
            pass
        return {
            "version": __version__,
            "providers": providers,
            "axes": [axis.value for axis in Axis],
            "allowed_roots": [str(root) for root in roots if root.is_dir()],
            "limits": {
                "max_upload_mb": settings.limits.max_request_bytes // 1048576,
                "max_files": settings.limits.max_files,
            },
        }

    # ------------------------------------------------------------------ history

    @app.get("/api/history")
    async def list_history() -> list[dict[str, Any]]:
        summaries = await asyncio.to_thread(history.scan)
        return [summary.to_dict() for summary in summaries]

    @app.get("/api/history/{run_id}")
    async def get_history(run_id: str) -> dict[str, Any]:
        data = await asyncio.to_thread(history.load, _checked(run_id, _RUN_ID))
        if data is None:
            raise HTTPException(404, "analyse introuvable")
        return data

    @app.delete("/api/history/{run_id}", status_code=204)
    async def delete_history(run_id: str) -> None:
        identifier = _checked(run_id, _RUN_ID)
        report_dir = await asyncio.to_thread(history.report_dir, identifier)
        if report_dir is None:
            raise HTTPException(404, "analyse introuvable")
        if jobs.writes_to(report_dir):
            raise HTTPException(409, "analyse en cours : annulez-la avant de la supprimer")
        try:
            await asyncio.to_thread(history.delete, identifier)
        except OSError as error:
            logger.warning("suppression du rapport %s impossible : %s", identifier, error)
            raise HTTPException(
                500, "suppression impossible (droits sur le dossier des rapports ?)"
            ) from error

    @app.get("/api/history/{run_id}/audit.md")
    async def get_markdown(run_id: str) -> PlainTextResponse:
        text = await asyncio.to_thread(history.markdown, _checked(run_id, _RUN_ID))
        if text is None:
            raise HTTPException(404, "rapport Markdown introuvable")
        return PlainTextResponse(text, media_type="text/markdown; charset=utf-8",
                                 headers={"content-disposition": 'attachment; filename="AUDIT.md"'})

    # ------------------------------------------------------------------ local folders

    @app.get("/api/fs")
    async def browse(path: Annotated[str, Query(max_length=4096)] = "") -> dict[str, Any]:
        if not path:
            return {"path": None, "parent": None,
                    "dirs": [{"name": str(root), "path": str(root)} for root in roots if root.is_dir()]}
        folder = _allowed(path)
        return await asyncio.to_thread(_list_dirs, folder, roots)

    # ------------------------------------------------------------------ uploads

    @app.post("/api/uploads", status_code=201)
    async def upload(request: Request) -> dict[str, Any]:
        limits = settings.limits
        form = await request.form(max_files=limits.max_files + 1, max_fields=limits.max_files + 10)
        try:
            archive = form.get("archive")
            if isinstance(archive, UploadFile):
                info = await asyncio.to_thread(uploads.ingest_zip, archive.file, archive.filename or "")
            else:
                files = [item for item in form.getlist("files") if isinstance(item, UploadFile)]
                paths = [str(item) for item in form.getlist("paths")]
                if not files:
                    raise HTTPException(400, "aucun fichier reçu (champ « archive » ou « files »)")
                if paths and len(paths) != len(files):
                    raise HTTPException(400, "« paths » et « files » n'ont pas la même longueur")
                names = paths or [item.filename or "" for item in files]
                pairs = [(name, item.file) for name, item in zip(names, files, strict=True)]
                info = await asyncio.to_thread(uploads.ingest_files, pairs, str(form.get("name") or ""))
        except UploadError as exc:
            raise HTTPException(exc.status_code, str(exc)) from exc
        finally:
            await form.close()
        return info.public()

    @app.delete("/api/uploads/{upload_id}", status_code=204)
    async def delete_upload(upload_id: str) -> None:
        if not await asyncio.to_thread(uploads.remove, upload_id):
            raise HTTPException(404, "envoi introuvable")

    # ------------------------------------------------------------------ audits

    @app.post("/api/audits", status_code=202)
    async def create_audit(body: AuditCreate) -> dict[str, Any]:
        if isinstance(body.source, LocalSource):
            folder = _allowed(body.source.path)
            request = AuditRequest(repo_path=folder, repo_name=safe_repo_name(folder.name), source="local")
        else:
            info = uploads.claim(body.source.upload_id)
            if info is None:
                raise HTTPException(404, "envoi introuvable ou déjà audité")
            request = AuditRequest(repo_path=info.root, repo_name=info.name, source="upload", upload=info)
        request.axes = list(dict.fromkeys(body.axes))
        request.use_llm = body.use_llm
        request.max_llm_calls = -1 if body.max_llm_calls is None else body.max_llm_calls
        return jobs.submit(request).public()

    @app.get("/api/audits")
    def list_audits() -> list[dict[str, Any]]:
        return [job.public(with_log=False) for job in jobs.list()]

    @app.get("/api/audits/{job_id}")
    def get_audit(job_id: str) -> dict[str, Any]:
        job = jobs.get(_checked(job_id, _JOB_ID))
        if job is None:
            raise HTTPException(404, "audit introuvable")
        return job.public()

    @app.delete("/api/audits/{job_id}")
    def cancel_audit(job_id: str) -> dict[str, Any]:
        job = jobs.get(_checked(job_id, _JOB_ID))
        if job is None:
            raise HTTPException(404, "audit introuvable")
        jobs.cancel(job.id)
        return job.public(with_log=False)

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
    def api_not_found(rest: str) -> JSONResponse:
        return JSONResponse({"detail": "route inconnue"}, status_code=404)

    # ------------------------------------------------------------------ frontend

    def _allowed(path: str) -> Path:
        try:
            return resolve_allowed_dir(path, roots)
        except UnsafePathError as exc:
            raise HTTPException(403, str(exc)) from exc

    _mount_frontend(app, settings.static_dir)
    return app


def _checked(value: str, pattern: re.Pattern[str]) -> str:
    """Refuse malformed identifiers before any lookup."""
    if not pattern.match(value):
        raise HTTPException(404, "identifiant invalide")
    return value


def _list_dirs(folder: Path, roots: list[Path]) -> dict[str, Any]:
    """List the sub-folders of an allowed folder (names only, no link, no file content)."""
    dirs = []
    try:
        for child in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
            if len(dirs) >= MAX_LISTED_DIRS:
                break
            if child.is_dir() and not child.is_symlink():
                dirs.append({"name": child.name, "path": str(child)})
    except OSError as exc:
        raise HTTPException(403, "dossier illisible") from exc
    parent = folder.parent
    in_roots = any(parent.is_relative_to(root) for root in roots) and folder not in roots
    return {"path": str(folder), "parent": str(parent) if in_roots else None, "dirs": dirs}


def _mount_frontend(app: FastAPI, static_dir: Path) -> None:
    """Serve the built frontend, with every unknown path falling back to ``index.html`` (SPA)."""
    static_root = static_dir.resolve()
    index = static_root / "index.html"

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str) -> Any:
        if not index.is_file():
            return HTMLResponse(_MISSING_FRONTEND, status_code=503)
        if path:
            candidate = (static_root / path).resolve()
            if candidate.is_relative_to(static_root) and candidate.is_file():
                return FileResponse(candidate)
        return FileResponse(index, headers={"cache-control": "no-cache"})


_MISSING_FRONTEND = """<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><title>auditor</title></head>
<body><h1>Interface non construite</h1>
<p>Construire le frontend : <code>cd frontend &amp;&amp; npm ci &amp;&amp; npm run build</code>, puis relancer
<code>python -m auditor serve</code>.</p></body></html>
"""
