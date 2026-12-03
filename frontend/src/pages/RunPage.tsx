import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { api } from "../api/client";
import {
  AXES,
  AXIS_LABELS,
  SEVERITIES,
  SOURCE_LABELS,
  type Axis,
  type Finding,
  type Severity,
  type Source,
} from "../api/types";
import { ErrorMessage } from "../components/ErrorMessage";
import { FindingItem } from "../components/FindingItem";
import { SeverityBadge } from "../components/SeverityBadge";
import { formatDate, formatDuration } from "../format";
import { useAsync } from "../useAsync";

const SEVERITY_RANK: Record<Severity, number> = { critical: 0, major: 1, minor: 2 };

export function RunPage() {
  const { id = "" } = useParams();
  const run = useAsync(() => api.run(id), [id]);
  const [axis, setAxis] = useState<Axis | "">("");
  const [severity, setSeverity] = useState<Severity | "">("");
  const [source, setSource] = useState<Source | "">("");
  const [query, setQuery] = useState("");
  const [downloadError, setDownloadError] = useState<unknown>(null);

  const findings = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const matches = (f: Finding) =>
      (!axis || f.axis === axis) &&
      (!severity || f.severity === severity) &&
      (!source || f.sources.includes(source)) &&
      (!needle ||
        f.location.file.toLowerCase().includes(needle) ||
        f.rule_id.toLowerCase().includes(needle) ||
        f.title.toLowerCase().includes(needle));
    return (run.data?.findings.reported ?? [])
      .filter(matches)
      .sort((a, b) => SEVERITY_RANK[a.severity] - SEVERITY_RANK[b.severity] || a.location.file.localeCompare(b.location.file));
  }, [run.data, axis, severity, source, query]);

  if (run.error) {
    return (
      <>
        <ErrorMessage error={run.error} />
        <Link to="/">Retour à l'historique</Link>
      </>
    );
  }
  if (!run.data) return <p aria-live="polite">Chargement…</p>;

  const { meta, coverage, findings: all } = run.data;
  const duration = (new Date(meta.finished_at).getTime() - new Date(meta.started_at).getTime()) / 1000;

  async function download() {
    setDownloadError(null);
    try {
      await api.downloadMarkdown(id, meta.repo_name);
    } catch (error) {
      setDownloadError(error);
    }
  }

  return (
    <>
      <nav aria-label="Fil d'Ariane" className="breadcrumb">
        <Link to="/">Historique</Link> › <span aria-current="page">{meta.repo_name}</span>
      </nav>
      <div className="page-header">
        <h1>Audit — {meta.repo_name}</h1>
        <button type="button" className="button" onClick={download}>
          Télécharger AUDIT.md
        </button>
      </div>
      <ErrorMessage error={downloadError} />

      {meta.partial && (
        <p className="alert alert--warning">
          Rapport partiel : {meta.partial_reason || "analyse interrompue"}.
        </p>
      )}

      <dl className="meta-grid">
        <div>
          <dt>Date</dt>
          <dd>{formatDate(meta.started_at)}</dd>
        </div>
        <div>
          <dt>Durée</dt>
          <dd>{formatDuration(duration)}</dd>
        </div>
        <div>
          <dt>Fichiers</dt>
          <dd>
            {coverage.files_total} inventoriés · {coverage.files_static_scanned} analysés
          </dd>
        </div>
        <div>
          <dt>LLM</dt>
          <dd>
            {coverage.llm_enabled
              ? `${meta.llm_calls} appels (${meta.llm_failures} échecs) · ${meta.providers_used.join(", ") || "—"}`
              : "non utilisé"}
          </dd>
        </div>
        {meta.repo_commit && (
          <div>
            <dt>Commit</dt>
            <dd>
              <code>{meta.repo_commit.slice(0, 12)}</code>
            </dd>
          </div>
        )}
      </dl>

      <section aria-labelledby="synthese" className="card">
        <h2 id="synthese">Synthèse</h2>
        <table className="table table--compact">
          <thead>
            <tr>
              <th scope="col">Axe</th>
              {SEVERITIES.map((s) => (
                <th scope="col" key={s}>
                  <SeverityBadge severity={s} />
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {AXES.map((a) => (
              <tr key={a}>
                <th scope="row">{AXIS_LABELS[a]}</th>
                {SEVERITIES.map((s) => (
                  <td key={s}>{all.counts[a]?.[s] ?? 0}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section aria-labelledby="constats">
        <h2 id="constats">
          Constats <span className="muted">({findings.length} sur {all.reported.length})</span>
        </h2>
        <div className="toolbar">
          <div className="field">
            <label htmlFor="f-axis">Axe</label>
            <select id="f-axis" value={axis} onChange={(e) => setAxis(e.target.value as Axis | "")}>
              <option value="">Tous</option>
              {AXES.map((a) => (
                <option key={a} value={a}>
                  {AXIS_LABELS[a]}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="f-severity">Sévérité</label>
            <select id="f-severity" value={severity} onChange={(e) => setSeverity(e.target.value as Severity | "")}>
              <option value="">Toutes</option>
              {SEVERITIES.map((s) => (
                <option key={s} value={s}>
                  {s === "critical" ? "Critique" : s === "major" ? "Majeure" : "Mineure"}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="f-source">Source</label>
            <select id="f-source" value={source} onChange={(e) => setSource(e.target.value as Source | "")}>
              <option value="">Toutes</option>
              {(Object.keys(SOURCE_LABELS) as Source[]).map((s) => (
                <option key={s} value={s}>
                  {SOURCE_LABELS[s]}
                </option>
              ))}
            </select>
          </div>
          <div className="field field--grow">
            <label htmlFor="f-query">Fichier, règle ou titre</label>
            <input id="f-query" type="search" value={query} onChange={(e) => setQuery(e.target.value)} />
          </div>
        </div>
        {findings.length === 0 ? (
          <p className="empty">Aucun constat ne correspond aux filtres.</p>
        ) : (
          <ul className="findings">
            {findings.map((finding) => (
              <FindingItem key={finding.id} finding={finding} />
            ))}
          </ul>
        )}
      </section>

      {all.low_confidence.length > 0 && (
        <details className="card">
          <summary>
            <h2 className="inline-heading">Annexe : constats à faible confiance ({all.low_confidence.length})</h2>
          </summary>
          <ul className="findings">
            {all.low_confidence.map((finding) => (
              <FindingItem key={finding.id} finding={finding} />
            ))}
          </ul>
        </details>
      )}

      <details className="card">
        <summary>
          <h2 className="inline-heading">Couverture de l'analyse</h2>
        </summary>
        <ul className="plain-list">
          {AXES.map((a) => (
            <li key={a}>
              {AXIS_LABELS[a]} : {coverage.chunks_analyzed_by_axis[a] ?? 0} morceau(x) analysé(s) par le LLM,{" "}
              {coverage.chunks_skipped_by_axis[a] ?? 0} non analysé(s)
            </li>
          ))}
          <li>Outils externes : {coverage.external_tools.join(", ") || "aucun"}</li>
          <li>Dossiers non lus : {coverage.skipped_dirs.join(", ") || "aucun"}</li>
        </ul>
        {coverage.errors.length > 0 && (
          <>
            <h3>Erreurs ({coverage.errors.length})</h3>
            <pre className="code">{coverage.errors.join("\n")}</pre>
          </>
        )}
      </details>
    </>
  );
}
