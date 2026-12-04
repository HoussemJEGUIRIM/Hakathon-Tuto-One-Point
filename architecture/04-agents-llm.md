# Étape 04 — Agents LLM par axe

## But

Le LLM trouve ce que les regex ne voient pas : une entrée utilisateur qui arrive non validée jusqu'à une requête, un algorithme coûteux, un composant inaccessible au clavier, des requêtes réseau répétées. Il **confirme ou écarte** aussi les indices statiques.

Principes pour un modèle 4B :

- **une tâche = un axe × un chunk** (≤ 120 lignes) ;
- une **checklist courte** (≤ 7 règles), avec les mêmes identifiants que l'étape 03 ;
- une **sortie JSON stricte** et petite, `temperature` 0.1, `max_tokens` ≈ 800 ;
- un **exemple** dans le prompt, les numéros de ligne affichés dans le code ;
- **contrôle anti-hallucination** : la preuve citée doit exister dans le chunk ;
- **aucun secret ne quitte la machine** : les secrets du chunk sont masqués avant l'envoi au provider.

Fin d'étape :
- `python -m auditor agent security src/server.js [--provider proxy] [--max-chunks 3]` affiche la réponse brute et les findings extraits ;
- `python -m auditor bench --provider proxy --concurrency 1,2,4 [--chunks 12] [--repo <dépôt>]` mesure le débit (chunks/min) pour calibrer `max_concurrency`.

## Fichiers

```text
auditor/agents/base.py           # AxisAgent, RuleSpec, WorkItem, AgentResult, JSON_REMINDER
auditor/agents/axes.py           # AccessibilityAgent, SecurityAgent, GreenITAgent, default_agents()
auditor/agents/parser.py         # ResponseParser, LLMFindingItem, extract_json
auditor/agents/scheduler.py      # WorkScheduler, LLMBudget, priority_of
auditor/agents/workers.py        # LLMWorkerPool, WorkerStats
auditor/commands.py              # sous-commandes agent et bench
```

Le prompt système est construit par `AxisAgent.system_prompt()` à partir de la checklist de l'agent (pas de fichiers de prompt séparés) : ajouter une règle = ajouter un `RuleSpec`.

## Diagramme de classes

```mermaid
classDiagram
    class RuleSpec {
        <<frozen>>
        +str id
        +str description
        +Severity default_severity
    }
    class AxisAgent {
        <<abstract>>
        +Axis axis$
        +str role$
        +tuple~RuleSpec~ rules$
        +frozenset~FileKind~ relevant_kinds$
        +ResponseParser parser
        +int max_tokens = 800
        +is_relevant(chunk) bool
        +system_prompt() str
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
        +make_id(chunk, axis, file_sha1) str$
    }
    class AgentResult {
        +WorkItem item
        +list~Finding~ findings
        +str raw
        +bool parse_ok
        +str provider
        +float latency_s
        +int calls
    }
    class ResponseParser {
        +parse(raw, item, rules, axis) list~Finding~|None
        -_to_finding(entry, item, rules, axis) Finding|None
        -_locate(entry, lines, masked_lines) tuple
    }
    class WorkScheduler {
        +PriorityQueue queue
        +LLMBudget budget
        +dict~Axis,AxisAgent~ agents
        +Chunker chunker
        +set~str~ skip_ids
        +Counter scheduled
        +Counter resumed
        +list skipped
        +submit(file, hints) int
        +requeue(item, count_attempt)
        +record_skipped(item, reason)
        +close()
        +pending_items() list~WorkItem~
        +join()
    }
    class LLMBudget {
        +int max_calls
        +int used
        +remaining int
        +try_take(calls) bool
        +refund(calls)
    }
    class LLMWorkerPool {
        +ProviderPool pool
        +WorkerStats stats
        +int max_attempts = 3
        +float give_up_after_s = 600
        +start() list~Task~
        +stop()
        -_worker(slot)
        -_process(slot, item)
    }
    class WorkerStats {
        +int calls
        +int failures
        +int parse_failures
        +Counter done_by_axis
        +Counter by_provider
        +list failed
        +list~float~ latencies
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
    LLMWorkerPool --> WorkScheduler
    LLMWorkerPool *-- WorkerStats
    LLMWorkerPool ..> AxisAgent
    WorkItem --> Chunk
```

