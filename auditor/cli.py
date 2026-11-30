"""Command-line interface: ``ping`` (step 01) and ``explore`` (step 02)."""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from collections.abc import Sequence
from typing import TextIO

import httpx

from auditor.config import ConfigError, Settings, load_environment
from auditor.explore import Chunker, ExploreError, ExploreOptions, FileKind, RepoExplorer, RepoInventory
from auditor.explore.models import format_size
from auditor.llm.client import HealthStatus
from auditor.llm.pool import ProviderPool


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
    sub = parser.add_subparsers(dest="command")

    ping = sub.add_parser("ping", help="vérifie que chaque provider LLM répond")
    ping.add_argument("--timeout", type=float, default=120.0,
                      help="délai max par provider en secondes (défaut : 120)")

    explore = sub.add_parser("explore", help="inventorie un dépôt et affiche ses statistiques")
    explore.add_argument("repo", help="dossier du dépôt à explorer")
    explore.add_argument("--tree-lines", type=int, default=40,
                         help="nombre max de lignes d'arborescence affichées (défaut : 40)")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line.

    Args:
        argv: Arguments without the program name; defaults to ``sys.argv[1:]``.

    Returns:
        The process exit code.
    """
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "ping":
        return asyncio.run(ping_command(args.config, args.env_file, args.timeout))
    if args.command == "explore":
        return asyncio.run(explore_command(args.repo, tree_lines=args.tree_lines))
    parser.print_help()
    return 2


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


# --------------------------------------------------------------------------- helpers


def render_table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    """Render rows as an aligned text table with a separator under the header."""
    widths = [max(len(row[i]) for row in (header, *rows)) for i in range(len(header))]
    lines = [
        "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)).rstrip()
        for row in (header, *rows)
    ]
    lines.insert(1, "  ".join("-" * w for w in widths))
    return "\n".join(lines)
