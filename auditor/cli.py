"""Command-line interface: ping, explore, scan, agent, bench and audit."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
import time
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, TextIO

import httpx

from auditor.commands import agent_command, audit_command, bench_command
from auditor.config import ConfigError, Settings, load_environment
from auditor.detectors import ExternalToolRunner, StaticAnalysisRunner
from auditor.explore import (
    Chunker,
    ExploreError,
    ExploreOptions,
    FileKind,
    RepoExplorer,
    RepoInventory,
    SourceFile,
)
from auditor.explore.models import format_size
from auditor.llm.client import HealthStatus
from auditor.llm.pool import ProviderPool
from auditor.logs import DEFAULT_LOG_FILE, LEVELS, setup_logging
from auditor.models import Axis, Finding, Severity
from auditor.pipeline import RunOptions

logger = logging.getLogger(__name__)

SEVERITY_LABELS = {Severity.CRITICAL: "CRITIQUE", Severity.MAJOR: "MAJEURE", Severity.MINOR: "MINEURE"}
AXIS_LABELS = {Axis.ACCESSIBILITY: "Accessibilité", Axis.SECURITY: "Sécurité", Axis.GREEN_IT: "Green IT"}
WEB_TOKEN_ENV = "AUDITOR_WEB_TOKEN"


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser with its sub-commands."""
    parser = argparse.ArgumentParser(
        prog="auditor", description="Audit de dépôt : accessibilité, sécurité, Green IT"
    )
    parser.add_argument(
        "--config", default="auditor.toml", help="fichier de configuration (défaut : auditor.toml)"
    )
    parser.add_argument(
        "--env-file", default=".env", help="fichier de variables d'environnement (défaut : .env)"
    )
    parser.add_argument(
        "--log-level",
        choices=LEVELS,
        help="niveau des logs affichés dans la console (défaut : warning ; -v = info, -vv = debug)",
    )
    parser.add_argument(
        "-v", "--verbose", action="count", default=0, help="plus de logs dans la console (-v, -vv)"
    )
    parser.add_argument(
        "--log-file",
        default=str(DEFAULT_LOG_FILE),
        help=f"journal détaillé, toujours au niveau debug (défaut : {DEFAULT_LOG_FILE})",
    )
    parser.add_argument("--no-log-file", action="store_true", help="n'écrit pas de journal sur disque")
    sub = parser.add_subparsers(dest="command")

    ping = sub.add_parser("ping", help="vérifie que chaque provider LLM répond")
    ping.add_argument(
        "--timeout", type=float, default=120.0, help="délai max par provider en secondes (défaut : 120)"
    )

    explore = sub.add_parser("explore", help="inventorie un dépôt et affiche ses statistiques")
    explore.add_argument("repo", help="dossier du dépôt à explorer")
    explore.add_argument(
        "--tree-lines",
        type=int,
        default=40,
        help="nombre max de lignes d'arborescence affichées (défaut : 40)",
    )

    scan = sub.add_parser("scan", help="analyse statique d'un dépôt (sans LLM)")
    scan.add_argument("repo", help="dossier du dépôt à analyser")
    scan.add_argument("--no-processes", action="store_true", help="threads au lieu de processus (débogage)")
    scan.add_argument(
        "--show-hints",
        action="store_true",
        help="affiche aussi les indices à faible confiance destinés au LLM",
    )

    axis_names = [axis.value for axis in Axis]
    agent = sub.add_parser("agent", help="lance un agent LLM sur un fichier (réponse brute + constats)")
    agent.add_argument("axis", choices=axis_names, help="axe à vérifier")
    agent.add_argument("file", help="fichier à analyser")
    agent.add_argument("--provider", help="provider à utiliser (défaut : le provider actif)")
    agent.add_argument(
        "--max-chunks", type=int, default=3, help="nombre max de morceaux analysés (défaut : 3)"
    )

    bench = sub.add_parser("bench", help="mesure le débit d'un provider selon la concurrence")
    bench.add_argument("--provider", required=True, help="provider à mesurer")
    bench.add_argument("--concurrency", default="1,2,4", help="niveaux testés, ex. 1,2,4 (défaut)")
    bench.add_argument("--repo", help="dépôt d'exemple (défaut : tests/fixtures/mini_repo)")
    bench.add_argument("--chunks", type=int, default=12, help="morceaux par niveau (défaut : 12)")

    audit = sub.add_parser("audit", help="audit complet : statique + LLM, rapport dans reports/")
    audit.add_argument("repo", help="dossier du dépôt à auditer")
    audit.add_argument("--axes", help=f"axes séparés par des virgules ({','.join(axis_names)})")
    audit.add_argument("--no-llm", action="store_true", help="analyse statique uniquement")
    audit.add_argument("--deadline", help="heure de fin de l'analyse, ex. 16:30 (défaut : auditor.toml)")
    audit.add_argument(
        "--max-llm-calls", type=int, default=-1, help="budget d'appels LLM (défaut : auditor.toml)"
    )
    audit.add_argument(
        "--report-every",
        type=float,
        default=-1,
        help="secondes entre deux rapports partiels (défaut : auditor.toml)",
    )
    audit.add_argument(
        "--resume", action="store_true", help="reprend après un crash sans refaire le travail fait"
    )
    audit.add_argument("--no-processes", action="store_true", help="threads au lieu de processus (débogage)")
    audit.add_argument("--out", help="dossier du rapport (défaut : reports/<nom du dépôt>)")
    audit.add_argument("--git-commit", action="store_true", help="commite le dossier du rapport (sans push)")

    serve = sub.add_parser("serve", help="interface web locale : historique et lancement d'audits")
    serve.add_argument("--host", default="127.0.0.1", help="adresse d'écoute (défaut : 127.0.0.1)")
    serve.add_argument("--port", type=int, default=8765, help="port (défaut : 8765)")
    serve.add_argument(
        "--allow-root",
        action="append",
        default=[],
        metavar="DOSSIER",
        help="dossier local auditable avec ses sous-dossiers, répétable (défaut : dossier_a_auditer)",
    )
    serve.add_argument("--reports-dir", default="reports", help="dossier des rapports (défaut : reports)")
    serve.add_argument(
        "--uploads-dir", default=".auditor-uploads", help="dossier des envois (défaut : .auditor-uploads)"
    )
    serve.add_argument("--max-upload-mb", type=int, default=200, help="taille max d'un envoi (défaut : 200)")
    serve.add_argument("--keep-uploads", action="store_true", help="garde les fichiers envoyés après l'audit")
    serve.add_argument("--no-processes", action="store_true", help="threads au lieu de processus (débogage)")
    serve.add_argument("--open", action="store_true", help="ouvre l'interface dans le navigateur")
    serve.add_argument(
        "--allowed-host",
        action="append",
        default=[],
        metavar="NOM",
        help="nom d'hôte accepté en plus de localhost (domaine derrière un reverse proxy), répétable",
    )
    serve.add_argument("--static-dir", help="frontend construit (défaut : frontend/dist)")
    return parser