## Routage : quels chunks vont à quel agent

| Agent | Types de fichiers pertinents |
|---|---|
| Agent | Types de fichiers pertinents | Checklist |
|---|---|---|
| Accessibilité (WCAG 2.2) | MARKUP, STYLE | `A11Y-IMG-ALT`, `A11Y-FORM-LABEL`, `A11Y-KEYBOARD`, `A11Y-LINK-TEXT`, `A11Y-HEADINGS`, `A11Y-CONTRAST`, `A11Y-LANG` |
| Sécurité (OWASP Top 10) | SCRIPT, CONFIG, MARKUP | `SEC-SQL-INJECTION`, `SEC-CMD-INJECTION`, `SEC-XSS`, `SEC-INPUT-VALIDATION`, `SEC-AUTH`, `SEC-PERMISSIVE-CONFIG`, `SEC-SECRET` |
| Green IT | SCRIPT, MARKUP, STYLE | `GREEN-REQUEST-IN-LOOP`, `GREEN-COSTLY-LOOP`, `GREEN-NO-CACHE`, `GREEN-DOM-IN-LOOP`, `GREEN-HEAVY-DEP`, `GREEN-THIRD-PARTY`, `GREEN-IMG-LAZY` |

`default_agents(axes)` ne crée que les agents des axes demandés. Les fichiers minifiés, trop gros, binaires, lockfiles et vendored ne sont **jamais** envoyés (ils n'ont pas de contenu découpable).

## Priorités et budget

`WorkScheduler.submit(file, hints)` découpe le fichier (étape 02). Pour chaque chunk et chaque axe pertinent, il crée un `WorkItem` (avec les indices statiques de cet axe situés dans le chunk) et lui donne une **priorité** `priority_of(axis, chunk, hints)`, partant de 100 (plus petit = plus urgent) :

| Critère | Effet |
|---|---|
| Indice statique critique ou majeur dans le chunk | −50 |
| Fichier d'entrée (`index.*`, `app.*`, `server.*`, `main.*`, `routes/`, `api/`, `controllers/`) | −20 |
| Type principal de l'axe (MARKUP pour l'accessibilité, SCRIPT pour la sécurité et le Green IT) | −10 |
| Tests, spec, docs, exemples, fixtures | +30 |

`WorkItem.id = sha1(chunk.id | axis | file_sha1)[:16]`. Un item dont l'id figure dans `skip_ids` (reprise, étape 07) n'est pas remis en file : il est compté dans `resumed`.

La file est une `asyncio.PriorityQueue` de tuples `(priority, seq, item)`. `seq` est un compteur croissant : il départage les égalités sans jamais comparer deux `WorkItem`.

`LLMBudget` (`max_llm_calls`) borne le nombre d'appels : un worker réserve un appel (`try_take`) avant d'analyser, le rend (`refund`) si l'appel échoue, et en consomme un de plus si la relance JSON a été nécessaire. Une fois le budget épuisé, les items restants passent par `record_skipped` (« budget d'appels LLM atteint ») et sont listés dans la couverture du rapport. Sous échéance, on a donc traité **les plus importants d'abord**.

## Prompt (exemple axe sécurité)

Le prompt est en anglais (meilleure fiabilité sur un petit modèle). Les champs `title` et `fix` sont demandés en français. Il est généré par `AxisAgent.system_prompt()` :

