"""LLM commands of the CLI: ``agent`` (step 04), ``bench`` (step 04) and ``audit`` (step 07)."""

from __future__ import annotations

import asyncio
import statistics
import sys
import time
from pathlib import Path
from typing import TextIO

import httpx

from auditor.agents import WorkItem, default_agents
from auditor.config import ConfigError, Settings, load_environment
from auditor.detectors.security import mask_secrets
from auditor.explore import Chunker, ExploreError, RepoExplorer
from auditor.llm.client import LLMError, OpenAICompatClient
from auditor.llm.pool import ProviderPool, ProviderSlot
from auditor.models import Axis, Severity
from auditor.pipeline import AuditPipeline, RunOptions

SEVERITY_LABELS = {Severity.CRITICAL: "CRITIQUE", Severity.MAJOR: "MAJEURE", Severity.MINOR: "MINEURE"}
AXIS_LABELS = {Axis.ACCESSIBILITY: "Accessibilité", Axis.SECURITY: "Sécurité", Axis.GREEN_IT: "Green IT"}


def _load(
    config_path: str, env_file: str | None, out: TextIO, transport: httpx.AsyncBaseTransport | None
) -> tuple[Settings, ProviderPool] | None:
    """Load the settings and build the provider pool; print and return ``None`` on error."""
    try:
        settings = Settings.load(config_path)
    except ConfigError as exc:
        print(f"Erreur de configuration : {exc}", file=out)
        return None
    pool = ProviderPool.from_settings(settings, load_environment(env_file), transport=transport)
    for error in pool.config_errors:
        print(f"Ignoré : {error}", file=out)
    return settings, pool


async def _pick_slot(pool: ProviderPool, provider: str | None, out: TextIO) -> ProviderSlot | None:
    """Return the requested provider, or the active one after a health check."""
    if provider:
        try:
            return pool.get(provider)
        except KeyError:
            print(f"Provider inconnu ou non configuré : {provider}", file=out)
            return None
    await pool.startup_check()
    active = pool.active()
    if not active:
        print("Aucun provider disponible (lance `auditor ping`).", file=out)
        return None
    return active[0]


# --------------------------------------------------------------------------- agent


