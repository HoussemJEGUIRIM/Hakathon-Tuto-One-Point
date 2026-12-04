# auditor — audit de dépôt : accessibilité, sécurité, Green IT

`auditor` audite un dépôt de code sur trois axes et produit un rapport lisible (`AUDIT.md`) et un export machine (`findings.json`).

- **Analyse statique** : des règles déterministes, exécutées en parallèle sur plusieurs processus.
- **Agents LLM** : un agent par axe. Ils analysent le code morceau par morceau via une API compatible OpenAI. Chaque constat est vérifié : la preuve citée doit exister dans le code.
- **Agrégation** : les deux sources sont fusionnées, les doublons dédupliqués et les gravités harmonisées.
- **Robustesse** : on peut fixer une échéance. Un rapport partiel est écrit régulièrement, l'analyse reprend après un crash (`--resume`), et un rapport est écrit même sur Ctrl+C.

L'architecture détaillée, avec les diagrammes de classes et de séquences, est dans [architecture/](architecture/).
La documentation en ligne (Sphinx : notes d'architecture + référence d'API générée depuis les docstrings) est publiée sur GitHub Pages par [.github/workflows/docs.yaml](.github/workflows/docs.yaml). Pour la construire en local :

```console
python -m pip install -e ".[docs,web]"
sphinx-build -W --keep-going -b html docs docs/_build/html   # puis ouvrir docs/_build/html/index.html
```

Ou en conteneur (construction Sphinx puis Nginx, voir [docs/Dockerfile](docs/Dockerfile)) :

```console
docker compose -f docker-compose.docs.yml up -d --build      # http://127.0.0.1:8766/
sudo ./deploy/publish-docs.sh                                # sur le VPS : conteneur + Nginx (/hakathon_one_point_docs/)
```

---

## 1. Déploiement

### Prérequis

