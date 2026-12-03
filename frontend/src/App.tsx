import { type FormEvent, useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";

import { setUnauthorizedHandler } from "./api/client";
import { getToken, setToken } from "./auth";
import { HistoryPage } from "./pages/HistoryPage";
import { JobPage } from "./pages/JobPage";
import { NewAuditPage } from "./pages/NewAuditPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { RunPage } from "./pages/RunPage";

export function App() {
  const [hasToken, setHasToken] = useState(() => getToken() !== null);

  useEffect(() => setUnauthorizedHandler(() => setHasToken(false)), []);

  return (
    <>
      <a className="skip-link" href="#contenu">
        Aller au contenu
      </a>
      <header className="topbar">
        <div className="topbar__inner">
          <NavLink to="/" className="brand">
            auditor
          </NavLink>
          <nav aria-label="Navigation principale">
            <ul className="nav">
              <li>
                <NavLink to="/" end>
                  Historique
                </NavLink>
              </li>
              <li>
                <NavLink to="/nouvelle-analyse">Nouvelle analyse</NavLink>
              </li>
            </ul>
          </nav>
        </div>
      </header>
      <main id="contenu" className="container" tabIndex={-1}>
        {hasToken ? (
          <Routes>
            <Route path="/" element={<HistoryPage />} />
            <Route path="/nouvelle-analyse" element={<NewAuditPage />} />
            <Route path="/analyses/:id" element={<RunPage />} />
            <Route path="/audits/:id" element={<JobPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Routes>
        ) : (
          <TokenForm onToken={() => setHasToken(true)} />
        )}
      </main>
    </>
  );
}

function TokenForm({ onToken }: { onToken: () => void }) {
  const [value, setValue] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!value.trim()) return;
    setToken(value.trim());
    onToken();
  }

  return (
    <section className="card narrow">
      <h1>Connexion</h1>
      <p>
        Ouvrez l'adresse complète affichée par <code>python -m auditor serve</code> (elle contient{" "}
        <code>#token=…</code>), ou collez le jeton ci-dessous. Le jeton change à chaque démarrage du serveur.
      </p>
      <form onSubmit={submit} className="stack">
        <label htmlFor="token">Jeton de session</label>
        <input
          id="token"
          type="password"
          autoComplete="off"
          spellCheck={false}
          value={value}
          onChange={(event) => setValue(event.target.value)}
        />
        <button type="submit" className="button button--primary">
          Se connecter
        </button>
      </form>
    </section>
  );
}