async def agent_command(
    axis: Axis,
    file: str,
    *,
    config_path: str = "auditor.toml",
    env_file: str | None = ".env",
    provider: str | None = None,
    max_chunks: int = 3,
    out: TextIO | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> int:
    """Run one axis agent on one file and print raw answers and parsed findings.

    Args:
        axis: Axis to check.
        file: File to analyse.
        config_path: Path to ``auditor.toml``.
        env_file: Path to ``.env``.
        provider: Provider name; defaults to the active provider.
        max_chunks: Maximum chunks analysed.
        out: Output stream.
        transport: Custom httpx transport (tests).

    Returns:
        0 on success, 1 if an LLM call failed, 2 on configuration or input errors.
    """
    out = out or sys.stdout
    loaded = _load(config_path, env_file, out, transport)
    if loaded is None:
        return 2
    _, pool = loaded
    async with pool:
        slot = await _pick_slot(pool, provider, out)
        if slot is None:
            return 2
        file_path = Path(file).resolve()
        root = Path.cwd() if file_path.is_relative_to(Path.cwd()) else None
        try:
            source = RepoExplorer().read_file(file_path, root=root)
        except OSError as exc:
            print(f"Fichier illisible : {exc}", file=out)
            return 2
        agent = default_agents([axis])[axis]
        chunks = [c for c in Chunker().split(source) if agent.is_relevant(c)][:max_chunks]
        if not chunks:
            print(f"Aucun morceau de {source.path} n'est pertinent pour l'axe {AXIS_LABELS[axis]}.", file=out)
            return 0
        for chunk in chunks:
            item = WorkItem(id=WorkItem.make_id(chunk, axis, source.sha1 or ""), axis=axis, chunk=chunk)
            try:
                result = await agent.analyze(slot.client, item)
            except LLMError as exc:
                print(f"Erreur LLM : {exc}", file=out)
                return 1
            print(
                f"=== {chunk.id} · {slot.name} · {result.latency_s:.1f} s · JSON "
                f"{'valide' if result.parse_ok else 'invalide'}",
                file=out,
            )
            print("--- réponse brute (secrets masqués) ---", file=out)
            print(mask_secrets(result.raw.strip()), file=out)
            print(f"--- {len(result.findings)} constat(s) retenu(s) ---", file=out)
            for finding in result.findings:
                print(
                    f"  [{SEVERITY_LABELS[finding.severity]}] {finding.rule_id}  "
                    f"{finding.location.file}:{finding.location.line}  {finding.title} "
                    f"(confiance {finding.confidence:.2f})",
                    file=out,
                )
    return 0


# --------------------------------------------------------------------------- bench


async def bench_command(
    provider: str,
    concurrency: list[int],
    *,
    repo: str | None = None,
    chunks: int = 12,
    config_path: str = "auditor.toml",
    env_file: str | None = ".env",
    out: TextIO | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> int:
    """Measure a provider's throughput at several concurrency levels.

    Args:
        provider: Provider name.
        concurrency: Concurrency levels to try, e.g. ``[1, 2, 4]``.
        repo: Repository supplying sample chunks; defaults to the ``mini_repo`` fixture.
        chunks: Number of work items per level.
        config_path: Path to ``auditor.toml``.
        env_file: Path to ``.env``.
        out: Output stream.
        transport: Custom httpx transport (tests).

    Returns:
        0 on success, 2 on configuration errors.
    """
    out = out or sys.stdout
    loaded = _load(config_path, env_file, out, transport)
    if loaded is None:
        return 2
    _, pool = loaded
    async with pool:
        try:
            slot = pool.get(provider)
        except KeyError:
            print(f"Provider inconnu ou non configuré : {provider}", file=out)
            return 2
        sample_repo = repo or str(Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "mini_repo")
        try:
            inventory = await RepoExplorer().explore(sample_repo)
        except ExploreError as exc:
            print(f"Erreur : {exc}", file=out)
            return 2
        agents = default_agents()
        items: list[WorkItem] = []
        for chunk in (c for f in inventory.files for c in Chunker().split(f)):
            for axis, agent in agents.items():
                if agent.is_relevant(chunk) and len(items) < chunks:
                    items.append(WorkItem(id=f"bench-{len(items)}", axis=axis, chunk=chunk))
        if not items:
            print("Aucun morceau de code à analyser dans le dépôt d'exemple.", file=out)
            return 2

        rows = []
        for level in concurrency:
            config = slot.config.model_copy(update={"max_concurrency": level})
            async with OpenAICompatClient(config, transport=transport) as client:
                start = time.perf_counter()
                results = await asyncio.gather(
                    *(agents[i.axis].analyze(client, i) for i in items), return_exceptions=True
                )
                elapsed = time.perf_counter() - start
            ok = [r for r in results if not isinstance(r, BaseException)]
            latencies = sorted(r.latency_s for r in ok) or [0.0]
            p95 = latencies[min(len(latencies) - 1, int(0.95 * len(latencies)))]
            rows.append(
                (
                    level,
                    len(ok) / elapsed * 60 if elapsed else 0.0,
                    statistics.median(latencies),
                    p95,
                    sum(r.parse_ok for r in ok),
                    len(results) - len(ok),
                )
            )

    print(f"Bench {provider} : {len(items)} morceaux par niveau", file=out)
    print("concurrence  morceaux/min  p50 (s)  p95 (s)  JSON valide  erreurs", file=out)
    for level, rate, p50, p95, valid, errors in rows:
        print(
            f"{level:>11}  {rate:>12.1f}  {p50:>7.1f}  {p95:>7.1f}  {valid:>5}/{len(items):<5}  {errors:>7}",
            file=out,
        )
    best = rows[0]
    for row in rows[1:]:
        if row[1] > best[1] * 1.1:
            best = row
    print(
        f"Conseil : max_concurrency = {best[0]} pour {provider} "
        "(au-delà, le débit progresse de moins de 10 %).",
        file=out,
    )
    return 0


# --------------------------------------------------------------------------- audit


async def prepare_audit(
    options: RunOptions,
    *,
    config_path: str = "auditor.toml",
    env_file: str | None = ".env",
    out: TextIO,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[RunOptions, ProviderPool | None] | None:
    """Fill unset options from ``auditor.toml`` and build the provider pool.

    Unset options are: empty ``axes``, negative ``max_llm_calls`` or ``report_every_s``, and a ``None``
    deadline. Shared by the CLI and the web interface.

    Args:
        options: Run options, completed in place.
        config_path: Path to ``auditor.toml``.
        env_file: Path to ``.env``.
        out: Stream receiving configuration errors.
        transport: Custom httpx transport (tests).

    Returns:
        The options and the pool (``None`` for a static-only audit), or ``None`` on configuration error.
        The caller closes the pool.
    """
    pool: ProviderPool | None = None
    settings: Settings | None = None
    if options.use_llm or Path(config_path).is_file():
        loaded = _load(config_path, env_file, out, transport)
        if loaded is None:
            return None
        settings, pool = loaded
    if settings is not None:
        options.axes = options.axes or list(settings.axes)
        if options.max_llm_calls < 0:
            options.max_llm_calls = settings.max_llm_calls
        if options.report_every_s <= 0:
            options.report_every_s = settings.report_every_s
        if options.deadline is None:
            options.deadline = settings.deadline
    options.axes = options.axes or list(Axis)
    options.max_llm_calls = max(options.max_llm_calls, 0)
    if options.report_every_s <= 0:
        options.report_every_s = 300
    if not options.use_llm and pool is not None:
        await pool.aclose()
        pool = None
    return options, pool


async def audit_command(
    repo: str,
    options: RunOptions,
    *,
    config_path: str = "auditor.toml",
    env_file: str | None = ".env",
    out: TextIO | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> int:
    """Run the full audit and print where the report was written.

    Unset options take their value from ``auditor.toml``: empty ``axes``, negative ``max_llm_calls``
    or ``report_every_s``, and a ``None`` deadline.

    Args:
        repo: Repository directory.
        options: Run options (``use_llm=False`` for a static-only audit).
        config_path: Path to ``auditor.toml``.
        env_file: Path to ``.env``.
        out: Output stream for progress and summary.
        transport: Custom httpx transport (tests).

    Returns:
        0 on success (even with a partial report), 2 on configuration or input errors.
    """
    out = out or sys.stdout
    prepared = await prepare_audit(options, config_path=config_path, env_file=env_file, out=out,
                                   transport=transport)
    if prepared is None:
        return 2
    options, pool = prepared
    try:
        pipeline = AuditPipeline(options, pool=pool, out=out)
        outcome = await pipeline.run(repo)
    except (ExploreError, ValueError) as exc:
        print(f"Erreur : {exc}", file=out)
        return 2
    finally:
        if pool is not None:
            await pool.aclose()

    counts = outcome.report.findings.counts
    print("", file=out)
    print(
        ("Rapport PARTIEL" if outcome.partial else "Rapport final")
        + f" : {outcome.report_paths[0]}"
        + (f" ({outcome.reason})" if outcome.partial else ""),
        file=out,
    )
    for axis in Axis:
        row = counts.get(axis.value, {})
        print(
            f"  {AXIS_LABELS[axis]:<14} critique {row.get('critical', 0):>3} · majeure "
            f"{row.get('major', 0):>3} · mineure {row.get('minor', 0):>3}",
            file=out,
        )
    if outcome.commit_status:
        print(outcome.commit_status, file=out)
    return 0