- Python **3.11+**
- git (pour cloner les dépôts à auditer et pour `--git-commit`)
- Au moins un accès LLM, utilisés en parallèle : **Mammouth AI** (une clé API) et/ou **le proxy VPS** (son URL et sa clé API).
- Optionnel : [gitleaks](https://github.com/gitleaks/gitleaks), utilisé automatiquement s'il est dans le `PATH`.

### Installation

```powershell
git clone <url-de-ce-depot>
cd Hakathon-Tuto-One-Point
python -m venv .venv
.venv\Scripts\Activate.ps1        # Linux/macOS : source .venv/bin/activate
pip install -e ".[dev,web]"      # web : interface locale (FastAPI), facultative
```

### Configuration

1. **Secrets** : copier `.env.example` vers `.env`, puis renseigner :

   ```dotenv
   MAMMOUTH_API_KEY=<clé API Mammouth, sk-…>    # API Mammouth AI
   AUDITOR_PROXY_URL=https://<domaine>/llm/v1   # URL de base jusqu'à /v1 inclus
   AUDITOR_PROXY_API_KEY=<clé>                  # envoyée en "Authorization: Bearer"
   ```

   Un provider dont la variable manque est ignoré, et les autres continuent sans lui. `.env` est ignoré par git. Les variables d'environnement du système sont prioritaires sur `.env`.
   **Ne jamais** mettre l'URL ni la clé dans `auditor.toml` : la configuration refuse une `api_key` écrite en clair.

2. **Réglages** : modifier `auditor.toml`.

   | Clé | Rôle |
   |---|---|
   | `[run] axes` | Axes audités par défaut |
   | `[run] max_llm_calls` | Budget d'appels LLM (voir le calibrage ci-dessous) |
   | `[run] deadline` | Heure de fin de l'analyse LLM, ex. `"16:15"` |
   | `[run] report_every_s` | Intervalle entre deux rapports partiels |
   | `[[providers]] priority` | Le plus petit est préféré. Seul le meilleur niveau disponible travaille, et tous les providers de ce niveau travaillent en parallèle : mammouth et proxy (0) ensemble. Un provider de priorité plus élevée (ex. 10) ne sert qu'en secours. |
   | `[[providers]] model` | Modèle demandé, par exemple `mistral-small` |
   | `[[providers]] extra_body` | Champs ajoutés à chaque requête, par exemple `reasoning_effort` |
   | `[[providers]] max_concurrency` | Nombre d'appels simultanés vers ce provider |
   | `[[providers]] health_mode` | `models` (GET `/models` puis mini complétion) ou `chat` (POST seulement) |

### Deux providers en parallèle

`mammouth` et `proxy` ont la même priorité et `max_concurrency = 1` : deux appels LLM tournent en même temps, un par API, et se partagent la même file de morceaux. Le provider le plus rapide en traite le plus. Si l'un tombe (quota, panne, clé refusée), son circuit s'ouvre et l'autre continue.

- **mammouth** : voir ci-dessous. Limite de 50 requêtes par minute et par clé.
- **proxy** : modèle local du VPS, plus lent (10 à 25 s par morceau) et moins précis.

### Mammouth : crédits et confidentialité

- **Endpoint** : Mammouth AI est appelé via son endpoint compatible OpenAI (`https://api.mammouth.ai/v1`), avec le même client que les autres providers. La clé se crée dans les paramètres API du compte Mammouth.
- **Modèle** : `mistral-small`. `GET /v1/models` donne la liste complète ; `gpt-6-luna` et `glm-5.3-flash` sont d'autres options bon marché.
- **Réflexion du modèle** : `reasoning_effort = "minimal"` la réduit au minimum, pour qu'elle ne consomme pas les tokens de la réponse. Si un modèle refuse cette valeur (HTTP 400), essayer `"low"`. Pour qwen sur le proxy, c'est `"none"` qui la coupe.
- **Crédits** : les appels sont payés sur les crédits API de l'abonnement, avec une limite de dépense sur 3 heures. Quand elle est atteinte, les erreurs 429 sont réessayées, puis mammouth est mis de côté et les autres providers continuent. Le crédit restant se consulte avec `GET https://api.mammouth.ai/key/info`.
- **Confidentialité** : les morceaux de code sont envoyés à Mammouth, qui les transmet au fournisseur du modèle (Mistral pour `mistral-small`). **Les secrets sont masqués avant tout envoi au LLM**, quel que soit le provider. L'analyse statique les détecte et les signale de son côté.

### Vérification

```powershell
python -m auditor ping                     # chaque provider répond-il ?
python -m auditor agent security tests/fixtures/mini_repo/server.js --provider mammouth --max-chunks 1
python -m auditor bench --provider mammouth --concurrency 1,2 --chunks 6
```

`bench` mesure le débit du modèle (morceaux/min, latences, taux de JSON valide) et conseille une valeur de `max_concurrency`.
**Calibrer le budget** : `max_llm_calls` ≈ débit (morceaux/min) × minutes disponibles × 0,8.

### Tests et qualité

```powershell
pytest                 # tests unitaires et d'intégration (LLM simulé, aucun appel réseau)
ruff check .           # lint et docstrings
pip-audit --skip-editable
```

La CI GitHub Actions ([.github/workflows/ci.yaml](.github/workflows/ci.yaml)) lance ces trois contrôles à chaque push, sous Ubuntu et Windows.

---

## 2. Auditer un dépôt

`audit` prend un **dossier local**. Pour un dépôt distant, il faut d'abord le cloner :

```powershell
git clone https://github.com/<orga>/<repo>.git C:\audits\<repo>
python -m auditor audit C:\audits\<repo>
```

> Auditer un **clone propre**, sans `npm install` ni venv à l'intérieur. L'outil ne lit pas le `.gitignore` : un `node_modules/` présent sur le disque serait signalé comme dossier commité.

### Options de `audit`

| Option | Effet |
|---|---|
| `--no-llm` | Analyse statique seule. Le rapport sort en quelques secondes. |
| `--axes security,accessibility` | Limite l'audit à certains axes (`accessibility`, `security`, `green_it`). |
| `--deadline 16:15` | Arrête le LLM à cette heure. Le rapport est alors marqué partiel. |
| `--max-llm-calls N` | Budget d'appels LLM (défaut : `auditor.toml`). |
| `--report-every S` | Réécrit le rapport toutes les S secondes pendant l'analyse. |
| `--resume` | Reprend après un crash ou un Ctrl+C sans refaire ce qui est fait. |
| `--out DIR` | Dossier du rapport (défaut : `reports/<nom du dépôt>`). |
| `--git-commit` | Commite le dossier du rapport dans le dépôt courant, sans jamais pousser. |
| `--no-processes` | Utilise des threads au lieu de processus (débogage). |

Options globales, à placer avant la sous-commande : `--config auditor.toml` et `--env-file .env`.

### Déroulé conseillé

```powershell
python -m auditor ping
python -m auditor audit C:\audits\<repo> --no-llm           # 1. un rapport statique tout de suite
git add reports; git commit -m "audit statique"; git push   #    un premier rendu est assuré
python -m auditor audit C:\audits\<repo> --deadline 16:15   # 2. analyse complète avec le LLM
python -m auditor audit C:\audits\<repo> --deadline 16:15 --resume   # après un crash
```

Pendant l'analyse, la progression s'affiche dans le terminal et dans `reports/<repo>/run.log`.
Si un provider ne répond plus (panne, quota épuisé, clé refusée), l'autre provider du même niveau continue seul (mammouth ou proxy). Si aucun provider ne répond, l'audit continue en analyse statique seule.

### Logs

Toutes les commandes écrivent des logs à quatre niveaux : `debug`, `info`, `warning` et `error`.

| Option (avant la sous-commande) | Effet |
|---|---|
| *(aucune)* | Console : `warning` et au-delà (réessais, provider écarté, erreurs) |
| `-v` | Console : `info`, soit les étapes du pipeline et un résumé par morceau analysé par le LLM |
| `-vv` ou `--log-level debug` | Console : tout le détail, y compris chaque requête HTTP et la réponse brute du modèle |
| `--log-file chemin` | Journal sur disque, **toujours au niveau debug** (défaut : `logs/auditor.log`, rotation 3 × 5 Mo) |
| `--no-log-file` | Pas de journal sur disque |

```powershell
python -m auditor -v audit C:\audits\<repo>          # suivre les étapes en direct
python -m auditor -vv agent security server.js       # tout voir sur un seul fichier
Get-Content logs\auditor.log -Wait -Tail 50          # suivre le journal détaillé depuis un autre terminal
```

Chaque ligne du journal indique la tâche qui l'a produite, par exemple `[llm-mammouth-0]` pour le premier worker Mammouth.
**Les secrets sont masqués dans tous les logs**, traces d'erreur comprises. La clé API n'est jamais journalisée, et `logs/` est ignoré par git.

### Autres commandes

| Commande | Usage |
|---|---|
| `explore <repo>` | Inventaire du dépôt : langages, tailles, manifestes, dossiers ignorés |
| `scan <repo> [--show-hints]` | Analyse statique seule, affichée dans le terminal |
| `agent <axe> <fichier> [--max-chunks N]` | Un agent LLM sur un fichier, avec sa réponse brute (secrets masqués) et ses constats |
| `bench --provider P` | Mesure du débit d'un provider |
| `serve` | Interface web locale (voir ci-dessous) |

### Interface web

Elle affiche l'historique des analyses, lance un audit sur un dossier local ou sur un dossier ou `.zip` envoyé depuis le navigateur, et suit l'audit en direct. L'architecture et le modèle de sécurité sont décrits dans [architecture/08-interface-web.md](architecture/08-interface-web.md).

```powershell
pip install -e ".[web]"
cd frontend; npm ci; npm run build; cd ..       # une fois, puis après chaque modification du front
python -m auditor serve --open --allow-root C:\chemin\vers\mes\depots
```

- La commande affiche l'URL avec un **jeton de session** (`http://127.0.0.1:8765/#token=…`), qui change à chaque démarrage. Pour un jeton fixe, définir `AUDITOR_WEB_TOKEN` (32 caractères minimum) dans `.env`.
- **Dossier local** : seuls les dossiers sous `--allow-root` (répétable, défaut `dossier_a_auditer/`) peuvent être parcourus et audités.
- **Import** : 200 Mo maximum (`--max-upload-mb`), 20 000 fichiers.
  - Le zip ou le dossier est contrôlé avant d'être écrit : traversée de chemin, liens symboliques, bombe zip et noms Windows réservés sont refusés.
  - `.git` est retiré et rien n'est jamais exécuté.
  - Les fichiers sont supprimés après l'audit.
- Les audits lancés depuis l'interface écrivent dans `reports/<dépôt>/<AAAAMMJJ-HHMMSS>/`, ce qui garde l'historique. Un seul audit tourne à la fois, les autres attendent en file.
- Le serveur n'écoute que sur `127.0.0.1`. Pour le développement du front : `python -m auditor serve` dans un terminal, `cd frontend; npm run dev` dans un autre, puis ouvrir `http://127.0.0.1:5173/#token=…`.

### Docker

```powershell
docker compose up -d --build
docker compose logs auditor        # URL avec le jeton (sauf si AUDITOR_WEB_TOKEN est défini dans .env)
```

- **Image** : construite en plusieurs étapes (frontend, puis Python). Elle tourne avec un utilisateur non-root.
- **Conteneur** : système de fichiers en lecture seule, aucune capacité Linux, limites CPU, mémoire et nombre de processus.
- **Port** : publié sur `127.0.0.1:8765` uniquement.
- **Volumes** :
  - `./dossier_a_auditer` monté en **lecture seule** comme racine « Dossier local » ;
  - `./reports` pour l'historique ;
  - `./auditor.toml` pour la configuration.
- **Secrets** : les clés LLM sont lues dans `.env`, qui n'est jamais copié dans l'image.
- **Sur un serveur** : garder le port sur `127.0.0.1`, publier via un reverse proxy HTTPS (Caddy, Nginx…), et décommenter `--allowed-host=…` dans `docker-compose.yml`.

---

## 3. Format du rapport

Chaque audit écrit dans `reports/<repo>/` :

| Fichier | Contenu | Versionné |
|---|---|---|
| `AUDIT.md` | Rapport lisible (en français) | oui |
| `findings.json` | Même contenu, structuré | oui |
| `run.log` | Journal de progression | non (gitignoré) |
| `.checkpoint/` | État de reprise (`--resume`) | non (gitignoré) |

Les fichiers sont écrits de manière **atomique** (fichier temporaire, puis renommage) : un crash ne laisse jamais un rapport tronqué.
**Tous les secrets sont masqués** dans les deux fichiers, sous la forme `AKIA****`.

### `AUDIT.md`

1. **En-tête** : dépôt, commit audité, date, durée, modèle et nombre d'appels LLM. Un bandeau ⚠ apparaît si le rapport est partiel (échéance atteinte, interruption…).
2. **Synthèse** : un tableau axe × gravité (Critique / Majeure / Mineure / Total).
3. **Corrections prioritaires** : les 10 constats les plus graves.
4. **Une section par axe** (Accessibilité, Sécurité, Green IT). Chaque constat donne :

   ```markdown
   ### [CRITIQUE] SEC-SQL-INJECTION — Requête SQL construite par concaténation
   - **Emplacement** : `server.js:11`
   - **Preuve** : (extrait de code)
   - **Correction** : utiliser des requêtes paramétrées
   - **Source** : statique + LLM · confiance 0.98 · `SEC-3f2a91c0`
   ```

   Au-delà de 3 occurrences d'une même règle dans un fichier, elles sont regroupées (`index.html` lignes 3, 9, 15…).
5. **Couverture et méthodologie** : fichiers analysés, morceaux traités ou non par le LLM sur chaque axe, dossiers ignorés, outils externes.
6. **Limites** : ce que l'outil ne garantit pas, et les erreurs rencontrées.
7. **Annexe « À vérifier »** : les constats de confiance < 0,5, non retenus dans le corps du rapport.

### `findings.json`

```jsonc
{
  "meta": {
    "repo_name": "shop", "repo_path": "...", "repo_commit": "a1b2c3d...",
    "started_at": "2026-12-04T10:30:00", "finished_at": "2026-12-04T16:15:00",
    "providers_used": ["proxy"], "model": "qwen3.5:4b",
    "llm_calls": 112, "llm_failures": 3,
    "partial": true, "partial_reason": "échéance atteinte"
  },
  "coverage": {
    "files_total": 48, "files_static_scanned": 41,
    "chunks_analyzed_by_axis": {"security": 40, "accessibility": 35, "green_it": 34},
    "chunks_skipped_by_axis": {"security": 2},
    "skipped_items": ["server.js:1-120 (security) : échéance atteinte"],
    "skipped_dirs": ["node_modules"], "external_tools": ["gitleaks"],
    "errors": [], "llm_enabled": true
  },
  "findings": {
    "reported": [
      {
        "id": "SEC-3f2a91c0",
        "axis": "security",                     // accessibility | security | green_it
        "rule_id": "SEC-SQL-INJECTION",
        "title": "Requête SQL construite par concaténation",
        "severity": "critical",                 // critical | major | minor
        "location": {"file": "server.js", "line": 11, "end_line": null},
        "occurrences": [],                      // autres emplacements regroupés
        "evidence": "db.query(\"SELECT * FROM users WHERE id = \" + id)",
        "recommendation": "Utiliser des requêtes paramétrées.",
        "sources": ["static", "llm"],           // static | llm | external
        "confidence": 0.98
      }
    ],
    "low_confidence": [ /* même format, confiance < 0.5 */ ]
  }
}
```

L'`id` est stable : c'est un hash de l'axe, de la règle, du fichier et de la ligne. Il reste identique d'une exécution à l'autre, ce qui permet de comparer deux rapports.

### Gravité et confiance

- **Gravité** : proposée par la règle ou par le LLM, puis bornée par une politique fixe :
  - un secret ou une injection est toujours au moins *majeure* ;
  - l'ordre des titres et le format d'image sont au plus *mineurs* ;
  - la gravité est abaissée dans les fichiers de test, sauf pour les secrets.
- **Confiance** :

  | Confiance | Origine du constat |
  |---|---|
  | 0,9 | Règle statique sûre |
  | 0,6 | Constat LLM dont la preuve a été retrouvée dans le code |
  | 0,85 | Constat LLM confirmé par un indice statique |
  | 0,35 | Constat LLM sans preuve vérifiable |

  Quand deux sources différentes signalent le même problème, la confiance augmente de 0,15, sans dépasser 0,98.

### Règles

| Axe | Règles |
|---|---|
| Accessibilité | `A11Y-IMG-ALT`, `A11Y-FORM-LABEL`, `A11Y-HEADINGS`, `A11Y-LANG`, `A11Y-KEYBOARD`, `A11Y-CONTRAST`, `A11Y-FOCUS`, `A11Y-LINK-TEXT` |
| Sécurité | `SEC-SECRET`, `SEC-ENV-COMMITTED`, `SEC-SQL-INJECTION`, `SEC-CMD-INJECTION`, `SEC-XSS`, `SEC-PERMISSIVE-CONFIG`, `SEC-INSECURE-HTTP`, `SEC-VULN-DEP`, `SEC-UNPINNED-DEP`, `SEC-INPUT-VALIDATION`, `SEC-AUTH` |
| Green IT | `GREEN-IMG-LAZY`, `GREEN-IMG-FORMAT`, `GREEN-HEAVY-ASSET`, `GREEN-THIRD-PARTY`, `GREEN-REQUEST-IN-LOOP`, `GREEN-COSTLY-LOOP`, `GREEN-DOM-IN-LOOP`, `GREEN-NO-CACHE`, `GREEN-HEAVY-DEP`, `GREEN-VENDORED` |

Une règle `*-OTHER` désigne un problème signalé par le LLM hors de sa liste de règles. Sa confiance est plafonnée à 0,5, il apparaît donc en annexe.
