# Étape 04 — Agents LLM par axe

## But

Le LLM trouve ce que les regex ne voient pas : une entrée utilisateur qui arrive non validée jusqu'à une requête, un algorithme coûteux, un composant inaccessible au clavier, des requêtes réseau répétées. Il **confirme ou écarte** aussi les indices statiques.

Principes pour un modèle 4B :

- **une tâche = un axe × un chunk** (≤ 120 lignes) ;
- une **checklist courte** (≤ 7 règles), avec les mêmes identifiants que l'étape 03 ;
- une **sortie JSON stricte** et petite, `temperature` 0.1, `max_tokens` ≈ 800 ;
- un **exemple** dans le prompt, les numéros de ligne affichés dans le code ;
- **contrôle anti-hallucination** : la preuve citée doit exister dans le chunk.

Fin d'étape :
- `python -m auditor agent security src/server.js` affiche la réponse brute et les findings extraits ;
- `python -m auditor bench --provider proxy --concurrency 1,2,4` mesure le débit (chunks/min) pour calibrer `max_concurrency`.

## Fichiers

```text
auditor/agents/base.py           # AxisAgent, RuleSpec, WorkItem
auditor/agents/accessibility.py
auditor/agents/security.py
auditor/agents/green.py
auditor/agents/prompts/*.txt     # prompts système par axe
auditor/agents/parser.py         # ResponseParser
auditor/agents/scheduler.py      # WorkScheduler, LLMBudget
auditor/agents/workers.py        # LLMWorker, LLMWorkerPool
```

## Diagramme de classes

```mermaid
classDiagram
    class RuleSpec {
        +str id
        +str description
        +Severity default_severity
    }
    class AxisAgent {
        <<abstract>>
        +Axis axis
        +list~RuleSpec~ rules
        +set~FileKind~ relevant_kinds
        +str system_prompt
        +is_relevant(chunk) bool
        +build_messages(item) list~dict~
        +analyze(client, item) AgentResult
    }
    class AccessibilityAgent
    class SecurityAgent
    class GreenITAgent
    class WorkItem {
        +str id
        +int priority
        +Axis axis
        +Chunk chunk
        +str file_sha1
        +list~Finding~ hints
        +int attempts
    }
    class AgentResult {
        +WorkItem item
        +list~Finding~ findings
        +str raw
        +bool parse_ok
        +str provider
        +float latency_s
    }
    class ResponseParser {
        +parse(raw, item, rules) list~Finding~
        -strip_reasoning(raw) str
        -extract_json(text) dict
        -verify_evidence(finding, chunk) float
    }
    class WorkScheduler {
        -asyncio.PriorityQueue queue
        -LLMBudget budget
        -dict~Axis,AxisAgent~ agents
        -int seq
        +submit(file, hints)
        +requeue(item)
        +close()
        +skipped() list~WorkItem~
    }
    class LLMBudget {
        +int max_calls
        +int used
        +try_take() bool
    }
    class LLMWorker {
        +ProviderSlot slot
        +run(queue, out_queue)
    }
    class LLMWorkerPool {
        +list~LLMWorker~ workers
        +start(task_group)
        +join()
    }

    AxisAgent <|-- AccessibilityAgent
    AxisAgent <|-- SecurityAgent
    AxisAgent <|-- GreenITAgent
    AxisAgent o-- RuleSpec
    AxisAgent --> ResponseParser
    AxisAgent ..> AgentResult
    WorkScheduler --> LLMBudget
    WorkScheduler o-- AxisAgent
    WorkScheduler ..> WorkItem
    LLMWorkerPool *-- LLMWorker
    LLMWorker ..> AxisAgent
    WorkItem --> Chunk
```

## Routage : quels chunks vont à quel agent

| Agent | Types de fichiers pertinents |
|---|---|
| Accessibilité | MARKUP, STYLE |
| Sécurité | SCRIPT, CONFIG, MARKUP (formulaires, scripts inline) |
| Green IT | SCRIPT, MARKUP, STYLE, CONFIG de build (`webpack`, `vite`) |

Les fichiers minifiés, lockfiles, binaires et vendored ne sont **jamais** envoyés.

## Priorités et budget

`WorkScheduler.submit(file, hints)` découpe le fichier (étape 02). Pour chaque chunk et chaque axe pertinent, il crée un `WorkItem` avec une **priorité** (plus petit = plus urgent) :

| Critère | Effet |
|---|---|
| Indice statique critique ou majeur dans le chunk | −50 |
| Fichier d'entrée (`index.html`, `app.*`, `server.*`, `routes/`, `api/`, `controllers/`) | −20 |
| Type principal de l'axe (MARKUP pour l'accessibilité, SCRIPT pour la sécurité) | −10 |
| Tests, exemples, docs | +30 |

La file est une `asyncio.PriorityQueue` de tuples `(priority, seq, item)`. `seq` est un compteur croissant : il départage les égalités sans jamais comparer deux `WorkItem`.

`LLMBudget` (`max_llm_calls`) borne le nombre d'appels. Les items restants sont marqués « non analysés » et listés dans le rapport (couverture). Sous échéance, on a donc traité **les plus importants d'abord**.

## Prompt (exemple axe sécurité)

Le prompt est en anglais (meilleure fiabilité sur un modèle 4B). Les champs `title` et `fix` sont demandés en français.

