# 00 — Vue d'ensemble

## Objectif

`auditor` est un workflow agentique qui audite un dépôt de code sur **trois axes** (accessibilité, sécurité, Green IT) et écrit un rapport dans `reports/`, à commiter dans le dépôt rendu.

Contraintes du hackathon qui guident l'architecture :

| Contrainte | Conséquence sur le design |
|---|---|
| Petit modèle local (`qwen3.5:4b`) qui « se perd dans les longues instructions » | Une tâche LLM = **un axe × un morceau de fichier**, avec une checklist courte et une sortie JSON stricte |
| Le modèle doit être prêt avant le jour J (le Wi-Fi ne supportera pas les téléchargements en masse) et une IA qui ne répond pas n'est pas une excuse acceptée | **Choix de notre part** : proxy distant en principal, Ollama local en secours, avec bascule automatique |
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

Dépendances : `httpx`, `pydantic`, et en option `pytest` et `pytest-asyncio`. **Créer le venv et installer les dépendances avant le jour J.**

## Modèle de concurrence

| Travail | Nature | Mécanisme | Justification |
|---|---|---|---|
| Appels LLM | I/O réseau, 5 s à plusieurs minutes | Coroutines + `Semaphore` par provider + workers sur une file à priorité | Le GIL n'intervient pas pendant l'attente réseau |
| Parcours et lecture des fichiers | I/O disque | `asyncio.to_thread` + `Semaphore` (threads) | `open/read` libèrent le GIL |
| Détecteurs statiques (regex, parsing HTML, entropie) | CPU | `ProcessPoolExecutor` (multiprocess) | Seul moyen de paralléliser du CPU en Python |
| Outils externes optionnels (gitleaks) | Sous-processus | `asyncio.create_subprocess_exec` | Non bloquant, tourne en même temps que le reste |
| Agrégation | CPU léger | Une seule coroutine consommatrice | Un seul écrivain, donc **pas de verrou** |
| Checkpoints et rapport | I/O court | `asyncio.to_thread` | Ne bloque pas la boucle d'événements |

### Ce que le parallélisme apporte vraiment

- **Ollama local sur un laptop** : le goulot est l'inférence. Lancer 8 requêtes ne va pas 8× plus vite : Ollama les sert selon `OLLAMA_NUM_PARALLEL`, et chaque slot parallèle réserve son propre contexte (65k tokens × N) en mémoire. **Concurrence recommandée en local : 1, au plus 2.**
- **Proxy distant** : le gain dépend du serveur derrière. Mesurer avec `auditor bench` (étape 04) avant de fixer `max_concurrency`.
- **Les vrais gains** :
  1. analyse statique et lecture disque **pendant** que le LLM travaille ;
  2. les **deux providers en même temps** (chacun avec ses workers sur la même file) ;
  3. **moins d'appels LLM** : seuls les fichiers pertinents par axe, les plus prioritaires d'abord.

## Pipeline

```mermaid
flowchart LR
    R[(Dépôt cible)] --> E[Exploration<br/>threads I/O]
    E -->|SourceFile| S[Analyse statique<br/>ProcessPool]
    E -->|inventaire| RD[Détecteurs niveau dépôt]
    R --> X[Outils externes<br/>sous-processus]
    S -->|fichier + indices| SCH[Planificateur<br/>file à priorité]
    SCH -->|WorkItem| W1[Workers proxy]
    SCH -->|WorkItem| W2[Workers Ollama]
    S -->|findings| AGG[Agrégateur]
    RD -->|findings| AGG
    X -->|findings| AGG
    W1 -->|findings| AGG
    W2 -->|findings| AGG
    AGG --> CK[(Checkpoint<br/>findings.jsonl)]
    AGG --> REP[Rapport<br/>AUDIT.md + findings.json]
```

## Arborescence cible

```text
auditor/
  __main__.py            # point d'entrée, garde if __name__ == "__main__" (Windows spawn)
  cli.py                 # sous-commandes ping / explore / scan / agent / bench / audit
  config.py              # Settings, ProviderConfig (étape 01)
  models.py              # Axis, Severity, Finding, Location (étape 01)
  llm/                   # client, circuit breaker, pool de providers (étape 01)
  explore/               # explorer, classifier, chunker, manifests (étape 02)
  detectors/             # détecteurs statiques + runner multiprocess (étape 03)
  agents/                # agents LLM par axe, prompts, parser, workers (étape 04)
  aggregate/             # déduplication, fusion, politique de gravité (étape 05)
  report/                # rendu Markdown / JSON (étape 06)
  pipeline/              # orchestrateur, échéance, checkpoint, progression (étape 07)
  web/                   # API FastAPI de l'interface : historique, dossiers, envois, jobs (étape 08)
frontend/                # interface React + Vite + TypeScript (étape 08)
Dockerfile               # image de déploiement (étape 08)
docker-compose.yml
tests/
  fixtures/mini_repo/    # petit dépôt piégé volontairement sur les 3 axes
reports/                 # sorties d'audit commitées (livrable)
architecture/            # ces documents
auditor.toml             # configuration sans secrets
.env                     # secrets locaux — dans .gitignore
```

## Dépendances entre modules

```mermaid
flowchart TD
    cli --> pipeline
    pipeline --> explore
    pipeline --> detectors
    pipeline --> agents
    pipeline --> aggregate
    pipeline --> report
    agents --> llm
    agents --> models
    detectors --> models
    explore --> models
    aggregate --> models
    report --> models
    llm --> config
    pipeline --> config
    web --> pipeline
    web --> report
    cli --> web
```

Règle : `models` et `config` ne dépendent de rien. Les détecteurs ne dépendent pas de `llm`, ce qui permet de les exécuter dans des processus séparés.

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
    CLI->>P: run()
    P->>P: vérifie les providers (ping)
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

## Conventions transverses

- **Secrets** : uniquement dans les variables d'environnement (`AUDITOR_PROXY_URL`, `AUDITOR_PROXY_API_KEY`). `.env` est dans `.gitignore`. Lancer gitleaks sur notre propre dépôt avant chaque push.
- **Fonctions** : toute fonction qui fait de l'I/O est `async`. Toute fonction CPU des détecteurs est synchrone, pure et picklable (définie au niveau du module).
- **Erreurs** : un fichier, un détecteur ou un appel LLM qui échoue est **journalisé et compté**, jamais fatal. L'audit continue.
- **Lignes** : numérotées à partir de 1, chemins relatifs au dépôt cible au format POSIX (`src/app.js`).
- **Tests** : `tests/fixtures/mini_repo` contient des défauts connus sur les 3 axes. Chaque étape ajoute ses assertions dessus.
