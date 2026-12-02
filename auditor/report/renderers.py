"""Report renderers: Markdown for the jury, JSON for machines. Every output is secret-masked."""

from __future__ import annotations

import json
from pathlib import PurePosixPath
from typing import Any, Protocol

from auditor.detectors.security import mask_secrets
from auditor.models import Axis, Finding, Severity, Source
from auditor.report.models import AuditReport

SEVERITY_LABELS = {Severity.CRITICAL: "CRITIQUE", Severity.MAJOR: "MAJEURE", Severity.MINOR: "MINEURE"}
SEVERITY_HEADERS = {Severity.CRITICAL: "Critique", Severity.MAJOR: "Majeure", Severity.MINOR: "Mineure"}
AXIS_LABELS = {Axis.ACCESSIBILITY: "Accessibilité", Axis.SECURITY: "Sécurité", Axis.GREEN_IT: "Green IT"}
SOURCE_LABELS = {Source.STATIC: "statique", Source.LLM: "LLM", Source.EXTERNAL: "outil externe"}
_FENCE_LANGUAGES = {
    ".html": "html",
    ".htm": "html",
    ".php": "php",
    ".js": "javascript",
    ".jsx": "jsx",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".vue": "vue",
    ".css": "css",
    ".scss": "scss",
    ".py": "python",
    ".json": "json",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".java": "java",
    ".go": "go",
    ".rb": "ruby",
    ".sql": "sql",
}
MAX_OCCURRENCES_SHOWN = 12


class SecretMasker:
    """Second line of defence: mask any secret left in the rendered text (e.g. copied by the LLM)."""

    def mask(self, text: str) -> str:
        """Return ``text`` with every detectable secret masked."""
        return mask_secrets(text)


class Renderer(Protocol):
    """A report output format."""

    filename: str

    def render(self, report: AuditReport) -> str:
        """Return the rendered report."""
        ...


def code_block(text: str, path: str) -> str:
    """Return ``text`` as a fenced code block whose fence is longer than any backtick run inside."""
    fence = "```"
    while fence in text:
        fence += "`"
    language = _FENCE_LANGUAGES.get(PurePosixPath(path).suffix.lower(), "")
    return f"{fence}{language}\n{text}\n{fence}"


def location_text(finding: Finding) -> str:
    """Return ``file:line`` and the other occurrences, e.g. ``a.html lignes 12, 18, 25``."""
    lines = sorted({loc.line for loc in (finding.location, *finding.occurrences) if loc.line is not None})
    if not lines:
        return f"`{finding.location.file}`"
    if len(lines) == 1:
        return f"`{finding.location.file}:{lines[0]}`"
    shown = ", ".join(str(n) for n in lines[:MAX_OCCURRENCES_SHOWN])
    more = "…" if len(lines) > MAX_OCCURRENCES_SHOWN else ""
    return f"`{finding.location.file}` lignes {shown}{more}"