```text
You are an expert application security (OWASP Top 10) auditor reviewing source code.
Analyze ONLY the code snippet given by the user.
Check ONLY these rules:
- SEC-SQL-INJECTION: user input concatenated into a SQL query
- SEC-CMD-INJECTION: user input passed to a shell command
- SEC-XSS: untrusted data written to HTML (innerHTML, v-html, echo, eval)
- SEC-INPUT-VALIDATION: request data used without any validation
- SEC-AUTH: sensitive route or action without authentication or authorization
- SEC-PERMISSIVE-CONFIG: CORS *, debug mode, disabled TLS checks
- SEC-SECRET: hard-coded password, token or API key
Reply with a JSON object only, no text before or after, in this exact shape:
{"findings":[{"rule":"<rule id>","line":<line number shown in the snippet>,"severity":"critical|major|minor","evidence":"<code copied exactly from that line>","title":"<short title in French>","fix":"<how to fix it, in French>"}]}
Report only real problems visible in the snippet. If nothing matches, reply {"findings":[]}.
```

Message utilisateur (`build_messages`) :

```text
File: src/server.js (lines 31-150)
Static analysis suspects: line 42 SEC-XSS, line 77 SEC-SQL-INJECTION
Code:
31| const express = require('express')
...
```

Avant l'envoi, `find_secret_values(chunk.text)` repère les secrets du chunk (sur le texte brut, car le préfixe de numéro de ligne masquerait les affectations) et `mask_values` les remplace dans le texte numéroté : **le provider ne voit jamais un secret en clair**.

## Parsing robuste (`ResponseParser`)

1. `extract_json` retire `<think>…</think>` (même non fermé) et les blocs ```` ``` ````, extrait le premier objet ou tableau JSON équilibré, puis `json.loads`. En cas d'échec, une réparation minimale (virgules en trop) et un nouvel essai. Aucun JSON : `parse` renvoie `None`.
2. Accepte `{"findings": [...]}`, un objet seul ayant une clé `rule`, ou directement une liste.
3. Valide **chaque élément séparément** (`LLMFindingItem`, qui accepte `"42"` ou `"L42"` pour la ligne) : un élément invalide est ignoré, pas toute la réponse.
4. Normalise la gravité avec `Severity.parse` (`critical/critique/high` → CRITICAL, `major/majeure/medium` → MAJOR, sinon MINOR). Sans gravité : celle par défaut de la règle.
5. Si la règle n'est pas dans la checklist, `rule_id = "<AXE>-OTHER"` et la confiance est plafonnée à 0.5.
6. **Vérification de la preuve** : `evidence` (espaces normalisés) doit apparaître sur la ligne citée, sinon à ±2 lignes, sinon n'importe où dans le chunk (la ligne est alors corrigée). La comparaison accepte la ligne brute **ou** la ligne masquée, puisque c'est elle que le modèle a vue.
   - Trouvée : confiance 0.6, ou 0.85 si elle recoupe un indice statique de même règle à ±2 lignes.
   - Introuvable, mais ligne dans le chunk : 0.35 (sous le seuil du rapport, donc en annexe).
   - Introuvable et ligne hors du chunk : l'élément est écarté.
7. Titre, preuve et correction repassent par le masquage des secrets avant de devenir un `Finding` (source `LLM`).
8. Si le JSON est illisible, `AxisAgent.analyze` fait **une** relance : il ajoute la réponse fautive et `JSON_REMINDER` (*« Your previous answer was not valid JSON. Reply with the JSON object only. »*). Au deuxième échec, `AgentResult.parse_ok = False`, compté dans `WorkerStats.parse_failures`.

## Workers et bascule de provider

`LLMWorkerPool.start()` lance, pour **chaque** provider du pool, `max_concurrency` workers (tâches nommées `llm-<provider>-<n>`) qui consomment **la même file**. Exemple avec `auditor.toml` : gemini ×2, proxy ×1, ollama ×1, soit 4 workers. Mais un worker ne prend un item que si son provider fait partie de `ProviderPool.active()` (meilleur niveau de priorité disponible) : les workers de secours **dorment** (`idle_poll_s` = 1 s) tant que le niveau préféré répond.

```mermaid
sequenceDiagram
    participant Sch as WorkScheduler
    participant Q as PriorityQueue
    participant Wg as Worker gemini
    participant Wp as Worker proxy
    participant Ag as AxisAgent
    participant CB as Breaker gemini
    participant Out as findings_queue

    Sch->>Q: put(priority, seq, item)
    par workers concurrents
        Wg->>Q: get() (gemini actif)
        Q-->>Wg: item A
        Wg->>CB: allow()
        alt circuit fermé
            Wg->>Ag: analyze(client gemini, item A)
            Ag->>Ag: build_messages puis complete puis parse
            alt JSON invalide
                Ag->>Ag: relance unique avec JSON_REMINDER
            end
            Ag-->>Wg: AgentResult
            Wg->>CB: record_success()
            Wg->>Out: put(findings)
        else LLMError (réseau, 429, timeout…)
            Wg->>CB: record_failure()
            Wg->>Q: requeue(item A, attempts+1)
        end
    and
        Wp->>Wp: proxy pas actif : sleep(1 s)
        Note over Wp: après 3 échecs, le circuit de gemini s'ouvre
        Wp->>Q: get() (proxy devenu actif)
        Q-->>Wp: item A remis en file
        Wp->>Ag: analyze(client proxy, item A)
        Ag-->>Wp: AgentResult
        Wp->>Out: put(findings)
    end
