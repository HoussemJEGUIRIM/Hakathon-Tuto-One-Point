import { type DragEvent, type FormEvent, type KeyboardEvent, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import { api, type FolderFile } from "../api/client";
import { AXES, AXIS_LABELS, type Axis, type AuditSource } from "../api/types";
import { ErrorMessage } from "../components/ErrorMessage";
import { FolderBrowser } from "../components/FolderBrowser";
import { filesFromDrop, filesFromInput } from "../folderFiles";
import { formatSize } from "../format";
import { useAsync } from "../useAsync";

type Tab = "local" | "upload";

interface Selection {
  kind: "zip" | "folder";
  label: string;
  bytes: number;
  count: number;
  zip?: File;
  files?: FolderFile[];
}

export function NewAuditPage() {
  const navigate = useNavigate();
  const health = useAsync(() => api.health(), []);
  const [tab, setTab] = useState<Tab>("local");
  const [localPath, setLocalPath] = useState<string | null>(null);
  const [selection, setSelection] = useState<Selection | null>(null);
  const [axes, setAxes] = useState<Axis[]>([...AXES]);
  const [useLlm, setUseLlm] = useState(true);
  const [budget, setBudget] = useState("");
  const [busy, setBusy] = useState(false);
  const [uploadRatio, setUploadRatio] = useState<number | null>(null);
  const [error, setError] = useState<unknown>(null);

  const limits = health.data?.limits;
  const tooBig = !!(selection && limits && selection.bytes > limits.max_upload_mb * 1024 * 1024);
  const tooMany = !!(selection && limits && selection.count > limits.max_files);
  const ready =
    axes.length > 0 && !busy && (tab === "local" ? !!localPath : !!selection && !tooBig && !tooMany);

  function toggleAxis(axis: Axis) {
    setAxes((current) => (current.includes(axis) ? current.filter((a) => a !== axis) : [...current, axis]));
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!ready) return;
    setBusy(true);
    setError(null);
    try {
      let source: AuditSource;
      if (tab === "local") {
        source = { type: "local", path: localPath! };
      } else {
        setUploadRatio(0);
        const info =
          selection!.kind === "zip"
            ? await api.uploadZip(selection!.zip!, setUploadRatio)
            : await api.uploadFolder(selection!.files!, selection!.label, setUploadRatio);
        source = { type: "upload", upload_id: info.upload_id };
      }
      const maxCalls = budget.trim() === "" ? null : Number(budget);
      const job = await api.createAudit({ source, axes, use_llm: useLlm, max_llm_calls: useLlm ? maxCalls : 0 });
      navigate(`/audits/${job.id}`);
    } catch (reason) {
      setError(reason);
    } finally {
      setBusy(false);
      setUploadRatio(null);
    }
  }

  return (
    <>
      <h1>Nouvelle analyse</h1>
      <form onSubmit={submit} className="stack-lg">
        <section className="card">
          <h2>1. Dépôt à auditer</h2>
          <Tabs value={tab} onChange={setTab} />
          <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`} className="tabpanel">
            {tab === "local" ? (
              <FolderBrowser selected={localPath} onSelect={setLocalPath} />
            ) : (
              <UploadPanel selection={selection} onSelect={setSelection} maxMb={limits?.max_upload_mb} />
            )}
            {tooBig && (
              <p className="alert alert--error" role="alert">
                Envoi trop volumineux : {formatSize(selection!.bytes)} pour {limits!.max_upload_mb} Mo autorisés.
              </p>
            )}
            {tooMany && (
              <p className="alert alert--error" role="alert">
                Trop de fichiers : {selection!.count} pour {limits!.max_files} autorisés.
              </p>
            )}
          </div>
        </section>

        <section className="card">
          <h2>2. Options</h2>
          <fieldset className="fieldset">
            <legend>Axes audités</legend>
            {AXES.map((axis) => (
              <label key={axis} className="check">
                <input type="checkbox" checked={axes.includes(axis)} onChange={() => toggleAxis(axis)} />
                {AXIS_LABELS[axis]}
              </label>
            ))}
            {axes.length === 0 && <p className="small error-text">Choisissez au moins un axe.</p>}
          </fieldset>
          <label className="check">
            <input type="checkbox" checked={useLlm} onChange={(e) => setUseLlm(e.target.checked)} />
            Utiliser les LLM ({health.data?.providers.join(", ") || "aucun provider configuré"})
          </label>
          {useLlm && (
            <div className="field narrow-field">
              <label htmlFor="budget">Budget d'appels LLM</label>
              <input
                id="budget"
                type="number"
                min={0}
                max={10000}
                inputMode="numeric"
                placeholder="auditor.toml"
                value={budget}
                onChange={(e) => setBudget(e.target.value)}
                aria-describedby="budget-help"
              />
              <span id="budget-help" className="small muted">
                Vide : valeur de auditor.toml.
              </span>
            </div>
          )}
        </section>

        <ErrorMessage error={error} />
        {uploadRatio !== null && (
          <div className="field">
            <label htmlFor="upload-progress">Envoi des fichiers</label>
            <progress id="upload-progress" max={1} value={uploadRatio}>
              {Math.round(uploadRatio * 100)} %
            </progress>
          </div>
        )}
        <div>
          <button type="submit" className="button button--primary button--large" disabled={!ready}>
            {busy ? "Préparation…" : "Lancer l'audit"}
          </button>
        </div>
      </form>
    </>
  );
}

function Tabs({ value, onChange }: { value: Tab; onChange: (tab: Tab) => void }) {
  const tabs: { id: Tab; label: string }[] = [
    { id: "local", label: "Dossier local" },
    { id: "upload", label: "Importer (dossier ou .zip)" },
  ];

  function onKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
    const next = value === "local" ? "upload" : "local";
    onChange(next);
    document.getElementById(`tab-${next}`)?.focus();
  }

  return (
    <div role="tablist" aria-label="Source du dépôt" className="tabs">
      {tabs.map((tab) => (
        <button
          key={tab.id}
          id={`tab-${tab.id}`}
          type="button"
          role="tab"
          aria-selected={value === tab.id}
          aria-controls={`panel-${tab.id}`}
          tabIndex={value === tab.id ? 0 : -1}
          className="tab"
          onClick={() => onChange(tab.id)}
          onKeyDown={onKeyDown}
        >
          {tab.label}
        </button>
      ))}
    </div>
  );
}

interface UploadProps {
  selection: Selection | null;
  onSelect: (selection: Selection | null) => void;
  maxMb?: number;
}

function UploadPanel({ selection, onSelect, maxMb }: UploadProps) {
  const folderInput = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    // Attribut non standard : absent des types React, posé à la main.
    folderInput.current?.setAttribute("webkitdirectory", "");
  }, []);

  function chooseZip(file: File | undefined) {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".zip")) {
      setError(new Error("Seules les archives .zip sont acceptées."));
      return;
    }
    setError(null);
    onSelect({ kind: "zip", label: file.name, bytes: file.size, count: 1, zip: file });
  }

  function chooseFolder(files: FolderFile[]) {
    if (files.length === 0) {
      setError(new Error("Aucun fichier à envoyer dans ce dossier."));
      return;
    }
    setError(null);
    const label = files[0].path.split("/")[0] || "depot";
    onSelect({
      kind: "folder",
      label,
      files,
      count: files.length,
      bytes: files.reduce((sum, f) => sum + f.file.size, 0),
    });
  }

  async function onDrop(event: DragEvent) {
    event.preventDefault();
    setDragging(false);
    try {
      const { files, zip } = await filesFromDrop(event.dataTransfer.items);
      if (zip) chooseZip(zip);
      else chooseFolder(files);
    } catch (reason) {
      setError(reason);
    }
  }

  return (
    <div className="stack">
      <div
        className={`dropzone${dragging ? " dropzone--active" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
      >
        <p>Glissez-déposez un dossier ou une archive .zip ici, ou :</p>
        <div className="row">
          <label className="button">
            Choisir un dossier
            <input
              ref={folderInput}
              type="file"
              multiple
              className="visually-hidden"
              onChange={(e) => e.target.files && chooseFolder(filesFromInput(e.target.files))}
            />
          </label>
          <label className="button">
            Choisir un .zip
            <input
              type="file"
              accept=".zip,application/zip"
              className="visually-hidden"
              onChange={(e) => chooseZip(e.target.files?.[0])}
            />
          </label>
        </div>
        <p className="small muted">
          Maximum {maxMb ?? "…"} Mo. Les dossiers .git, node_modules, dist, build… ne sont pas envoyés. Les fichiers
          sont analysés sans jamais être exécutés, puis supprimés du serveur après l'audit.
        </p>
      </div>
      <ErrorMessage error={error} />
      {selection && (
        <p className="selected">
          {selection.kind === "zip" ? "Archive" : "Dossier"} : <strong>{selection.label}</strong> —{" "}
          {selection.kind === "folder" && `${selection.count} fichier(s), `}
          {formatSize(selection.bytes)}{" "}
          <button type="button" className="link-button" onClick={() => onSelect(null)}>
            Retirer
          </button>
        </p>
      )}
    </div>
  );
}
