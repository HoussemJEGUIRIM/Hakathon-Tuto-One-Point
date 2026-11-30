# Étape 07 — Orchestration : pipeline async complet

## But

Relier les étapes 01 à 06 en un **pipeline en flux** où tout tourne en même temps :

- exploration, analyse statique, appels LLM et agrégation s'exécutent **simultanément** et communiquent par des files ;
- une **échéance** (ex. 16:30) arrête proprement l'analyse et écrit un rapport partiel ;
- un **rapport partiel** est réécrit toutes les 5 minutes ;
- les **checkpoints** permettent de reprendre après un crash (`--resume`) sans refaire les appels LLM déjà faits ;
- la **progression** s'affiche en continu.

Fin d'étape : `python -m auditor audit <repo> --deadline 16:30` fonctionne de bout en bout, même avec un Ctrl+C ou une coupure du Wi-Fi.

## Fichiers

```text
auditor/pipeline/orchestrator.py   # AuditPipeline
auditor/pipeline/checkpoint.py     # CheckpointStore
auditor/pipeline/progress.py       # ProgressTracker
auditor/pipeline/deadline.py       # parse "16:30" en instant absolu
auditor/cli.py                     # sous-commande audit
```

## Diagramme de classes

```mermaid
classDiagram
    class AuditPipeline {
        -Settings settings
        -ProviderPool providers
        -RepoExplorer explorer
        -StaticAnalysisRunner static_runner
        -ExternalToolRunner external
        -WorkScheduler scheduler
        -LLMWorkerPool workers
        -FindingAggregator aggregator
        -ReportWriter writer
        -CheckpointStore checkpoint
        -ProgressTracker progress
        +run(repo, options) AuditOutcome
        -analysis_phase(tg)
        -static_stage(tg)
        -report_ticker()
        -finalize(partial, reason)
    }
    class RunOptions {
        +list~Axis~ axes
        +bool use_llm
        +datetime deadline
        +int max_llm_calls
        +bool resume
        +bool use_processes
        +bool git_commit
    }
    class CheckpointStore {
        +Path dir
        +append_findings(findings)
        +mark_done(item_id)
        +load() CheckpointState
    }
    class CheckpointState {
        +list~Finding~ findings
        +set~str~ done_items
    }
    class ProgressTracker {
        +dict counters
        +incr(name, n)
        +render_line() str
        +run_printer(interval_s)
    }
    class AuditOutcome {
        +list~Path~ report_paths
        +bool partial
        +str reason
        +dict stats
    }
    AuditPipeline --> RunOptions
    AuditPipeline --> CheckpointStore
    AuditPipeline --> ProgressTracker
    AuditPipeline ..> AuditOutcome
    CheckpointStore ..> CheckpointState
```

## Topologie des tâches

```mermaid
flowchart LR
    subgraph TG[asyncio.TaskGroup — phase d'analyse, sous asyncio.timeout_at]
        EX[explore<br/>iter_files] -->|files_q, max 256| ST[static_stage<br/>ProcessPool]
        ST -->|fichier + indices| SC[scheduler.submit]
        SC --> PQ[(work PriorityQueue)]
        PQ --> W1[worker proxy ×N]
        PQ --> W2[worker ollama ×M]
        XT[external tools] 
        RL[repo-level detectors]
    end
    ST -->|findings_q| CO[FindingsConsumer]
    XT --> CO
    RL --> CO
    W1 --> CO
    W2 --> CO
    CO --> AG[FindingAggregator]
    CO --> CK[(checkpoint)]
    TK[report_ticker<br/>toutes les 5 min] -.snapshot.-> AG
    PR[progress printer] -.lit.-> CO
```

- `files_q` est **bornée** (256). Si l'analyse statique prend du retard, l'exploration attend : c'est la contre-pression, qui évite de charger tout le dépôt en mémoire.
- `findings_q` n'est pas bornée : les findings sont petits, et on ne veut jamais bloquer un worker LLM qui vient de payer un appel.
- Le consommateur, le ticker et l'afficheur de progression vivent **en dehors** du bloc avec échéance. Ils continuent pendant l'arrêt pour vider les files.

## Cycle de vie

```mermaid
stateDiagram-v2
    [*] --> Starting
    Starting --> Analysing: providers vérifiés, checkpoint chargé
    Starting --> Analysing: aucun provider OK (mode statique seul)
    Analysing --> Draining: tout est traité
    Analysing --> Draining: échéance atteinte (TimeoutError)
    Analysing --> Draining: Ctrl+C (CancelledError)
    Draining --> Reporting: findings_q vidée
    Reporting --> Done: rapport final écrit
    Reporting --> Done: rapport partiel écrit
    Done --> [*]
```

## Séquence complète

