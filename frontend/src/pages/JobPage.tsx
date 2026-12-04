import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { api } from "../api/client";
import { AXIS_LABELS, type Job, type JobState } from "../api/types";
import { ErrorMessage } from "../components/ErrorMessage";
import { formatTime } from "../format";

const POLL_MS = 1500;

const STATE_LABELS: Record<JobState, string> = {
  queued: "En file d'attente",
  running: "Analyse en cours",
  done: "Terminé",
  failed: "Échec",
  cancelled: "Annulé",
};

export function JobPage() {
  const { id = "" } = useParams();
  const [job, setJob] = useState<Job>();
  const [error, setError] = useState<unknown>(null);
  const [cancelling, setCancelling] = useState(false);

  useEffect(() => {
    let alive = true;
    let timer: number | undefined;
    async function poll() {
      try {
        const next = await api.job(id);
        if (!alive) return;
        setJob(next);
        setError(null);
        if (next.state === "queued" || next.state === "running") timer = window.setTimeout(poll, POLL_MS);
      } catch (reason) {
        if (alive) setError(reason);
      }
    }
    poll();
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [id]);

  async function cancel() {
    setCancelling(true);
    try {
      await api.cancelJob(id);
    } catch (reason) {
      setError(reason);
    }
  }

  if (!job) return error ? <ErrorMessage error={error} /> : <p aria-live="polite">Chargement…</p>;

  const active = job.state === "queued" || job.state === "running";
  const p = job.progress;

  return (
    <>
      <nav aria-label="Fil d'Ariane" className="breadcrumb">
        <Link to="/">Historique</Link> › <span aria-current="page">Audit de {job.repo_name}</span>
      </nav>
      <div className="page-header">
        <h1>Audit de {job.repo_name}</h1>
        {active && (
          <button type="button" className="button button--danger" onClick={cancel} disabled={cancelling}>
            {cancelling ? "Annulation…" : "Annuler"}
          </button>
        )}
      </div>
      <ErrorMessage error={error} />

      <section className="card">
        <p className={`status status--${job.state}`} role="status" aria-live="polite">
          {STATE_LABELS[job.state]}
          {job.partial && job.state !== "running" ? " (rapport partiel)" : ""}
        </p>
        <p className="small muted">
          Source : {job.source === "local" ? "dossier local" : "import"} · axes :{" "}
          {job.axes.length ? job.axes.map((a) => AXIS_LABELS[a]).join(", ") : "auditor.toml"} · LLM :{" "}
          {job.use_llm ? "oui" : "non"} · démarré à {formatTime(job.started_at)}
        </p>
        {job.error && (
          <p className={`alert ${job.state === "cancelled" ? "alert--warning" : "alert--error"}`}>{job.error}</p>
        )}
        {job.report_id && (
          <p>
            <Link to={`/analyses/${job.report_id}`} className="button button--primary">
              Voir le rapport
            </Link>
          </p>
        )}
      </section>

      {p && (
        <section className="card" aria-labelledby="progression">
          <h2 id="progression">Progression</h2>
          <Meter id="m-files" label="Fichiers lus" value={p.files_read} max={p.files_total} />
          <Meter id="m-static" label="Analyse statique" value={p.static_done} max={p.files_total} />
          {p.llm_enabled && <Meter id="m-llm" label="Analyse LLM" value={p.llm_done} max={p.llm_scheduled} />}
          <ul className="plain-list small">
            {p.llm_enabled && (
              <>
                <li>
                  Par provider :{" "}
                  {Object.entries(p.by_provider)
                    .map(([name, count]) => `${name} ${count}`)
                    .join(", ") || "aucun pour l'instant"}
                </li>
                <li>
                  En file : {p.llm_queued} · échecs : {p.llm_failures}
                  {p.eta ? ` · fin estimée ${formatTime(p.eta)}` : ""}
                </li>
              </>
            )}
            <li>Constats bruts : {p.raw_findings}</li>
          </ul>
        </section>
      )}

      {job.log && job.log.length > 0 && (
        <details className="card" open={job.state === "failed"}>
          <summary>
            <h2 className="inline-heading">Journal ({job.log.length} lignes)</h2>
          </summary>
          <pre className="code code--log">{job.log.join("\n")}</pre>
        </details>
      )}
    </>
  );
}

function Meter({ id, label, value, max }: { id: string; label: string; value: number; max: number }) {
  return (
    <div className="meter">
      <label htmlFor={id}>
        {label} <span className="muted">{max > 0 ? `${value}/${max}` : "…"}</span>
      </label>
      <progress id={id} max={Math.max(max, 1)} value={max > 0 ? value : undefined} />
    </div>
  );
}