```

Règles des workers :

- `queue.task_done()` est **toujours** appelé (`try/finally`). L'orchestrateur peut ainsi attendre `scheduler.join()`.
- Circuit fermé côté pool mais `allow()` refusé (test demi-ouvert déjà en cours) : l'item est remis en file **sans** compter de tentative.
- `LLMAuthError` (401/403) : `breaker.trip()` écarte le provider tout de suite, l'appel est remboursé au budget, l'item est remis en file sans compter de tentative.
- Autre `LLMError` : `record_failure()`, remboursement, et remise en file. Au bout de `max_attempts = 3` échecs, l'item est abandonné (« échec après 3 tentatives ») et listé dans la couverture.
- Si **aucun** provider n'est disponible pendant `give_up_after_s` (600 s), tous les items en file sont abandonnés (« aucun provider LLM disponible ») pour que l'audit se termine.
- `CancelledError` n'est jamais avalée : l'échéance doit pouvoir arrêter les workers (`stop()` les annule).
- Callback `on_done(item, result)` après chaque succès : l'orchestrateur y écrit le checkpoint (étape 07).

## Calibration (`bench`)

`bench` envoie les mêmes chunks (12 par défaut, `--chunks`) du `mini_repo` (ou de `--repo`) au provider choisi, avec une concurrence de 1, 2 puis 4 (`--concurrency`), et affiche un tableau :

| Mesure | Sert à |
|---|---|
| chunks/min | choisir `max_concurrency` : `bench` recommande le plus petit niveau au-delà duquel le débit progresse de moins de 10 % |
| latence p50 / p95 | régler `request_timeout_s` |
| taux de JSON valide | ajuster le prompt et `max_tokens` |

Le budget du jour J se calcule ainsi : `max_llm_calls ≈ débit (chunks/min) × minutes disponibles × 0.8`.

Mesure retenue : le proxy VPS traite une requête à la fois (concurrence 4 = même débit, latence × 8), d'où `max_concurrency = 1`.

## Tests

`tests/test_agents.py` :

- le parser sur des réponses enregistrées : JSON propre, entouré de texte, avec `<think>`, tronqué, avec une preuve inventée, avec une ligne hors du chunk, règle inconnue ;
- masquage : aucun secret dans les messages envoyés ni dans les findings produits ;
- `analyze` : relance unique sur JSON invalide, abandon après la deuxième réponse invalide ;
- les workers avec un faux `LLMClient` : le provider de secours reste inactif tant que le principal répond, puis reprend tout quand il tombe ; une `LLMAuthError` écarte le provider tout de suite ; budget épuisé ; items abandonnés faute de provider ;
- le scheduler : routage par axe, ordre des priorités, reprise (`skip_ids`).

## Critère de fin

- [x] `agent` renvoie des findings avec des lignes justes sur `mini_repo`.
- [ ] Wi-Fi coupé en plein audit : le niveau de secours reprend les items, sans crash (couvert par les tests avec un faux client, à revérifier en réel).
- [x] `max_concurrency` du proxy calibré (1) et reporté dans `auditor.toml`.
