# Étape 08 — Interface web et déploiement Docker

## But

Rendre l'audit utilisable sans terminal :

1. **consulter l'historique** des analyses (`reports/**/findings.json`) et explorer leurs constats ;
2. **lancer un audit** sur un dossier de la machine ou sur un dépôt **envoyé** depuis le navigateur (dossier ou `.zip`) ;
3. **suivre l'audit en direct** (progression, providers, journal), l'annuler, ouvrir le rapport.

Le moteur ne change pas : l'interface appelle `AuditPipeline` comme la CLI. La contrainte forte est la **sécurité des envois** : un dépôt envoyé est un contenu hostile par hypothèse.

## Fichiers

```text
auditor/web/
  __init__.py      # create_app, WebSettings
  app.py           # FastAPI : routes /api/*, /healthz, service du frontend construit (SPA)
  security.py      # middleware ASGI : Host, Origin, jeton, taille du corps, en-têtes
  paths.py         # safe_relative_path, safe_join, resolve_allowed_dir, safe_repo_name
  uploads.py       # UploadStore : ingestion zip / dossier sûre, workspaces .auditor-uploads/<id>
  history.py       # HistoryIndex : index des rapports, identifiants opaques
  jobs.py          # JobManager : file d'audits, un à la fois, progression, annulation
frontend/          # React 18 + Vite + TypeScript + react-router
  src/api/         # client fetch (jeton Bearer), types miroirs de l'API
  src/pages/       # HistoryPage, RunPage, NewAuditPage, JobPage
  src/components/  # FindingItem, FolderBrowser, SeverityBadge, ErrorMessage
  src/auth.ts      # lecture du jeton dans #token=…, sessionStorage
Dockerfile         # build multi-étapes : node (frontend) → venv Python → image finale non-root
docker-compose.yml # déploiement durci (read-only, cap_drop ALL, port sur 127.0.0.1)
```

Changements du moteur, minimes et réutilisés par la CLI :

| Fichier | Changement |
|---|---|
| `commands.py` | `prepare_audit()` : résolution des options depuis `auditor.toml` + création du pool, partagée CLI / web |
| `pipeline/progress.py` | `ProgressSnapshot` : état structuré de chaque étape ; la ligne console en est le rendu (`line()`) |
| `pipeline/orchestrator.py` | paramètre `on_progress` de `AuditPipeline`, appelé à chaque tick de progression |
| `cli.py` | sous-commande `serve` |

## Composants

```mermaid
flowchart LR
    B[Navigateur<br/>React SPA] -- "HTTP + Bearer" --> M[SecurityMiddleware<br/>Host · Origin · jeton · taille]
    M --> API[FastAPI<br/>routes /api]
    API --> H[HistoryIndex]
    API --> U[UploadStore]
    API --> J[JobManager]
    API --> FS[resolve_allowed_dir<br/>racines autorisées]
    H --> R[(reports/)]
    U --> W[(.auditor-uploads/&lt;id&gt;)]
    J -->|un audit à la fois| P[AuditPipeline]
    P --> R
    P -->|on_progress| J
    FS --> L[(dossiers locaux<br/>--allow-root)]
    P --> L
    P --> W
```

## Diagramme de classes

```mermaid
classDiagram
    class WebSettings {
        reports_dir: Path
        uploads_dir: Path
        allowed_roots: list~Path~
        token: str
        limits: UploadLimits
        extra_hosts: list~str~
    }
    class SecurityMiddleware {
        +__call__(scope, receive, send)
        -_refusal(headers, method, is_api)
    }
    class UploadStore {
        +ingest_zip(data, filename) UploadInfo
        +ingest_files(files, name) UploadInfo
        +claim(upload_id) UploadInfo
        +remove(upload_id) bool
        +purge_stale(max_age_s) int
    }
    class UploadLimits {
        max_request_bytes
        max_extracted_bytes
        max_file_bytes
        max_files
        max_ratio
    }
    class HistoryIndex {
        +scan() list~RunSummary~
        +load(id) dict
        +markdown(id) str
    }
    class JobManager {
        +submit(AuditRequest) Job
        +cancel(job_id) bool
        +get(job_id) Job
        -_run(job)
    }
    class Job {
        id
        state: JobState
        progress: dict
        log: deque
        report_id
    }
    WebSettings --> UploadLimits
    UploadStore --> UploadLimits
    JobManager --> HistoryIndex
    JobManager "1" --> "*" Job
    Job --> AuditRequest
    AuditRequest --> UploadInfo
```