```text
You are a security auditor. Analyze ONLY the code snippet below.
Check ONLY these rules:
- SEC-SQL-INJECTION: user input concatenated into a SQL query
- SEC-CMD-INJECTION: user input passed to a shell command
- SEC-XSS: untrusted data written to HTML (innerHTML, v-html, eval...)
- SEC-INPUT-VALIDATION: request data used without validation
- SEC-PERMISSIVE-CONFIG: CORS *, debug mode, disabled TLS checks
- SEC-SECRET: hard-coded password, token or API key
Reply with JSON only, no text before or after:
{"findings":[{"rule":"SEC-XSS","line":42,"severity":"major","evidence":"el.innerHTML = req.query.name","title":"...in French...","fix":"...in French..."}]}
"line" must be a line number shown in the snippet. "evidence" must be copied exactly from the snippet.
If nothing matches, reply {"findings":[]}.
```

Message utilisateur :

```text
File: src/server.js (lines 31-150)
Static analysis suspects: line 42 SEC-XSS, line 77 SEC-SQL-INJECTION
31| const express = require('express')
...
```

## Parsing robuste (`ResponseParser`)

1. Retirer `<think>…</think>` et les blocs ```` ``` ````.
2. Extraire le premier objet `{…}` équilibré, puis `json.loads`. En cas d'échec, une réparation minimale (virgules en trop, guillemets simples) et un nouvel essai.
3. Valider **chaque élément séparément** avec pydantic : un élément invalide est ignoré, pas toute la réponse.
4. Normaliser la gravité (`critical/critique/high` → CRITICAL, `major/majeure/medium` → MAJOR, sinon MINOR).
5. Si la règle n'est pas dans la checklist, `rule_id = "<AXE>-OTHER"` et la confiance baisse.
6. **Vérification de la preuve** : `evidence` (espaces normalisés) doit apparaître dans le chunk.
   - Présente : confiance 0.6, ou 0.85 si elle recoupe un indice statique de même règle à ±2 lignes.
   - Absente, mais ligne valide : 0.35 (sera sous le seuil du rapport).
   - Ligne hors du chunk : on cherche la preuve dans le chunk pour corriger la ligne, sinon on écarte l'élément.
7. Si le JSON est illisible, **une** relance : on ajoute la réponse fautive et *« Your previous answer was not valid JSON. Reply with JSON only. »*. Au deuxième échec, `AgentResult.parse_ok = False`, compté dans les statistiques.

## Workers et bascule de provider

`LLMWorkerPool` lance, pour chaque provider, `max_concurrency` workers (coroutines) qui consomment **la même file**. Exemple : proxy ×4 et Ollama ×1 font 5 workers et au plus 5 appels simultanés.

```mermaid
sequenceDiagram
    participant Sch as WorkScheduler
    participant Q as PriorityQueue
    participant Wp as Worker proxy
    participant Wo as Worker Ollama
    participant Ag as AxisAgent
    participant CB as Breaker proxy
    participant Out as findings_queue

    Sch->>Q: put(priority, seq, item)
    par workers concurrents
        Wp->>Q: get()
        Q-->>Wp: item A
        Wp->>CB: allow()
        alt proxy disponible
            Wp->>Ag: analyze(client proxy, item A)
            Ag->>Ag: build_messages puis complete puis parse
            alt JSON invalide
                Ag->>Ag: relance unique avec rappel JSON
            end
            Ag-->>Wp: AgentResult
            Wp->>Out: put(findings)
        else circuit ouvert ou LLMUnavailableError
            Wp->>Q: requeue(item A, attempts+1)
            Wp->>Wp: sleep(cooldown restant)
        end
    and
        Wo->>Q: get()
        Q-->>Wo: item B ou item A remis en file
        Wo->>Ag: analyze(client ollama, item)
        Ag-->>Wo: AgentResult
        Wo->>Out: put(findings)
    end
```

Règles des workers :

- `queue.task_done()` est **toujours** appelé (`try/finally`). L'orchestrateur peut ainsi attendre `queue.join()`.
- Un item remis en file plus de 3 fois est abandonné et compté comme échec.
- `LLMAuthError` (403) ouvre le circuit du provider tout de suite et journalise un message clair sur la liste d'IP.
- `CancelledError` n'est jamais avalée : l'échéance doit pouvoir arrêter les workers.

## Calibration (`bench`)

`bench` envoie les mêmes 12 chunks du `mini_repo` avec une concurrence de 1, 2 puis 4, et mesure :

| Mesure | Sert à |
|---|---|
| chunks/min | choisir `max_concurrency` (on s'arrête quand le débit ne monte plus) |
| latence p50 / p95 | régler `request_timeout_s` |
| taux de JSON valide | ajuster le prompt et `max_tokens` |

Le budget du jour J se calcule ainsi : `max_llm_calls ≈ débit (chunks/min) × minutes disponibles × 0.8`.

## Tests

- Le parser sur des réponses enregistrées : JSON propre, entouré de texte, avec `<think>`, tronqué, avec une preuve inventée, avec une ligne hors du chunk.
- Les workers avec un faux `LLMClient` : un provider en panne, vérifier que tous les items sont traités par l'autre et qu'aucun ne l'est deux fois.
- Le scheduler : ordre des priorités, budget atteint, liste `skipped()`.

## Critère de fin

- [ ] `agent` renvoie des findings avec des lignes justes sur `mini_repo`.
- [ ] Wi-Fi coupé en plein `bench` : Ollama reprend les items, sans crash.
- [ ] `max_concurrency` du proxy calibré et reporté dans `auditor.toml`.
