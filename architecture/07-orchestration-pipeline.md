# Étape 07 — Orchestration : pipeline async complet

## But

Relier les étapes 01 à 06 en un **pipeline en flux** où tout tourne en même temps :

- exploration, analyse statique, appels LLM et agrégation s'exécutent **simultanément** et communiquent par des files ;
- une **échéance** (ex. 16:30) arrête proprement l'analyse et écrit un rapport partiel ;
- un **rapport partiel** est réécrit toutes les 5 minutes (`report_every_s`) ;
- les **checkpoints** permettent de reprendre après un crash (`--resume`) sans refaire les appels LLM déjà faits ;
- la **progression** s'affiche en continu.

Fin d'étape : `python -m auditor audit <repo> --deadline 16:30` fonctionne de bout en bout, même avec un Ctrl+C ou une coupure du Wi-Fi.

## Fichiers

```text
auditor/pipeline/orchestrator.py   # AuditPipeline, RunOptions, AuditOutcome
auditor/pipeline/checkpoint.py     # CheckpointStore, CheckpointState
auditor/pipeline/progress.py       # ProgressTracker
auditor/pipeline/deadline.py       # resolve_deadline ("16:30" → instant absolu), to_loop_time
auditor/commands.py                # audit_command : fusion CLI + auditor.toml, résumé final
auditor/cli.py                     # parseur de la sous-commande audit
```

## Diagramme de classes

```mermaid
classDiagram
    class AuditPipeline {
        +RunOptions options
        +ProviderPool|None pool
        +RepoExplorer explorer
        +Chunker chunker
        +ExternalToolRunner external
        +TextIO|None out
        +clock() datetime
        +run(repo) AuditOutcome
        -_prepare_llm(state, scheduler, agents, findings_q, checkpoint) LLMWorkerPool|None
        -_analysis(state, scheduler, workers, findings_q, progress)
        -_report_ticker(writer, aggregator, scheduler, workers, state)
        -_build_report(aggregator, scheduler, workers, state, partial_reason) AuditReport
        -_drain_now(findings_q, aggregator)$
        -_progress_renderer(...) Callable
    }
    class RunOptions {
        +list~Axis~ axes
        +bool use_llm
        +time|datetime deadline
        +int max_llm_calls
        +bool resume
        +bool use_processes
        +float report_every_s
        +float progress_every_s
        +Path|None out_dir
        +bool git_commit
    }
    class CheckpointStore {
        +Path directory
        +append_findings(findings)
        +mark_done(item_id)
        +load() CheckpointState
        +clear()
    }
    class CheckpointState {
        +list~Finding~ findings
        +set~str~ done_items
    }
    class ProgressTracker {
        +Counter counters
        +incr(name, amount)
        +llm_started()
        +estimate_end(done, remaining, now) datetime
        +run_printer(render, interval_s, out, log_path)
    }
    class AuditOutcome {
        +list~Path~ report_paths
        +bool partial
        +str reason
        +AuditReport report
        +str commit_status
    }
    AuditPipeline --> RunOptions
    AuditPipeline ..> CheckpointStore
    AuditPipeline ..> ProgressTracker
    AuditPipeline ..> AuditOutcome
    CheckpointStore ..> CheckpointState
```

`AuditPipeline` reçoit ses collaborateurs par injection (pool, explorer, chunker, outils externes, horloge) ; l'agrégateur, le scheduler, les workers, le writer, le checkpoint et la progression sont créés dans `run()`, pour une exécution. Un `_RunState` interne regroupe l'état partagé par les étapes (fichiers lus, compteur statique, erreurs, outils externes, LLM actif ou non).

## Topologie des tâches

```mermaid
flowchart LR
    subgraph AN[_analysis — sous asyncio.timeout_at si échéance]
        EX[walk puis iter_files<br/>threads] -->|générateur async| ST[StaticAnalysisRunner.run<br/>ProcessPool, lots]
        ST -->|fichier + indices| SC[scheduler.submit]
        SC --> PQ[(work PriorityQueue)]
        PQ --> W0[workers gemini ×2]
        PQ -.secours.-> W1[worker proxy ×1]
        PQ -.secours.-> W2[worker ollama ×1]
        XT[tâche external-tools<br/>gitleaks]
        RL[run_repo_level<br/>après le dernier fichier]
    end
    ST -->|findings_q| CO[FindingsConsumer<br/>tâche aggregator]
    XT --> CO
    RL --> CO
    W0 --> CO
    W1 --> CO
    W2 --> CO
    CO --> AG[FindingAggregator]
    CO --> CK[(checkpoint)]
    TK[report_ticker<br/>toutes les 5 min] -.snapshot.-> AG
    PR[progress printer<br/>toutes les 10 s] -.lit.-> AG
```

