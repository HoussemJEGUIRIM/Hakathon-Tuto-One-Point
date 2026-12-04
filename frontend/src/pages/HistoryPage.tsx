import { useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import { SEVERITIES, type RunSummary } from "../api/types";
import { ErrorMessage } from "../components/ErrorMessage";
import { SeverityBadge } from "../components/SeverityBadge";
import { formatDate, formatDuration, totalBySeverity } from "../format";
import { useAsync } from "../useAsync";

type SortKey = "date" | "repo" | "critical";

export function HistoryPage() {
  const history = useAsync(() => api.history(), []);
  const jobs = useAsync(() => api.jobs(), []);
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<SortKey>("date");
  const [deleting, setDeleting] = useState<string | null>(null);
  const [deleteError, setDeleteError] = useState<unknown>(null);
  const [notice, setNotice] = useState("");

  async function remove(run: RunSummary) {
    const label = `${run.repo_name} du ${formatDate(run.started_at)}`;
    if (!window.confirm(`Supprimer définitivement l'analyse ${label} ?\nLe rapport (AUDIT.md, findings.json) sera effacé.`)) return;
    setDeleting(run.id);
    setDeleteError(null);
    setNotice("");
    try {
      await api.deleteRun(run.id);
      setNotice(`Analyse ${label} supprimée.`);
      history.reload();
    } catch (error) {
      setDeleteError(error);
    } finally {
      setDeleting(null);
    }
  }

  const runs = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const filtered = (history.data ?? []).filter(
      (run) => !needle || run.repo_name.toLowerCase().includes(needle) || run.report_dir.toLowerCase().includes(needle),
    );
    const compare: Record<SortKey, (a: RunSummary, b: RunSummary) => number> = {
      date: (a, b) => b.started_at.localeCompare(a.started_at),
      repo: (a, b) => a.repo_name.localeCompare(b.repo_name, "fr"),
      critical: (a, b) => totalBySeverity(b.counts, "critical") - totalBySeverity(a.counts, "critical"),
    };
    return [...filtered].sort(compare[sort]);
  }, [history.data, query, sort]);

  const active = (jobs.data ?? []).filter((job) => job.state === "queued" || job.state === "running");

  return (
    <>
      <div className="page-header">
        <h1>Historique des analyses</h1>
        <Link to="/nouvelle-analyse" className="button button--primary">
          Nouvelle analyse
        </Link>
      </div>

      {active.length > 0 && (
        <section className="card" aria-labelledby="en-cours">
          <h2 id="en-cours">En cours</h2>
          <ul className="plain-list">
            {active.map((job) => (
              <li key={job.id}>
                <Link to={`/audits/${job.id}`}>{job.repo_name}</Link> —{" "}
                {job.state === "queued" ? "en file d'attente" : "analyse en cours"}
              </li>
            ))}
          </ul>
        </section>
      )}

      <div className="toolbar">
        <div className="field">
          <label htmlFor="search">Rechercher un dépôt</label>
          <input id="search" type="search" value={query} onChange={(e) => setQuery(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="sort">Trier par</label>
          <select id="sort" value={sort} onChange={(e) => setSort(e.target.value as SortKey)}>
            <option value="date">Date (récent d'abord)</option>
            <option value="repo">Nom du dépôt</option>
            <option value="critical">Constats critiques</option>
          </select>
        </div>
        <button type="button" className="button" onClick={history.reload}>
          Actualiser
        </button>
      </div>

      <ErrorMessage error={history.error} />
      <ErrorMessage error={deleteError} />
      <p className="visually-hidden" role="status" aria-live="polite">
        {notice}
      </p>
      {history.loading && !history.data && <p aria-live="polite">Chargement…</p>}
      {history.data && runs.length === 0 && (
        <p className="empty">
          {query ? "Aucune analyse ne correspond à la recherche." : "Aucune analyse pour le moment."}{" "}
          <Link to="/nouvelle-analyse">Lancer une analyse</Link>
        </p>
      )}

      {runs.length > 0 && (
        <div className="table-wrapper">
          <table className="table">
            <caption className="visually-hidden">
              {runs.length} analyse(s), triées par {sort === "date" ? "date" : sort === "repo" ? "nom" : "constats critiques"}
            </caption>
            <thead>
              <tr>
                <th scope="col">Dépôt</th>
                <th scope="col">Date</th>
                <th scope="col">Durée</th>
                <th scope="col">Constats</th>
                <th scope="col">Statut</th>
                <th scope="col">LLM</th>
                <th scope="col">
                  <span className="visually-hidden">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => (
                <tr key={run.id}>
                  <th scope="row">
                    <Link to={`/analyses/${run.id}`}>{run.repo_name}</Link>
                    <span className="muted small block">{run.report_dir}</span>
                  </th>
                  <td>{formatDate(run.started_at)}</td>
                  <td>{formatDuration(run.duration_s)}</td>
                  <td>
                    <span className="badges">
                      {SEVERITIES.map((severity) => (
                        <SeverityBadge key={severity} severity={severity} count={totalBySeverity(run.counts, severity)} />
                      ))}
                    </span>
                  </td>
                  <td>
                    {run.partial ? (
                      <span className="status status--partial" title={run.partial_reason}>
                        Partiel
                      </span>
                    ) : (
                      <span className="status status--ok">Complet</span>
                    )}
                  </td>
                  <td className="small">
                    {run.llm_calls > 0 ? `${run.llm_calls} appels · ${run.providers_used.join(", ") || "—"}` : "statique seul"}
                  </td>
                  <td>
                    <button
                      type="button"
                      className="button button--danger button--small"
                      onClick={() => remove(run)}
                      disabled={deleting !== null}
                      aria-label={`Supprimer l'analyse ${run.repo_name} du ${formatDate(run.started_at)}`}
                    >
                      {deleting === run.id ? "Suppression…" : "Supprimer"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
