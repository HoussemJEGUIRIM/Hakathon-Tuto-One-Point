# 00 — Vue d'ensemble

## Objectif

`auditor` est un workflow agentique qui audite un dépôt de code sur **trois axes** (accessibilité, sécurité, Green IT) et écrit un rapport dans `reports/`, à commiter dans le dépôt rendu.

Contraintes du hackathon qui guident l'architecture :

| Contrainte | Conséquence sur le design |
|---|---|
| Petit modèle local (`qwen3.5:4b`) qui « se perd dans les longues instructions » | Une tâche LLM = **un axe × un morceau de fichier**, avec une checklist courte et une sortie JSON stricte |
| Le modèle doit être prêt avant le jour J (le Wi-Fi ne supportera pas les téléchargements en masse) et une IA qui ne répond pas n'est pas une excuse acceptée | **Choix de notre part** : trois providers rangés par priorité (Gemini → proxy VPS → Ollama local), avec bascule automatique vers le niveau suivant |
| Rendu = dernier commit avant 17h | **Échéance** configurable, **rapport partiel** écrit régulièrement, **reprise** après crash |
| Les 3 axes sont obligatoires | Analyse statique déterministe sur les 3 axes, même si le LLM est indisponible |
| Les secrets commités font partie de l'audit | Aucun secret dans le dépôt : clés en variables d'environnement, preuves masquées dans le rapport |

## Choix techniques

| Choix | Pourquoi |
|---|---|
| Python 3.11+ | `asyncio.TaskGroup`, `asyncio.timeout_at`, `tomllib` en standard |
| `asyncio` | Les appels LLM sont des attentes réseau longues : des centaines de coroutines coûtent presque rien |
| `httpx.AsyncClient` | Client HTTP async, timeouts fins, `MockTransport` pour les tests sans réseau |
| `pydantic` v2 | Validation des réponses JSON du LLM, objets sérialisables pour les checkpoints |
| `ProcessPoolExecutor` | Vrai parallélisme CPU pour l'analyse statique (le GIL bloque les threads sur du calcul) |
| Pas de framework d'agents (LangChain…) | Moins de dépendances à installer avant le jour J, contrôle total du parallélisme |

> Pourquoi pas OpenCode comme moteur : une session OpenCode est **une** conversation séquentielle. Notre orchestrateur pilote N agents en parallèle sur l'API compatible OpenAI. OpenCode reste utile pour *écrire* le code.

Dépendances d'exécution : `httpx`, `pydantic`. Extras optionnels (`pyproject.toml`) :

- `dev` : `pytest`, `pytest-asyncio`, `ruff`, `pip-audit` ;
- `docs` : `sphinx`, `furo`, `myst-parser`, `sphinxcontrib-mermaid` (documentation en ligne, voir [10](10-documentation-sphinx.md)).

**Créer le venv et installer les dépendances avant le jour J** (`pip install -e ".[dev]"`).

## Modèle de concurrence

| Travail | Nature | Mécanisme | Justification |
|---|---|---|---|
| Appels LLM | I/O réseau, 5 s à plusieurs minutes | Coroutines + `Semaphore` par provider + workers sur une file à priorité ; seuls les providers du meilleur niveau de priorité disponible travaillent | Le GIL n'intervient pas pendant l'attente réseau |
| Parcours et lecture des fichiers | I/O disque | `asyncio.to_thread` + `Semaphore` (threads) | `open/read` libèrent le GIL |
| Détecteurs statiques (regex, parsing HTML, entropie) | CPU | `ProcessPoolExecutor` (multiprocess) | Seul moyen de paralléliser du CPU en Python |
| Outils externes optionnels (gitleaks) | Sous-processus | `asyncio.create_subprocess_exec` | Non bloquant, tourne en même temps que le reste |
| Agrégation | CPU léger | Une seule coroutine consommatrice | Un seul écrivain, donc **pas de verrou** |
| Checkpoints et rapport | I/O court | `asyncio.to_thread` | Ne bloque pas la boucle d'événements |

### Ce que le parallélisme apporte vraiment

