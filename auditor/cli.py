"""Command-line interface. Step 01 provides the ``ping`` command."""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Sequence
from typing import TextIO

import httpx

from auditor.config import ConfigError, Settings, load_environment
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
    parser.print_help()
    return 2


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
        print(_format_table(statuses, priorities), file=out)
    if active:
        print(f"Provider actif : {', '.join(active)}", file=out)
    else:
        print("Aucun provider disponible.", file=out)
    return 0 if any(s.ok for s in statuses) else 1


def _format_table(statuses: list[HealthStatus], priorities: dict[str, int]) -> str:
    """Render the health statuses as an aligned text table."""
    header = ("Provider", "Priorité", "Statut", "Latence", "Modèle", "Détail")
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
    widths = [max(len(row[i]) for row in (header, *rows)) for i in range(len(header))]
    lines = [
        "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)).rstrip()
        for row in (header, *rows)
    ]
    lines.insert(1, "  ".join("-" * w for w in widths))
    return "\n".join(lines)