```mermaid
sequenceDiagram
    actor U as Utilisateur
    participant P as AuditPipeline
    participant Pool as ProviderPool
    participant Ck as CheckpointStore
    participant Ex as RepoExplorer
    participant St as StaticRunner
    participant Sc as WorkScheduler
    participant Wk as Workers LLM
    participant Co as FindingsConsumer
    participant Wr as ReportWriter

    U->>P: audit repo --deadline 16:30 --resume
    P->>Pool: startup_check()
    Pool-->>P: proxy OK, ollama OK
    P->>Ck: load()
    Ck-->>P: findings déjà trouvés, items déjà faits
    P->>Co: rejoue les findings du checkpoint
    P->>Co: start (hors échéance)
    P->>Wr: start report_ticker (hors échéance)

    rect rgb(235, 245, 255)
    Note over P,Wk: TaskGroup sous asyncio.timeout_at(deadline)
    par exploration
        Ex-->>St: SourceFile via files_q
    and analyse statique
        St-->>Co: findings statiques via findings_q
        St-->>Sc: submit(fichier, indices)
        Sc->>Sc: ignore les items déjà faits
    and outils externes
        P-->>Co: findings gitleaks
    and workers
        Wk->>Sc: get() par priorité
        Wk-->>Co: findings LLM
        Wk->>Ck: mark_done(item)
    end
    P->>Sc: close() quand l'exploration et le statique sont finis
    P->>Wk: attend queue.join() puis arrête les workers
    end

    alt échéance atteinte
        P->>P: TimeoutError, workers annulés
        Note over P: partial = True, raison = échéance
    end
    P->>Co: sentinelle de fin, attend la vidange
    P->>Wr: write(snapshot final, partial)
    Wr-->>U: reports/repo/AUDIT.md
```

## Arrêt propre : échéance, Ctrl+C, crash

| Évènement | Mécanisme | Résultat |
|---|---|---|
| Échéance | `async with asyncio.timeout_at(deadline_loop_time)` autour du `TaskGroup` d'analyse | Workers annulés, requêtes httpx abandonnées, findings déjà reçus conservés, rapport **partiel** |
| Ctrl+C | `asyncio.run` annule la tâche principale (`CancelledError`) | Le `finally` appelle `writer.write_sync(snapshot)` **sans await** (sûr pendant une annulation), puis relance l'exception |
| Crash d'un détecteur ou d'un appel LLM | `try/except` locaux (étapes 03 et 04) | Compté, l'audit continue |
| Crash du processus | Checkpoint JSONL écrit au fil de l'eau | `--resume` reprend sans refaire les items terminés |

Notes :

- Sous Windows, `loop.add_signal_handler` n'existe pas. On s'appuie donc sur le comportement de `asyncio.run` en 3.11 (Ctrl+C → annulation de la tâche principale) et sur le `finally`.
- L'échéance est exprimée en heure locale (`"16:30"`), puis convertie une fois en temps de la boucle (`loop.time() + secondes restantes`).
- Prévoir **au moins 15 minutes** entre l'échéance et 17:00 pour relire, commiter et pousser.

## Checkpoints et reprise

Dossier : `reports/<repo>/.checkpoint/` (dans `.gitignore`).

| Fichier | Contenu | Écriture |
|---|---|---|
| `findings.jsonl` | Un finding brut par ligne | Ajout en fin de fichier par le consommateur, via `to_thread` |
| `done.jsonl` | Un `item_id` par ligne, `= sha1(chunk.id + axis + file_sha1)` | Ajout par le worker après succès |

Comme `file_sha1` fait partie de l'identifiant, un fichier modifié entre deux exécutions est ré-analysé. À la reprise, une dernière ligne tronquée par un crash est ignorée.

## Progression

Une ligne toutes les 10 s sur la console, et le détail dans `reports/<repo>/run.log` :

```text
[12:41:07] fichiers 412/412 · statique 412/412 · LLM 138/402 (proxy 109, ollama 29, échecs 3) · findings A11Y 21 SEC 9 GREEN 14 · fin estimée 13:20 · échéance 16:30
```

L'heure de fin estimée vient du débit LLM mesuré sur les 5 dernières minutes. Si elle dépasse l'échéance, un avertissement suggère de baisser `--max-llm-calls` ou de réduire les axes.

## CLI finale

```text
python -m auditor ping
python -m auditor explore <repo>
python -m auditor scan <repo> [--no-processes]
python -m auditor agent <axis> <file> [--provider proxy|ollama]
python -m auditor bench --provider proxy --concurrency 1,2,4
python -m auditor audit <repo>
        [--axes accessibility,security,green_it]
        [--providers proxy,ollama]
        [--no-llm]
        [--deadline 16:30]
        [--max-llm-calls 400]
        [--report-every 300]
        [--resume]
        [--no-processes]
        [--git-commit]
```

## Stratégie conseillée le jour J

| Heure | Action |
|---|---|
| 10:00 | `ping` (vérifier l'IP publique, l'ajouter à la liste du proxy) |
| 10:30 | `audit <repo> --no-llm`, puis **commit et push** : un rapport couvrant les 3 axes existe déjà |
| 10:45 | `audit <repo> --deadline 16:15 --resume` en arrière-plan. Pendant ce temps, ajuster prompts et règles |
| 16:15 | Rapport final ou partiel écrit automatiquement |
| 16:20–16:45 | Relire `AUDIT.md`, commit, push |

## Tests

- Bout en bout sur `mini_repo` avec un faux `LLMClient` (réponses enregistrées) : le rapport contient les findings statiques et LLM attendus.
- Échéance à `now + 2 s` avec un faux LLM lent : le rapport est partiel, sans exception non gérée.
- Faux LLM qui fait échouer le proxy à mi-parcours : tout est traité par Ollama.
- Crash simulé (exception après N items), puis `--resume` : aucun item déjà fait n'est relancé, et le rapport final est identique à une exécution sans crash.
- Ctrl+C manuel sous Windows : un rapport partiel est écrit.

## Critère de fin

- [ ] `audit` complet sur `mini_repo` et sur un vrai dépôt moyen.
- [ ] L'échéance, Ctrl+C et `--resume` se comportent comme décrit.
- [ ] La ligne de progression affiche une heure de fin estimée réaliste.