def _run_options(args: argparse.Namespace) -> RunOptions:
    """Build the audit options from the parsed arguments (unset values come from auditor.toml)."""
    deadline = None
    if args.deadline:
        try:
            deadline = datetime.strptime(args.deadline, "%H:%M").time()
        except ValueError as exc:
            raise SystemExit(f"--deadline : format attendu HH:MM (reçu « {args.deadline} »)") from exc
    axes = [Axis(name.strip()) for name in args.axes.split(",")] if args.axes else []
    return RunOptions(
        axes=axes,
        use_llm=not args.no_llm,
        deadline=deadline,
        max_llm_calls=args.max_llm_calls,
        resume=args.resume,
        use_processes=not args.no_processes,
        report_every_s=args.report_every,
        out_dir=Path(args.out) if args.out else None,
        git_commit=args.git_commit,
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line.

    Args:
        argv: Arguments without the program name; defaults to ``sys.argv[1:]``.

    Returns:
        The process exit code.
    """
    parser = build_parser()
    args = parser.parse_args(argv)
    level = args.log_level or ("debug" if args.verbose >= 2 else "info" if args.verbose else "warning")
    log_path = setup_logging(level, None if args.no_log_file else args.log_file)
    logger.info("auditor %s — logs console : %s, journal : %s", args.command, level, log_path or "aucun")
    logger.debug("arguments : %s", vars(args))
    try:
        return _dispatch(parser, args)
    except KeyboardInterrupt:
        logger.warning("interrompu par l'utilisateur (Ctrl+C)")
        return 130
    except Exception:
        logger.exception("erreur inattendue")
        raise


def _dispatch(parser: argparse.ArgumentParser, args: argparse.Namespace) -> int:
    """Run the requested sub-command."""
    if args.command == "ping":
        return asyncio.run(ping_command(args.config, args.env_file, args.timeout))
    if args.command == "explore":
        return asyncio.run(explore_command(args.repo, tree_lines=args.tree_lines))
    if args.command == "scan":
        return asyncio.run(
            scan_command(args.repo, use_processes=not args.no_processes, show_hints=args.show_hints)
        )
    if args.command == "agent":
        return asyncio.run(
            agent_command(
                Axis(args.axis),
                args.file,
                config_path=args.config,
                env_file=args.env_file,
                provider=args.provider,
                max_chunks=args.max_chunks,
            )
        )
    if args.command == "bench":
        levels = [int(level) for level in args.concurrency.split(",") if level.strip()]
        return asyncio.run(
            bench_command(
                args.provider,
                levels,
                repo=args.repo,
                chunks=args.chunks,
                config_path=args.config,
                env_file=args.env_file,
            )
        )
    if args.command == "audit":
        return asyncio.run(
            audit_command(args.repo, _run_options(args), config_path=args.config, env_file=args.env_file)
        )
    if args.command == "serve":
        return serve_command(args)
    parser.print_help()
    return 2


# --------------------------------------------------------------------------- serve


def serve_command(args: argparse.Namespace, *, out: TextIO | None = None) -> int:
    """Run the local web interface until Ctrl+C.

    Args:
        args: Parsed ``serve`` arguments.
        out: Output stream; defaults to ``sys.stdout``.

    Returns:
        0 after a clean stop, 2 when the ``web`` extra is missing.
    """
    out = out or sys.stdout
    try:
        import uvicorn

        from auditor.web import WebSettings, create_app
        from auditor.web.security import LOOPBACK_HOSTS
        from auditor.web.uploads import UploadLimits
    except ImportError:
        print("Interface web indisponible : installer l'extra web (pip install -e .[web]).", file=out)
        return 2

    roots = [Path(root) for root in args.allow_root] or [Path("dossier_a_auditer")]
    missing = [str(root) for root in roots if not root.is_dir()]
    for root in missing:
        print(f"Attention : racine locale introuvable, ignorée : {root}", file=out)
    extra_hosts = [host.strip().lower() for host in args.allowed_host if host.strip()]
    if args.host not in LOOPBACK_HOSTS:
        print(f"ATTENTION : écoute sur {args.host}, l'interface est joignable depuis le réseau. "
              "Le jeton reste obligatoire ; servir derrière un reverse proxy HTTPS.", file=out)
        if args.host not in ("0.0.0.0", "::"):
            extra_hosts.append(args.host)
    fixed_token = load_environment(args.env_file).get(WEB_TOKEN_ENV, "").strip()
    if fixed_token and len(fixed_token) < 32:
        print(f"Erreur : {WEB_TOKEN_ENV} doit faire au moins 32 caractères "
              "(ex. python -c \"import secrets; print(secrets.token_urlsafe(32))\").", file=out)
        return 2
    optional: dict[str, Any] = {"token": fixed_token} if fixed_token else {}
    if args.static_dir:
        optional["static_dir"] = Path(args.static_dir)
    settings = WebSettings(
        reports_dir=Path(args.reports_dir),
        uploads_dir=Path(args.uploads_dir),
        allowed_roots=roots,
        config_path=args.config,
        env_file=args.env_file,
        limits=UploadLimits(max_request_bytes=max(args.max_upload_mb, 1) * 1024 * 1024),
        keep_uploads=args.keep_uploads,
        use_processes=not args.no_processes,
        extra_hosts=extra_hosts,
        **optional,
    )
    display_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    if fixed_token:
        url = f"http://{display_host}:{args.port}/"
        print(f"Interface auditor : {url} (jeton : valeur de {WEB_TOKEN_ENV})", file=out, flush=True)
    else:
        url = f"http://{display_host}:{args.port}/#token={settings.token}"
        print(f"Interface auditor : {url}", file=out)
        print("(le jeton change à chaque démarrage ; Ctrl+C pour arrêter)", file=out, flush=True)
    if args.open:
        import webbrowser

        webbrowser.open(url)
    uvicorn.run(create_app(settings), host=args.host, port=args.port, log_level="warning",
                server_header=False, proxy_headers=False)
    return 0


# --------------------------------------------------------------------------- ping


async def ping_command(
    config_path: str,
    env_file: str | None,
    timeout: float | None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    out: TextIO | None = None,
) -> int:
    """Check every configured provider and print a status table.

    Args:
        config_path: Path to ``auditor.toml``.
        env_file: Path to the ``.env`` file, or ``None`` to skip it.
        timeout: Timeout of each health request, in seconds.
        transport: Custom httpx transport (tests).
        out: Output stream; defaults to ``sys.stdout``.

    Returns:
        0 if at least one provider answers, 1 otherwise, 2 if the configuration is invalid.
    """
    out = out or sys.stdout
    try:
        settings = Settings.load(config_path)
    except ConfigError as exc:
        print(f"Erreur de configuration : {exc}", file=out)
        return 2

    environ = load_environment(env_file)
    async with ProviderPool.from_settings(settings, environ, transport=transport) as pool:
        for error in pool.config_errors:
            print(f"Ignoré : {error}", file=out)
        statuses = await pool.startup_check(timeout=timeout) if pool.slots else []
        priorities = {slot.name: slot.priority for slot in pool.slots}
        active = [slot.name for slot in pool.active()]

    if statuses:
        print(_format_health(statuses, priorities), file=out)
    if active:
        print(f"Provider actif : {', '.join(active)}", file=out)
    else:
        print("Aucun provider disponible.", file=out)
    return 0 if any(s.ok for s in statuses) else 1


def _format_health(statuses: list[HealthStatus], priorities: dict[str, int]) -> str:
    """Render the health statuses as an aligned text table."""
    rows = [
        (
            s.provider,
            str(priorities.get(s.provider, "")),
            "OK" if s.ok else "KO",
            f"{s.latency_s:.1f} s" if s.latency_s is not None else "-",
            s.model,
            s.detail,
        )
        for s in statuses
    ]
    return render_table(("Provider", "Priorité", "Statut", "Latence", "Modèle", "Détail"), rows)


# --------------------------------------------------------------------------- explore


async def explore_command(
    repo: str,
    *,
    tree_lines: int = 40,
    options: ExploreOptions | None = None,
    out: TextIO | None = None,
) -> int:
    """Explore a repository and print its inventory.

    Args:
        repo: Repository directory.
        tree_lines: Maximum lines of the directory tree.
        options: Exploration settings.
        out: Output stream; defaults to ``sys.stdout``.

    Returns:
        0 on success, 2 if the repository cannot be explored.
    """
    out = out or sys.stdout
    start = time.perf_counter()
    try:
        inventory = await RepoExplorer(options).explore(repo)
    except ExploreError as exc:
        print(f"Erreur : {exc}", file=out)
        return 2
    elapsed = time.perf_counter() - start
    print(format_inventory(inventory, Chunker(), elapsed, tree_lines), file=out)
    return 0


def format_inventory(inventory: RepoInventory, chunker: Chunker, elapsed_s: float, tree_lines: int) -> str:
    """Render the inventory report printed by ``explore``.

    Args:
        inventory: Explored repository.
        chunker: Chunker used to count the chunks per kind.
        elapsed_s: Exploration duration, in seconds.
        tree_lines: Maximum lines of the directory tree.

    Returns:
        The report as text.
    """
    stats = inventory.stats()
    chunks: dict[FileKind, int] = {}
    for file in inventory.files:
        chunks[file.kind] = chunks.get(file.kind, 0) + len(chunker.split(file))

    parts = [
        f"Dépôt : {inventory.root}",
        f"Exploration : {stats['files']} fichiers, {format_size(stats['bytes'])} en {elapsed_s:.2f} s",
        "",
    ]
    rows = [
        (kind.value, str(counts["files"]), format_size(counts["bytes"]), str(chunks.get(kind, 0)))
        for kind in FileKind
        if (counts := stats["by_kind"].get(kind.value))
    ]
    rows.append(("total", str(stats["files"]), format_size(stats["bytes"]), str(sum(chunks.values()))))
    parts.append(render_table(("Type", "Fichiers", "Taille", "Chunks"), rows))

    parts += ["", "Dossiers ignorés (non lus) :"]
    if inventory.skipped_dirs:
        parts += [
            f"  {d.path}  {d.file_count} fichiers  {format_size(d.size_bytes)}"
            for d in inventory.skipped_dirs
        ]
    else:
        parts.append("  aucun")

    parts += ["", "Manifestes :"]
    if inventory.manifests:
        for manifest in inventory.manifests:
            if manifest.error:
                parts.append(f"  {manifest.path} ({manifest.ecosystem}) : illisible — {manifest.error}")
            else:
                lockfile = "oui" if manifest.has_lockfile else "non"
                parts.append(
                    f"  {manifest.path} ({manifest.ecosystem}) : {len(manifest.dependencies)} dépendances, "
                    f"{len(manifest.dev_dependencies)} de dev, lockfile : {lockfile}"
                )
    else:
        parts.append("  aucun")

    parts += [
        "",
        f"Fichiers texte : {stats['text_files']} · trop volumineux : {stats['too_large']} · "
        f"minifiés : {stats['minified']} · erreurs de lecture : {stats['errors']}",
        "",
        "Arborescence :",
        inventory.tree_summary(max_lines=tree_lines),
    ]
    return "\n".join(parts)


# --------------------------------------------------------------------------- scan


@dataclass
class ScanOutcome:
    """Everything produced by a static scan.

    Attributes:
        inventory: Explored repository.
        findings: Confident findings (files, repository and external tools).
        hints: Low-confidence findings meant for the LLM.
        errors: Detector and tool failures.
        elapsed_s: Total duration.
    """

    inventory: RepoInventory
    findings: list[Finding] = field(default_factory=list)
    hints: list[Finding] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    elapsed_s: float = 0.0


async def run_static_scan(
    repo: str, *, use_processes: bool = True, options: ExploreOptions | None = None
) -> ScanOutcome:
    """Explore a repository and run every static detector, streaming files into the analysis.

    Args:
        repo: Repository directory.
        use_processes: Use worker processes (``False``: threads).
        options: Exploration settings.

    Returns:
        The scan outcome.

    Raises:
        ExploreError: The repository cannot be explored.
    """
    start = time.perf_counter()
    explorer = RepoExplorer(options)
    walk = await explorer.walk(repo)
    files: list[SourceFile] = []

    async def tee() -> AsyncIterator[SourceFile]:
        """Forward the files to the analysis while keeping them for the inventory."""
        async for file in explorer.iter_files(walk):
            files.append(file)
            yield file

    external = ExternalToolRunner()
    findings: list[Finding] = []
    hints: list[Finding] = []
    errors: list[str] = []
    with StaticAnalysisRunner(use_processes=use_processes) as runner:
        external_task = asyncio.create_task(external.run(walk.root))  # runs alongside the detectors
        async for result in runner.run(tee()):
            findings += result.findings
            hints += result.hints
            errors += [f"{result.path} : {error}" for error in result.errors]
        files.sort(key=lambda f: f.path)
        inventory = RepoInventory(
            root=str(walk.root),
            files=files,
            manifests=explorer.parse_manifests(files),
            skipped_dirs=walk.skipped_dirs,
        )
        repo_result = runner.run_repo_level(inventory)
        findings += repo_result.findings + await external_task
        hints += repo_result.hints
        errors += repo_result.errors + external.errors
    return ScanOutcome(
        inventory=inventory,
        findings=findings,
        hints=hints,
        errors=errors,
        elapsed_s=time.perf_counter() - start,
    )


def sort_findings(findings: list[Finding]) -> list[Finding]:
    """Sort by severity (most serious first), then path and line."""
    return sorted(
        findings, key=lambda f: (-f.severity.rank, f.location.file, f.location.line or 0, f.rule_id)
    )


def format_finding(finding: Finding) -> str:
    """Render one finding on two lines: rule and location, then the evidence."""
    location = finding.location.file + (f":{finding.location.line}" if finding.location.line else "")
    head = f"  [{SEVERITY_LABELS[finding.severity]}] {finding.rule_id}  {location}  {finding.title}"
    return f"{head}\n      {finding.evidence}" if finding.evidence else head


async def scan_command(
    repo: str,
    *,
    use_processes: bool = True,
    show_hints: bool = False,
    options: ExploreOptions | None = None,
    out: TextIO | None = None,
) -> int:
    """Run the static scan and print the findings grouped by axis.

    Args:
        repo: Repository directory.
        use_processes: Use worker processes (``False``: threads).
        show_hints: Also print low-confidence hints.
        options: Exploration settings.
        out: Output stream; defaults to ``sys.stdout``.

    Returns:
        0 on success, 2 if the repository cannot be explored.
    """
    out = out or sys.stdout
    try:
        outcome = await run_static_scan(repo, use_processes=use_processes, options=options)
    except ExploreError as exc:
        print(f"Erreur : {exc}", file=out)
        return 2

    parts = [
        f"Dépôt : {outcome.inventory.root}",
        f"Analyse statique : {len(outcome.inventory.files)} fichiers en {outcome.elapsed_s:.2f} s — "
        f"{len(outcome.findings)} constats, {len(outcome.hints)} indices pour le LLM",
    ]
    for axis in Axis:
        axis_findings = sort_findings([f for f in outcome.findings if f.axis is axis])
        axis_hints = [h for h in outcome.hints if h.axis is axis]
        parts += ["", f"{AXIS_LABELS[axis]} : {len(axis_findings)} constats, {len(axis_hints)} indices"]
        parts += [format_finding(f) for f in axis_findings] or ["  aucun constat"]
        if show_hints and axis_hints:
            parts.append("  Indices (à confirmer par le LLM) :")
            parts += [format_finding(h) for h in sort_findings(axis_hints)]
    if outcome.errors:
        parts += ["", f"Erreurs ({len(outcome.errors)}) :", *[f"  {e}" for e in outcome.errors]]
    print("\n".join(parts), file=out)
    return 0


# --------------------------------------------------------------------------- helpers


def render_table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    """Render rows as an aligned text table with a separator under the header."""
    widths = [max(len(row[i]) for row in (header, *rows)) for i in range(len(header))]
    lines = [
        "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)).rstrip() for row in (header, *rows)
    ]
    lines.insert(1, "  ".join("-" * w for w in widths))
    return "\n".join(lines)