- L'exploration et l'analyse statique sont chaînées par un **générateur async** (`iter_files` passé à `runner.run` via `tee`, qui garde aussi chaque fichier pour l'inventaire) : pas de file intermédiaire. Le runner ne lit le fichier suivant qu'après avoir rempli et envoyé un lot.
- Chaque `FileScanResult` part dans `findings_q` (findings + indices) et, si le fichier a un contenu et que le LLM est actif, dans `scheduler.submit(file, hints)` : le LLM commence dès le premier fichier.
- Une fois tous les fichiers analysés, l'inventaire est construit (manifestes compris) et les détecteurs de niveau dépôt tournent ; puis on attend gitleaks, on ferme le scheduler et on attend `scheduler.join()`.
- `findings_q` n'est pas bornée : les findings sont petits, et on ne veut jamais bloquer un worker LLM qui vient de payer un appel.
- Le consommateur, le ticker et l'afficheur de progression sont des tâches créées **en dehors** du bloc avec échéance. Le consommateur continue après l'arrêt pour vider la file (au plus 60 s, puis vidange synchrone).

## Cycle de vie

```mermaid
stateDiagram-v2
    [*] --> Starting
    Starting --> Analysing: providers vérifiés, checkpoint chargé
    Starting --> Analysing: --no-llm, budget nul ou aucun provider OK (mode statique seul)
    Analysing --> Draining: tout est traité
    Analysing --> Draining: échéance atteinte (TimeoutError)
    Analysing --> Interrupted: Ctrl+C (CancelledError)
    Interrupted --> [*]: vidange synchrone, write_sync, l'exception remonte
    Draining --> Reporting: sentinelle traitée, findings_q vidée
    Reporting --> Done: rapport final écrit
    Reporting --> Done: rapport partiel écrit
    Done --> [*]: --git-commit éventuel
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
    P->>Ck: load() (sinon clear())
    Ck-->>P: findings déjà trouvés, items déjà faits
    P->>P: aggregator.add_many(findings du checkpoint)
    P->>Pool: startup_check()
    Pool-->>P: gemini OK, proxy OK, ollama OK
    P->>Co: start (hors échéance)
    P->>Wr: start report_ticker + progress (hors échéance)

    rect rgb(235, 245, 255)
    Note over P,Wk: _analysis sous asyncio.timeout_at(deadline)
    par exploration
        Ex-->>St: SourceFile au fil de l'eau (générateur async)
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
    P->>Sc: close() quand l'exploration, le statique et gitleaks sont finis
    P->>Wk: attend scheduler.join() puis stop()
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
| Échéance | `async with asyncio.timeout_at(deadline_loop_time)` autour de `_analysis` | Workers annulés (`finally` → `workers.stop()`), requêtes httpx abandonnées, findings déjà reçus conservés, rapport **partiel** « échéance atteinte » avec les items encore en file listés comme non analysés |
| Ctrl+C | `asyncio.run` annule la tâche principale (`CancelledError`) | Le bloc `except CancelledError` vide `findings_q` sans await (`_drain_now`), appelle `writer.write_sync(report)` (« interruption (Ctrl+C) »), puis relance l'exception ; la CLI renvoie le code 130 |
| Crash d'un détecteur, d'un outil externe ou d'un appel LLM | `try/except` locaux (étapes 03 et 04) | Journalisé, compté dans `Coverage.errors`, l'audit continue |
| Aucun provider au démarrage | `startup_check` tous KO | Audit en analyse statique seule, la raison figure dans les erreurs du rapport |
| Crash du processus | Checkpoint JSONL écrit au fil de l'eau | `--resume` reprend sans refaire les items terminés |
| Échéance déjà passée | `resolve_deadline` lève `ValueError` | Message d'erreur, code de sortie 2, rien n'est lancé |

Notes :

- Sous Windows, `loop.add_signal_handler` n'existe pas. On s'appuie donc sur le comportement de `asyncio.run` en 3.11 (Ctrl+C → annulation de la tâche principale) et sur le `finally`.
- L'échéance est exprimée en heure locale (`"16:30"`, option `--deadline` ou `deadline` dans `auditor.toml`), résolue en datetime du jour par `resolve_deadline`, puis convertie une fois en temps de la boucle par `to_loop_time` (`loop.time() + secondes restantes`).
- Prévoir **au moins 15 minutes** entre l'échéance et 17:00 pour relire, commiter et pousser.

## Checkpoints et reprise

Dossier : `reports/<repo>/.checkpoint/` (dans `.gitignore`).

| Fichier | Contenu | Écriture |
|---|---|---|
| `findings.jsonl` | Un finding brut par ligne (sans `id`, recalculé) | Ajout en fin de fichier par le consommateur (`persist`), via `to_thread` |
| `done.jsonl` | Un `WorkItem.id` JSON par ligne, `= sha1(chunk.id | axis | file_sha1)[:16]` | Ajout via le callback `on_done` des workers après succès, via `to_thread` |

Les écritures viennent de threads : `CheckpointStore` les sérialise avec un `threading.Lock`. Comme `file_sha1` fait partie de l'identifiant, un fichier modifié entre deux exécutions est ré-analysé. À la reprise, une ligne tronquée ou invalide est ignorée. Sans `--resume`, le checkpoint précédent est effacé (`clear()`).

## Progression

Une ligne toutes les 10 s (`progress_every_s`) sur la console, recopiée dans `reports/<repo>/run.log` (ignoré par git) :

```text
[12:41:07] fichiers 412/412 · statique 412/412 · LLM 138/402 (gemini 109, proxy 29, échecs 3) · fin estimée 13:20 · constats bruts 57 · échéance 16:30
```

L'heure de fin estimée vient du débit LLM moyen depuis le lancement des workers (`ProgressTracker.estimate_end`) appliqué aux items encore en file. Le détail de chaque étape est dans le journal (étape 09).

## CLI finale

```text
python -m auditor [--config auditor.toml] [--env-file .env]
                  [--log-level debug|info|warning|error] [-v | -vv]
                  [--log-file logs/auditor.log | --no-log-file]
                  <commande>

python -m auditor ping [--timeout 120]
python -m auditor explore <repo> [--tree-lines 40]
python -m auditor scan <repo> [--no-processes] [--show-hints]
python -m auditor agent <axis> <file> [--provider gemini|proxy|ollama] [--max-chunks 3]
python -m auditor bench --provider proxy [--concurrency 1,2,4] [--repo <dépôt>] [--chunks 12]
python -m auditor audit <repo>
        [--axes accessibility,security,green_it]
        [--no-llm]
        [--deadline 16:30]
        [--max-llm-calls 400]
        [--report-every 300]
        [--resume]
        [--no-processes]
        [--out reports/<repo>]
        [--git-commit]
```

Les options non données reprennent `auditor.toml` (`audit_command`) : axes, budget, intervalle des rapports partiels, échéance. Le choix du provider n'est pas une option : il suit les priorités de `auditor.toml` et les clés présentes dans `.env`. Codes de sortie : 0 (rapport écrit, même partiel), 2 (configuration ou entrée invalide), 130 (Ctrl+C).

## Stratégie conseillée le jour J

| Heure | Action |
|---|---|
| 10:00 | `ping` : vérifier le provider actif (Gemini, sinon proxy, sinon Ollama) |
| 10:30 | `audit <repo> --no-llm`, puis **commit et push** : un rapport couvrant les 3 axes existe déjà |
| 10:45 | `audit <repo> --deadline 16:15 --resume` en arrière-plan. Pendant ce temps, ajuster prompts et règles |
| 16:15 | Rapport final ou partiel écrit automatiquement |
| 16:20–16:45 | Relire `AUDIT.md`, commit, push |

## Tests

`tests/test_pipeline.py` :

- audit statique seul de `mini_repo` ; bout en bout avec un faux `LLMClient` : les findings statiques et LLM fusionnent ;
- provider principal qui échoue : le secours termine l'audit ; aucun provider : audit statique seul ;
- échéance proche avec un faux LLM lent : rapport partiel, sans exception non gérée ; échéance déjà passée : refusée ;
- `--resume` : aucun item déjà fait n'est relancé ;
- rapport partiel périodique ; `audit_command` en statique et avec un proxy simulé par `httpx.MockTransport` ;
- `resolve_deadline`, checkpoint avec ligne tronquée, estimation de fin.

Manuel : Ctrl+C sous Windows, un rapport partiel est écrit.

## Critère de fin

- [x] `audit` complet sur `mini_repo` et sur de vrais dépôts (rapports dans `reports/`).
- [ ] L'échéance, Ctrl+C et `--resume` se comportent comme décrit (échéance et reprise testées automatiquement, Ctrl+C à vérifier à la main).
- [ ] La ligne de progression affiche une heure de fin estimée réaliste.