## API

Toutes les routes `/api` exigent `Authorization: Bearer <jeton>`.

| Méthode | Route | Rôle |
|---|---|---|
| GET | `/healthz` | healthcheck du conteneur, **sans jeton**, ne révèle rien |
| GET | `/api/health` | version, noms des providers, racines locales, limites d'envoi |
| GET | `/api/history` | résumés des analyses (dépôt, date, durée, compteurs, statut) |
| GET | `/api/history/{id}` | `findings.json` complet |
| GET | `/api/history/{id}/audit.md` | `AUDIT.md` en pièce jointe (jamais rendu en HTML) |
| GET | `/api/fs?path=` | sous-dossiers d'un dossier autorisé (racines si `path` vide) |
| POST | `/api/uploads` | multipart : `archive` (zip) **ou** `files` + `paths` (dossier) → `upload_id` |
| DELETE | `/api/uploads/{id}` | supprime un envoi non audité |
| POST | `/api/audits` | `{source: local\|upload, axes, use_llm, max_llm_calls}` → job |
| GET | `/api/audits`, `/api/audits/{id}` | état, `ProgressSnapshot`, journal masqué, `report_id` à la fin |
| DELETE | `/api/audits/{id}` | annule : le pipeline écrit son rapport partiel |

Les identifiants (`run`, `upload`, `job`) sont validés par expression régulière **avant** toute recherche, puis cherchés dans une table du serveur : aucun chemin venu du client n'est ouvert.

## Séquences

### Envoi d'un dépôt puis audit

```mermaid
sequenceDiagram
    actor U as Utilisateur
    participant F as Frontend
    participant M as SecurityMiddleware
    participant A as API
    participant S as UploadStore
    participant J as JobManager
    participant P as AuditPipeline

    U->>F: dépose un dossier ou un .zip
    F->>F: ignore .git, node_modules, dist… ; vérifie taille et nombre
    F->>M: POST /api/uploads (multipart, Bearer)
    M->>M: Host local ? Origin locale ? jeton ? Content-Length ≤ max ?
    M->>A: corps plafonné octet par octet
    A->>S: ingest_zip / ingest_files (thread)
    S->>S: chemins validés, symlinks refusés, tailles et ratio comptés en flux
    S-->>A: UploadInfo (id, nom, nb fichiers)
    A-->>F: 201 {upload_id}
    F->>A: POST /api/audits {source: upload}
    A->>S: claim(upload_id)  (un envoi = un audit)
    A->>J: submit(AuditRequest)
    A-->>F: 202 {job}
    loop toutes les 1,5 s
        F->>A: GET /api/audits/{id}
        A-->>F: état + ProgressSnapshot + journal
    end
    J->>P: run(workspace)
    P-->>J: on_progress(snapshot)
    P-->>J: AuditOutcome (rapport dans reports/<dépôt>/<horodatage>/)
    J->>S: supprime le workspace
    F->>A: GET /api/history/{report_id}
```

### Dossier local

```mermaid
sequenceDiagram
    participant F as Frontend
    participant A as API
    participant J as JobManager
    F->>A: GET /api/fs  (racines)
    F->>A: GET /api/fs?path=…  (navigation)
    A->>A: resolve(strict) puis is_relative_to(racine)
    F->>A: POST /api/audits {source: local, path}
    A->>A: même contrôle ; refus 403 hors racine
    A->>J: submit
```

### Historique

