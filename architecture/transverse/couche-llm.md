# Couche LLM (transverse)

[← Vue d'ensemble](../README.md)

## 1. Rôle

Tous les agents passent par la même interface, `complete_json(system, user, schema, task=…)`. Elle renvoie un `dict` **validé contre un schéma JSON**, ou `None`. Ce qu'elle garantit :

- un **cache disque** : relancer le même audit ne coûte rien et reprend après un Ctrl+C ;
- la **validation** de la réponse, avec de nouvelles tentatives quand le JSON est invalide ;
- un **journal** de chaque appel dans `prompts.jsonl` ;
- la **résilience** : disjoncteur par fournisseur, pool de fournisseurs, chaîne de repli entre backends ;
- **jamais d'exception vers l'agent** : en cas d'échec, l'agent reçoit `None` et passe à la suite (repli déterministe).

Les schémas demandés aux agents ne prévoient que des constats, des verdicts et des plans de lecture. En cible « détection seule », `FIX_SCHEMA` n'est plus appelé.

## 2. Entrées et sorties

| Entrée | Type | Source |
| --- | --- | --- |
| `system` | `str` : prompt système de l'agent (`SYSTEM_AUDIT`, `SYSTEM_WIDE`, `SYSTEM_VERIF`, `SYSTEM_EXPLORE`) | [`audit/prompts.py`](../../audit/prompts.py) |
| `user` | `str` : extrait numéroté, avec les secrets déjà masqués, et la question | agent |
| `schema` | `dict` : schéma JSON (`audit_schema`, `VERIF_SCHEMA`, `EXPLORE_*_SCHEMA`) | agent |
| `task` | `str` : étiquette pour le journal (`auditor/security/routes/x.js:1-150`) | agent |
| `cfg` | `retries`, `[claude]`, `[ollama]`, `[providers.*]`, `fallback` | `config.toml` |

| Sortie | Type | Fichier |
| --- | --- | --- |
| réponse | `dict` validé, ou `None` | — |
| journal | `{task, engine, seconds, system, prompt, answer, cached?, error?, attempt?, usage?}` | `runs/<nom>/<horodatage>/prompts.jsonl` |
| cache | `{_v: 2, answer, usage}` | `.cache/llm/<sha256>.json` |
| statistiques | `calls`, `cache`, `failures`, `seconds`, `tokens_in`, `tokens_out`, `tokens_cached`, `api_cost_usd`, `remote_calls`, `by_engine`, `switch` | `meta.llm`, puis empreinte |

## 3. Code actuel

- `Backend.complete_json` : [`audit/llm/__init__.py:116`](../../audit/llm/__init__.py#L116)
- `validate` : [`:26`](../../audit/llm/__init__.py#L26)
- `extract_json` : [`:48`](../../audit/llm/__init__.py#L48)
- `Pool` : [`audit/llm/__init__.py:217`](../../audit/llm/__init__.py#L217)
- `Fallback` : [`:306`](../../audit/llm/__init__.py#L306)
- `_HARD_ERROR` : [`:201`](../../audit/llm/__init__.py#L201)
- `get_backend` : [`:475`](../../audit/llm/__init__.py#L475)
- `ClaudeCLI` : [`audit/llm/claude_cli.py:19`](../../audit/llm/claude_cli.py#L19)
- `Ollama` : [`audit/llm/ollama.py:19`](../../audit/llm/ollama.py#L19)
- `OpenAICompat` : [`audit/llm/openai_compat.py:30`](../../audit/llm/openai_compat.py#L30)
- Disjoncteur : `_failure` et `_success`, [`audit/llm/openai_compat.py:162-173`](../../audit/llm/openai_compat.py#L162)

## 4. Diagramme de classes

```mermaid
classDiagram
    class LLMBackend {
        <<interface>>
        +complete_json(system, user, schema, task, max_items) dict
        +check() str
        +enabled() bool
        +available() bool
        +stats() dict
        +label str
        +source_label() str
        +thread_error() str
    }
    class LLMError {
        <<exception>>
    }
    class Backend {
        +str name
        +bool remote
        +dict cfg
        +str model
        +Path run_dir
        +Path cache_dir
        +int calls
        +int cache_hits
        +int failures
        +float seconds
        +int tok_in
        +int tok_out
        +float cost_usd
        +str last_error
        +int consec_errors
        +complete_json(system, user, schema, task) dict
        #_raw(system, user, schema) str
        -_write_log(task, system, user, response, seconds)
        +stats() dict
    }
    class ClaudeCLI {
        +str exe
        +float timeout
        +bool use_schema
        +bool via_cmd
        +check() str
        #_raw() str
    }
    class Ollama {
        +str url
        +int num_ctx
        +float timeout
        +bool think_supported
        +check() str
        #_raw() str
    }
    class OpenAICompat {
        +str base_url
        +str api_key
        +float timeout
        +int max_concurrency
        +BoundedSemaphore slots
        +list json_modes
        +int breaker_failures
        +float breaker_cooldown
        -int _fails
        -float _open_until
        +configured() str
        +check() str
        +circuit_open() bool
        #_raw() str
        -_failure()
        -_success()
    }
    class Pool {
        +list~OpenAICompat~ members
        -dict _busy
        +complete_json() dict
        +check() str
        +available() bool
    }
    class Fallback {
        +list chain
        +int i
        +list~dict~ switches
        +active
        +primary
        +switch dict
        -_switch(frm, reason) bool
        +check() str
        +complete_json() dict
    }
    LLMBackend <|.. Backend
    LLMBackend <|.. Pool
    LLMBackend <|.. Fallback
    Backend <|-- ClaudeCLI
    Backend <|-- Ollama
    Backend <|-- OpenAICompat
    Pool o-- "1..*" OpenAICompat
    Fallback o-- "1..*" LLMBackend
    Backend ..> LLMError : intercepte
```

`LLMBackend` est un contrat implicite (duck typing) : `Pool` et `Fallback` n'héritent pas de `Backend`. Un `Backend` nommé `"none"` sert de backend « outils seuls » : `enabled()` vaut faux et `complete_json` renvoie `None`.

## 5. Diagrammes de séquence

### 5.1 `complete_json` : cache, appel, validation, nouvelles tentatives

```mermaid
sequenceDiagram
    autonumber
    participant AG as Agent
    participant B as Backend.complete_json
    participant C as .cache/llm
    participant R as _raw (CLI, HTTP)
    participant J as prompts.jsonl

    AG->>B: system, user, schema, task
    alt backend none
        B-->>AG: None
    end
    B->>B: ajouter le schéma au prompt, puis key = sha256(label, system, user, schema)
    B->>C: lire key.json
    alt trouvé et JSON lisible
        C-->>B: answer, usage
        B->>J: cached = true
        B-->>AG: answer
    else absent ou corrompu
        loop attempt = 0..retries (2)
            B->>R: system, prompt, schema
            alt LLMError : délai, HTTP, connexion, circuit ouvert
                R-->>B: exception
                B->>B: consec_errors++, last_error
                B->>J: error
                B->>B: sortir de la boucle, sans nouvelle tentative locale
            else texte reçu
                R-->>B: raw
                B->>B: extract_json : retirer les balises de code, sinon premier objet {…}
                B->>B: validate : type, required, enum, maxItems
                alt valide
                    B->>C: écrire {_v: 2, answer, usage}
                    B->>J: answer, attempt, usage
                    B-->>AG: answer
                else invalide
                    B->>J: raw tronqué, error
                    B->>B: prompt += Your previous answer was invalid (erreurs)
                end
            end
        end
        B->>B: failures++
        B-->>AG: None
    end
```

### 5.2 `OpenAICompat._raw` : disjoncteur, nouvelles tentatives HTTP, mode JSON

```mermaid
sequenceDiagram
    autonumber
    participant B as OpenAICompat._raw
    participant P as Fournisseur HTTP

    alt circuit ouvert
        B-->>B: LLMError circuit open
    end
    B->>B: acquérir un slot du sémaphore (max_concurrency)
    loop jusqu'à http_retries (3)
        B->>P: POST /chat/completions, response_format selon json_modes[0]
        alt 400 qui mentionne json ou response_format
            P-->>B: 400
            B->>B: json_schema, puis json_object, puis none, essai non compté
        else 401, 403 ou autre 4xx sauf 429
            P-->>B: erreur
            B-->>B: LLMError immédiate, sans nouvelle tentative
        else 429, 5xx ou réseau
            P-->>B: erreur
            alt dernier essai
                B->>B: _failure : ouvrir le circuit après breaker_failures (3)
                B-->>B: LLMError
            else
                B->>B: attendre Retry-After, ou 0,5 x 2^n plafonné à 30 s, plus une gigue
            end
        else 200
            P-->>B: choices, usage
            B->>B: _success : fermer le circuit
            alt contenu vide
                B-->>B: LLMError empty answer
            else
                B-->>B: contenu
            end
        end
    end
```

### 5.3 `Fallback.complete_json` : passage au backend suivant

```mermaid
sequenceDiagram
    autonumber
    participant AG as Agent
    participant F as Fallback
    participant A as Backend actif
    participant N as Backend suivant

    AG->>F: complete_json(...)
    loop
        F->>A: complete_json(...)
        alt réponse
            A-->>F: dict
            F->>F: retenir la source : le modèle qui a répondu
            F-->>AG: dict
        else None
            A-->>F: None
            alt erreur dure (quota, 429, auth, connexion, circuit ouvert, HTTP 5xx) ou 3 erreurs de suite
                alt il reste un backend
                    F->>N: check()
                    alt utilisable
                        F->>F: switches.append(from, to, reason, time), puis i = j
                        Note over F,N: l'appel en cours est rejoué sur N
                    else inutilisable
                        F->>F: essayer le suivant, ou abandonner
                        F-->>AG: None
                    end
                else fin de la chaîne
                    F-->>AG: None
                end
            else JSON invalide seulement
                F-->>AG: None, sans changer de backend
            end
        end
    end
```

### 5.4 États du disjoncteur

```mermaid
stateDiagram-v2
    [*] --> Ferme
    Ferme --> Ferme : succès, _fails = 0
    Ferme --> Ferme : échec, _fails < breaker_failures
    Ferme --> Ouvert : échec, _fails >= breaker_failures
    Ouvert --> SemiOuvert : breaker_cooldown_s écoulé (60 s)
    Ouvert --> Ouvert : appel refusé, LLMError circuit open
    SemiOuvert --> Ferme : succès
    SemiOuvert --> Ouvert : un seul échec
```

## 6. Scénarios problématiques

| Scénario | Déclencheur | Comportement | Trace | Remarque |
| --- | --- | --- | --- | --- |
| Backend injoignable au démarrage | `check()` échoue | `Fallback.check` prend le premier backend qui marche ; si aucun ne marche, `main()` passe en « outils seuls » | console, `meta.engine` | étape 02 |
| `claude` absent | exécutable introuvable | `check()` renvoie une erreur | idem | — |
| Délai dépassé du CLI Claude | `TimeoutExpired` | `LLMError("timed out")` | `prompts.jsonl.error` | `[claude].timeout` = 300 s |
| `--json-schema` refusé | ancienne version du CLI, ou `claude.cmd` sous Windows | nouvel essai sans schéma ; sous `claude.cmd`, le prompt système passe par un fichier | — | — |
| Modèle Ollama non installé | `/api/tags` | `check()` renvoie une erreur | console | — |
| `think` non pris en charge | ancien modèle Ollama | nouvel essai sans le champ | — | — |
| Clé refusée | 401 ou 403 | aucune nouvelle tentative ; erreur dure, donc passage au backend suivant | `meta.switch` | — |
| Limite de débit | 429 | nouvelles tentatives avec `Retry-After` ; ensuite le disjoncteur s'ouvre, puis passage au backend suivant | `meta.switch` | — |
| Mode JSON non pris en charge | 400 « response_format » | dégradation `json_schema`, puis `json_object`, puis `none` | — | — |
| Réponse vide | `finish_reason` à `length` | `LLMError` | `error` | augmenter `max_tokens` |
| JSON invalide répété | petit modèle | 3 essais au total, puis `None` | `attempt`, `error` | le `Fallback` ne change **pas** de backend pour cette raison |
| Cache corrompu | fichier tronqué | ignoré, l'appel est refait | — | — |
| **Mélange de modèles dans un rapport** | `Fallback` actif | chaque constat nomme son modèle ; une note figure en tête du rapport | `meta.switch` | rapports finaux : `--fallback none`, car un repli silencieux sur qwen ferait perdre 12 défauts sur audit-finale |
| Tous les circuits ouverts | quota global | `available()` vaut faux ; les auditeurs attendent 180 s puis s'arrêtent | `COVERAGE.stopped` | étape 05 |
| Appels concurrents | `workers` > 1 | sémaphore par fournisseur ; journal protégé par un verrou | — | — |

## 7. Lots de PLAN.md concernés

- **V1** : `trusted_verifiers`, qui distingue un backend fiable (`claude`) d'un backend faible pour le second avis.
- **D3, D4** : les schémas des auditeurs deviennent des listes fermées (identifiants de règle, `ref`).
- **H** : comparer Opus, qwen et le mode sans IA, avec `meta.llm` et l'empreinte.

## 8. Écart avec la cible « détection seule »

| Aujourd'hui | Cible |
| --- | --- |
| `SYSTEM_FIX`, `FIX_SCHEMA` et `fix_user` ([`audit/prompts.py:236-256`](../../audit/prompts.py#L236)) sont appelés par `add_fixes` (tâches `fixer/…`) | plus aucun appel. `prompts.jsonl` ne contient que des tâches `explorer/`, `auditor/`, `auditor+context/`, `wide-angle/` et `verifier/` |
| `audit_schema` exige `fix` | `fix` retiré du schéma (voir l'[étape 05](../etapes/05-auditeurs.md#9-écart-avec-la-cible-détection-seule)) |