- **Ollama local sur un laptop** : le goulot est l'inférence. Lancer 8 requêtes ne va pas 8× plus vite : Ollama les sert selon `OLLAMA_NUM_PARALLEL`, et chaque slot parallèle réserve son propre contexte (65k tokens × N) en mémoire. **Concurrence recommandée en local : 1, au plus 2.**
- **Proxy distant** : le gain dépend du serveur derrière. Mesuré avec `auditor bench` (étape 04) : le VPS traite une requête à la fois, d'où `max_concurrency = 1` dans `auditor.toml`.
- **Gemini** : limité par le quota par minute de l'offre gratuite (`max_concurrency = 2`).
- **Les vrais gains** :
  1. analyse statique et lecture disque **pendant** que le LLM travaille ;
  2. une **bascule sans temps mort** : chaque provider a ses workers sur la même file, ceux des niveaux de secours dorment tant que le niveau préféré répond et prennent le relais dès que son circuit s'ouvre ;
  3. **moins d'appels LLM** : seuls les fichiers pertinents par axe, les plus prioritaires d'abord.

## Pipeline

```mermaid
flowchart LR
    R[(Dépôt cible)] --> E[Exploration<br/>threads I/O]
    E -->|SourceFile| S[Analyse statique<br/>ProcessPool]
    E -->|inventaire| RD[Détecteurs niveau dépôt]
    R --> X[Outils externes<br/>sous-processus]
    S -->|fichier + indices| SCH[Planificateur<br/>file à priorité]
    SCH -->|WorkItem| W0[Workers Gemini<br/>priorité 0]
    SCH -.->|si Gemini KO| W1[Workers proxy<br/>priorité 5]
    SCH -.->|si proxy KO| W2[Workers Ollama<br/>priorité 10]
    S -->|findings| AGG[Agrégateur]
    RD -->|findings| AGG
    X -->|findings| AGG
    W0 -->|findings| AGG
    W1 -->|findings| AGG
    W2 -->|findings| AGG
    AGG --> CK[(Checkpoint<br/>findings.jsonl)]
    AGG --> REP[Rapport<br/>AUDIT.md + findings.json]
```

## Arborescence

```text
auditor/
  __main__.py            # point d'entrée, garde if __name__ == "__main__" (Windows spawn)
  cli.py                 # parseur argparse, sous-commandes ping / explore / scan
  commands.py            # sous-commandes qui utilisent le LLM : agent / bench / audit
  config.py              # Settings, ProviderConfig, HealthMode, lecture de .env (étape 01)
  models.py              # Axis, Severity, Source, Location, Finding (étape 01)
  logs.py                # journalisation console + fichier, secrets masqués (étape 09)
  data/                  # tables embarquées : vulnerable_versions.json, heavy_packages.json
  llm/                   # client, circuit breaker, pool de providers (étape 01)
  explore/               # explorer, classifier, chunker, manifests (étape 02)
  detectors/             # détecteurs statiques + runner multiprocess (étape 03)
  agents/                # agents LLM par axe, parser, scheduler, workers (étape 04)
  aggregate/             # déduplication, fusion, politique de gravité (étape 05)
  report/                # modèles, rendu Markdown / JSON, écriture atomique (étape 06)
  pipeline/              # orchestrateur, échéance, checkpoint, progression (étape 07)
  web/                   # API FastAPI de l'interface : historique, dossiers, envois, jobs (étape 08)
frontend/                # interface React + Vite + TypeScript (étape 08)
Dockerfile               # image de déploiement (étape 08)
docker-compose.yml
tests/
  fixtures/mini_repo/    # petit dépôt piégé volontairement sur les 3 axes
docs/                    # documentation Sphinx en ligne (étape 10)
reports/                 # sorties d'audit commitées (livrable)
architecture/            # ces documents (aussi inclus dans la doc Sphinx)
.github/workflows/       # CI (ruff, pip-audit, pytest) et publication de la doc
auditor.toml             # configuration sans secrets
.env.example             # variables attendues (copier en .env)
.env                     # secrets locaux — dans .gitignore
```

## Dépendances entre modules

```mermaid
flowchart TD
    cli --> commands
    cli --> logs
    commands --> pipeline
    pipeline --> explore
    pipeline --> detectors
    pipeline --> agents
    pipeline --> aggregate
    pipeline --> report
    agents --> llm
    agents --> explore
    agents -->|masquage des secrets| detectors
    report -->|masquage des secrets| detectors
    logs -->|masquage des secrets| detectors
    detectors --> explore
    detectors --> models
    explore --> models
    aggregate --> models
    report --> aggregate
    llm --> config
    pipeline --> config
    web --> pipeline
    web --> report
    cli --> web
    config --> models
    pipeline --> llm
```

Règles :