`HistoryIndex.scan()` parcourt `reports/` sur 3 niveaux, sans suivre les liens ni les dossiers cachés (`.checkpoint`), lit `meta` + `counts` de chaque `findings.json` (50 Mo max) et met le résultat en cache selon la date de modification. Les audits lancés depuis l'interface écrivent dans `reports/<dépôt>/<AAAAMMJJ-HHMMSS>/` : l'historique est conservé au lieu d'être écrasé. Les rapports CLI (`reports/<dépôt>/`) restent listés.

## Frontend

| Page | Route | Contenu |
|---|---|---|
| `HistoryPage` | `/` | tableau des analyses, recherche, tri, audits en cours |
| `RunPage` | `/analyses/:id` | synthèse axe × sévérité, filtres (axe, sévérité, source, texte), constats dépliables, annexe faible confiance, couverture, téléchargement `AUDIT.md` |
| `NewAuditPage` | `/nouvelle-analyse` | onglets « Dossier local » (`FolderBrowser`) / « Importer » (glisser-déposer, dossier ou zip), axes, LLM, budget |
| `JobPage` | `/audits/:id` | progression (fichiers, statique, LLM, providers, ETA), journal, annulation, lien vers le rapport |

- **Données** : `fetch` avec en-tête `Authorization`. Suivi par **polling** (1,5 s) : `EventSource` ne permet pas d'envoyer d'en-tête, et le polling survit aux redémarrages.
- **Envoi** : `XMLHttpRequest` pour la barre de progression d'upload ; chemin relatif de chaque fichier dans un champ `paths` parallèle.
- **Accessibilité** (cohérent avec l'axe audité) : lien d'évitement, labels explicites, onglets ARIA au clavier, `aria-live` pour la progression, focus visible, contrastes AA clair et sombre, couleur jamais seule porteuse d'information.
- **Dev** : `npm run dev` (port 5173) avec proxy `/api` vers `127.0.0.1:8765` : une seule origine, pas de CORS.

## Sécurité

### Exposition

- Écoute sur **127.0.0.1** par défaut ; toute autre adresse affiche un avertissement.
- **Jeton de session** : aléatoire (`secrets.token_urlsafe(32)`) à chaque démarrage, ou fixe via `AUDITOR_WEB_TOKEN` (≥ 32 caractères, Docker). Transmis dans le **fragment** de l'URL (`#token=…`, jamais envoyé au serveur ni journalisé), retiré de la barre d'adresse, gardé en `sessionStorage`, envoyé en en-tête. Comparaison en temps constant.
- **Pas de cookie** : le navigateur n'envoie jamais le jeton tout seul, donc pas de CSRF classique ; en plus, toute requête modifiante avec une `Origin` non locale est refusée.

### Menaces et parades

| Menace | Parade | Test |
|---|---|---|
| **Zip Slip** / traversée (`../`, `/etc`, `C:\`, `\\srv\`) | `safe_relative_path` refuse absolu, lecteur, UNC, `..`, `.`, segments vides ; `safe_join` vérifie le chemin **résolu** sous la destination | `test_web_paths`, `test_zip_slip_is_refused_and_nothing_is_left` |
| Lien symbolique dans l'archive | entrée refusée (`S_IFLNK`) ; écriture en `open(..., "xb")` qui ne suit ni n'écrase rien | `test_symlink_member_is_refused` |
| **Bombe zip** | taille décompressée **réelle** comptée pendant la copie : plafond total (500 Mo), par fichier (50 Mo), ratio ≤ 100 au-delà de 1 Mo ; tailles annoncées jamais crues | `test_zip_bomb_ratio_is_refused`, `test_total_extracted_size_is_capped_on_real_bytes` |
| Épuisement disque / mémoire | corps HTTP plafonné (`Content-Length` **et** octets reçus) ; ≤ 20 000 fichiers ; profondeur ≤ 64 ; workspaces supprimés après l'audit et purgés après 24 h | `test_body_size_is_capped`, `test_too_many_files` |
| Noms Windows piégés (`CON`, `NUL.txt`, `a:stream`, `nom.`) | refusés par `safe_relative_path` | `test_safe_relative_path_refuses` |
| **Exécution de code** via le dépôt envoyé (`.git/config` → `core.fsmonitor`, hooks) | `.git`, `.hg`, `.svn` supprimés à l'ingestion, donc aucune commande git sur le contenu envoyé ; l'analyse est statique, rien n'est exécuté | `test_vcs_directories_are_dropped` |
| Lecture de fichiers arbitraires du serveur | chemins locaux : `resolve(strict)` puis `is_relative_to(racine)` (symlinks résolus) ; `/api/fs` ne liste que des noms de dossiers ; rapports servis par identifiant opaque | `test_browse_outside_roots_is_refused`, `test_history_detail_markdown_and_unknown_ids` |
| **DNS rebinding** | `Host` limité à localhost / 127.0.0.1 / ::1 (+ `--allowed-host`) | `test_foreign_host_is_refused` |
| CSRF | jeton en en-tête + refus des `Origin` étrangères | `test_foreign_origin_cannot_change_state` |
| **XSS** via le contenu audité (preuves, titres) | React échappe tout ; aucun `dangerouslySetInnerHTML` ; `AUDIT.md` seulement téléchargé ; CSP `script-src 'self'` sans `unsafe-inline` | `test_security_headers` |
| Fuite de secrets dans l'interface | preuves déjà masquées par `JsonRenderer` ; journal du job filtré par `mask_secrets` ; erreurs sans chemin ni secret | `test_error_messages_do_not_echo_the_path` |
| Clickjacking, sniffing, referrer | `frame-ancestors 'none'`, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy: no-referrer`, `no-store` sur l'API | `test_security_headers` |

## Déploiement Docker

```text
docker compose up -d --build
docker compose logs auditor     # URL avec jeton (si AUDITOR_WEB_TOKEN n'est pas défini)
```

| Choix | Pourquoi |
|---|---|
| Build multi-étapes (node → venv → `python:3.13-slim`) | l'image finale ne contient ni Node, ni compilateur, ni sources du frontend |
| Utilisateur `auditor` (uid 10001), pas de git | moindre privilège ; aucun outil exécutable inutile face à un dépôt hostile |
| `read_only: true`, `tmpfs /tmp`, `cap_drop: ALL`, `no-new-privileges`, limites CPU / mémoire / pids | une faille dans un parseur ne peut ni modifier l'image ni monter en privilèges |
| Port publié sur `127.0.0.1:8765` | rien n'est exposé au réseau par défaut ; sur un serveur : reverse proxy HTTPS + `--allowed-host` |
| Volumes : `./dossier_a_auditer` (lecture seule), `./reports`, `uploads`, `logs` | dépôts locaux jamais modifiables, historique conservé sur l'hôte |
| Secrets via `env_file: .env` | jamais dans l'image (`.env` exclu par `.dockerignore`) ni dans le compose |
| `HEALTHCHECK` sur `/healthz` | supervision sans jeton ni information exposée |

> Ollama sur l'hôte : dans le conteneur, `127.0.0.1` désigne le conteneur ; utiliser `http://host.docker.internal:11434/v1` dans `auditor.toml`.

## Tests

| Fichier | Couvre |
|---|---|
| `tests/test_web_paths.py` | validation des chemins (table de cas hostiles), racines, symlinks, noms de dépôt |
| `tests/test_web_uploads.py` | zip valide, Zip Slip, symlink, bombe, plafonds, doublons, `.git` supprimé, nettoyage sur échec |
| `tests/test_web_api.py` | jeton, Host, Origin, en-têtes, plafond du corps, historique, `/api/fs`, audit complet local et zip, annulation, reverse proxy, `/healthz` |
| `tests/test_pipeline.py` | `on_progress` reçoit des `ProgressSnapshot` cohérents avec la ligne console |

CI : job `frontend` (`npm ci`, `npm audit`, build) et job `docker` (build + test de fumée : healthcheck, 401 sans jeton).

## Critère de fin

```text
pytest                                   # tous les tests, dont tests/test_web_*.py
cd frontend && npm ci && npm run build
python -m auditor serve --open           # historique visible, audit local et envoi zip OK
docker compose up -d --build             # même chose sur http://127.0.0.1:8765
```
