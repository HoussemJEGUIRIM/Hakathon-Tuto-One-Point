import { useState } from "react";

import { api } from "../api/client";
import { useAsync } from "../useAsync";
import { ErrorMessage } from "./ErrorMessage";

interface Props {
  selected: string | null;
  onSelect: (path: string) => void;
}

/** Navigation dans les dossiers autorisés par le serveur (--allow-root) ; seuls des noms de dossiers sont listés. */
export function FolderBrowser({ selected, onSelect }: Props) {
  const [current, setCurrent] = useState("");
  const listing = useAsync(() => api.browse(current), [current]);

  return (
    <div className="browser">
      <div className="browser__bar">
        <span className="browser__path" aria-live="polite">
          {listing.data?.path ?? "Racines autorisées"}
        </span>
        <div className="browser__actions">
          {current && (
            <button type="button" className="button" onClick={() => setCurrent(listing.data?.parent ?? "")}>
              ↑ Remonter
            </button>
          )}
          {listing.data?.path && (
            <button
              type="button"
              className="button button--primary"
              onClick={() => onSelect(listing.data!.path!)}
              aria-pressed={selected === listing.data.path}
            >
              Choisir ce dossier
            </button>
          )}
        </div>
      </div>
      <ErrorMessage error={listing.error} />
      {listing.data && listing.data.dirs.length === 0 && (
        <p className="empty">
          {current
            ? "Aucun sous-dossier."
            : "Aucune racine locale autorisée. Relancez le serveur avec --allow-root <dossier>, ou importez le projet."}
        </p>
      )}
      <ul className="browser__list">
        {listing.data?.dirs.map((dir) => (
          <li key={dir.path}>
            <button type="button" className="browser__item" onClick={() => setCurrent(dir.path)}>
              <span aria-hidden="true">📁</span> {dir.name}
            </button>
          </li>
        ))}
      </ul>
      {selected && (
        <p className="selected">
          Dossier sélectionné : <code>{selected}</code>
        </p>
      )}
    </div>
  );
}