- `models` ne dépend de rien ; `config` ne dépend que de `models`.
- Les détecteurs ne dépendent pas de `llm`, ce qui permet de les exécuter dans des processus séparés.
- Le masquage des secrets (`detectors.security.mask_secrets`, `find_secret_values`, `mask_values`) est **la seule** implémentation : agents, rapport et journaux l'appellent, pour qu'un motif ajouté protège partout.

## Séquence globale simplifiée

```mermaid
sequenceDiagram
    actor U as Utilisateur
    participant CLI
    participant P as AuditPipeline
    participant E as RepoExplorer
    participant S as StaticAnalysisRunner
    participant W as LLM workers
    participant A as FindingAggregator
    participant RW as ReportWriter

    U->>CLI: python -m auditor audit repo --deadline 16:30
    CLI->>P: run(repo)
    P->>P: vérifie les providers (startup_check)
    par flux de fichiers
        P->>E: iter_files()
        E-->>S: SourceFile au fil de l'eau
        S-->>A: findings statiques
        S-->>W: WorkItems priorisés
        W-->>A: findings LLM
    and rapport partiel périodique
        P->>RW: write(snapshot, partial=True)
    end
    P->>A: snapshot final
    P->>RW: write(snapshot, partial=False)
    RW-->>U: reports/repo/AUDIT.md
```

## Plan d'implémentation

Chaque étape produit une commande qu'on peut tester seule.

| Étape | Document | Livre | Test de fin d'étape |
|---|---|---|---|
| 01 | [Fondations](01-fondations-config-client-llm.md) | Modèles, config, client LLM, bascule de provider | `python -m auditor ping` |
| 02 | [Exploration](02-exploration-depot.md) | Inventaire du dépôt, découpage en chunks, manifestes | `python -m auditor explore <repo>` |
| 03 | [Analyse statique](03-analyse-statique.md) | Détecteurs des 3 axes, exécution multiprocess | `python -m auditor scan <repo>` |
| 04 | [Agents LLM](04-agents-llm.md) | Agents par axe, prompts, parsing JSON, workers | `python -m auditor agent security <fichier>` et `bench` |
| 05 | [Agrégation](05-agregation-findings.md) | Déduplication, fusion statique + LLM, gravités | tests unitaires |
| 06 | [Rapport](06-rapport.md) | `AUDIT.md` + `findings.json`, masquage des secrets | `python -m auditor audit <repo> --no-llm` |
| 07 | [Orchestration](07-orchestration-pipeline.md) | Pipeline async complet, échéance, reprise, CLI | `python -m auditor audit <repo> --deadline 16:30` |
| 08 | [Interface web](08-interface-web.md) | Historique, audit d'un dossier local ou envoyé (zip, dossier) en sécurité, suivi en direct, Docker | `python -m auditor serve` / `docker compose up` |
| 09 | [Journalisation et qualité](09-journalisation-qualite.md) | Logs console + fichier masqués, CI (ruff, pip-audit, pytest) | `python -m auditor -vv scan <repo>` puis `logs/auditor.log` |
| 10 | [Documentation Sphinx](10-documentation-sphinx.md) | Référence d'API générée depuis les docstrings, pages d'architecture, publication GitHub Pages | `sphinx-build -W -b html docs docs/_build/html` |

## Conventions transverses

- **Secrets** : uniquement dans les variables d'environnement (`GEMINI_API_KEY`, `AUDITOR_PROXY_URL`, `AUDITOR_PROXY_API_KEY`), lues depuis l'environnement ou `.env`. `.env` est dans `.gitignore`. Lancer gitleaks sur notre propre dépôt avant chaque push.
- **Docstrings** : style Google, obligatoires sur tout module, classe et fonction publique (règles `D` de ruff, `convention = "google"`). Elles sont la source de la référence d'API Sphinx : les tenir à jour en même temps que le code.
- **Fonctions** : toute fonction qui fait de l'I/O est `async`. Toute fonction CPU des détecteurs est synchrone, pure et picklable (définie au niveau du module).
- **Erreurs** : un fichier, un détecteur ou un appel LLM qui échoue est **journalisé et compté**, jamais fatal. L'audit continue.
- **Lignes** : numérotées à partir de 1, chemins relatifs au dépôt cible au format POSIX (`src/app.js`).
- **Tests** : `tests/fixtures/mini_repo` contient des défauts connus sur les 3 axes. Chaque étape ajoute ses assertions dessus.