class MarkdownRenderer:
    """``AUDIT.md``: summary, priorities, details per axis, coverage, limits, low-confidence appendix."""

    filename = "AUDIT.md"

    def __init__(self, masker: SecretMasker | None = None) -> None:
        """Use the default masker when none is given."""
        self.masker = masker or SecretMasker()

    def render(self, report: AuditReport) -> str:
        """Render the Markdown report."""
        meta, coverage, findings = report.meta, report.coverage, report.findings
        out = [f"# Audit — {meta.repo_name}", ""]
        commit = f" · commit cible `{meta.repo_commit[:7]}`" if meta.repo_commit else ""
        out.append(
            f"> Généré par auditor le {meta.finished_at:%d/%m/%Y à %H:%M}{commit} · "
            f"durée {meta.duration_s / 60:.0f} min"
        )
        if coverage.llm_enabled:
            providers = ", ".join(meta.providers_used) or "aucun"
            out.append(f"> Modèle : {meta.model} ({providers}) · {meta.llm_calls} appels LLM")
        else:
            out.append("> Analyse statique uniquement (LLM non utilisé)")
        if meta.partial:
            skipped = sum(coverage.chunks_skipped_by_axis.values())
            out.append(
                f"> ⚠ Rapport partiel : {meta.partial_reason}, {skipped} morceaux de code non analysés "
                "par le LLM (voir Couverture)"
            )
        out += [
            "",
            "## Synthèse",
            "",
            "| Axe | Critique | Majeure | Mineure | Total |",
            "|---|---|---|---|---|",
        ]
        for axis in Axis:
            row = findings.counts.get(axis.value, {})
            values = [row.get(s.value, 0) for s in Severity]
            out.append(f"| {AXIS_LABELS[axis]} | {' | '.join(map(str, values))} | {sum(values)} |")

        out += ["", "## Corrections prioritaires", ""]
        top = findings.top(10)
        if top:
            out += [
                f"{rank}. [{SEVERITY_LABELS[f.severity]}] {f.rule_id} — {f.title} — {location_text(f)}"
                for rank, f in enumerate(top, start=1)
            ]
        else:
            out.append("Aucun problème détecté.")

        for axis in Axis:
            out += ["", f"## {AXIS_LABELS[axis]}", ""]
            axis_findings = findings.by_axis(axis)
            if not axis_findings:
                out.append(
                    f"Aucun problème détecté sur les {coverage.files_static_scanned} fichiers analysés."
                )
                continue
            for finding in axis_findings:
                out += self._finding(finding)

        out += ["", "## Couverture et méthodologie", ""]
        out.append(
            f"- Fichiers inventoriés : {coverage.files_total}, analysés statiquement : "
            f"{coverage.files_static_scanned}."
        )
        out.append("- Analyse statique : règles déterministes par axe (exécution multiprocessus).")
        if coverage.llm_enabled:
            for axis in Axis:
                done = coverage.chunks_analyzed_by_axis.get(axis.value, 0)
                skipped = coverage.chunks_skipped_by_axis.get(axis.value, 0)
                out.append(f"- LLM {AXIS_LABELS[axis]} : {done} morceaux analysés, {skipped} non analysés.")
        if coverage.external_tools:
            out.append(f"- Outils externes : {', '.join(coverage.external_tools)}.")
        if coverage.skipped_dirs:
            out.append(f"- Dossiers non lus (dépendances, builds) : {', '.join(coverage.skipped_dirs)}.")
        if coverage.skipped_items:
            out += ["", "Morceaux non analysés par le LLM :", ""]
            out += [f"- {item}" for item in coverage.skipped_items[:50]]
            if len(coverage.skipped_items) > 50:
                out.append(f"- … et {len(coverage.skipped_items) - 50} autres")

        out += ["", "## Limites", ""]
        out += [
            "- Les règles statiques sont des heuristiques : elles peuvent manquer des cas "
            "ou en signaler à tort.",
            "- Les constats issus du LLM sont vérifiés (la preuve citée doit exister dans le code) "
            "mais restent à relire.",
            "- La table de dépendances vulnérables embarquée n'est pas exhaustive : "
            "compléter avec npm audit / pip-audit.",
            "- Le contraste n'est vérifié que lorsque les deux couleurs sont déclarées "
            "dans la même règle CSS.",
        ]
        if coverage.errors:
            out += ["", f"Erreurs rencontrées pendant l'analyse ({len(coverage.errors)}) :", ""]
            out += [f"- {error}" for error in coverage.errors[:30]]

        if findings.low_confidence:
            out += ["", "## Annexe — À vérifier (confiance faible)", ""]
            out += [
                f"- [{SEVERITY_LABELS[f.severity]}] {f.rule_id} — {f.title} — {location_text(f)} "
                f"(confiance {f.confidence:.2f})"
                for f in findings.low_confidence
            ]
        return self.masker.mask("\n".join(out) + "\n")

    @staticmethod
    def _finding(finding: Finding) -> list[str]:
        """Render one finding."""
        sources = " + ".join(SOURCE_LABELS[s] for s in sorted(finding.sources, key=lambda s: s.value))
        lines = [
            f"### [{SEVERITY_LABELS[finding.severity]}] {finding.rule_id} — {finding.title}",
            "",
            f"- **Emplacement** : {location_text(finding)}",
        ]
        if finding.evidence:
            lines += ["- **Preuve** :", "", code_block(finding.evidence, finding.location.file), ""]
        if finding.recommendation:
            lines.append(f"- **Correction** : {finding.recommendation}")
        lines += [
            f"- **Source** : {sources or 'inconnue'} · confiance {finding.confidence:.2f} · `{finding.id}`",
            "",
        ]
        return lines


class JsonRenderer:
    """``findings.json``: the full report as JSON."""

    filename = "findings.json"

    def __init__(self, masker: SecretMasker | None = None) -> None:
        """Use the default masker when none is given."""
        self.masker = masker or SecretMasker()

    def render(self, report: AuditReport) -> str:
        """Render the JSON report."""
        # Mask each string before serialising: once JSON-escaped (\"), quotes no longer match the patterns.
        data = self._mask(report.model_dump(mode="json"))
        return json.dumps(data, ensure_ascii=False, indent=2) + "\n"

    def _mask(self, value: Any) -> Any:
        """Mask every string of a JSON-compatible structure."""
        if isinstance(value, str):
            return self.masker.mask(value)
        if isinstance(value, list):
            return [self._mask(item) for item in value]
        if isinstance(value, dict):
            return {key: self._mask(item) for key, item in value.items()}
        return value
