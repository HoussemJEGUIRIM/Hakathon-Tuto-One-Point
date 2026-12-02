# Étape 01 — Fondations : modèles, configuration, client LLM

## But

Poser les briques communes à toutes les étapes :

1. les **modèles de données** partagés (`Finding`, `Axis`, `Severity`…) ;
2. la **configuration** (fichier TOML + variables d'environnement, sans secret dans le dépôt) ;
3. un **client LLM async** compatible OpenAI, avec concurrence bornée, retries et circuit breaker ;
4. un **pool de providers** (proxy distant + Ollama local) avec vérification au démarrage.

Fin d'étape : `python -m auditor ping` indique pour chaque provider s'il répond, sa latence et l'IP publique vue depuis la machine.

## Fichiers

```text
auditor/models.py
auditor/config.py
auditor/llm/client.py     # LLMClient (Protocol), OpenAICompatClient, LLMResponse, erreurs
auditor/llm/circuit.py    # CircuitBreaker
auditor/llm/pool.py       # ProviderPool
auditor/cli.py            # sous-commande ping
auditor.toml
.env.example
```

## Modèles partagés (`models.py`)

```mermaid
classDiagram
    class Axis {
        <<enumeration>>
        ACCESSIBILITY
        SECURITY
        GREEN_IT
    }
    class Severity {
        <<enumeration>>
        CRITICAL
        MAJOR
        MINOR
        +rank() int
    }
    class Source {
        <<enumeration>>
        STATIC
        LLM
        EXTERNAL
    }
    class Location {
        +str file
        +int line
        +int end_line
    }
    class Finding {
        +str id
        +Axis axis
        +str rule_id
        +str title
        +Severity severity
        +Location location
        +str evidence
        +str recommendation
        +set~Source~ sources
        +float confidence
        +list~Location~ occurrences
        +key() tuple
    }
    Finding --> Axis
    Finding --> Severity
    Finding --> Source
    Finding --> Location
```

- `id` : hash stable `sha1(axis|rule_id|file|line)[:8]`, préfixé par l'axe (`SEC-3f2a91c0`). Il sert de référence dans le rapport et pour la reprise.
- `confidence` va de 0 à 1. Statique fiable ≈ 0.9, indice statique ≈ 0.4, LLM seul ≈ 0.6.
- Tous les modèles sont des `pydantic.BaseModel` : sérialisables en JSONL et picklables pour les processus.

## Configuration (`config.py`)

`auditor.toml` (commité, **sans secret**) :

```toml
[run]
axes = ["accessibility", "security", "green_it"]
max_llm_calls = 400
deadline = "16:30"          # heure locale, optionnel
report_every_s = 300

[[providers]]
name = "proxy"
base_url_env = "AUDITOR_PROXY_URL"       # l'URL reste hors du dépôt
api_key_env = "AUDITOR_PROXY_API_KEY"
model = "qwen3.5:4b"
max_concurrency = 4                      # à calibrer avec `auditor bench`
request_timeout_s = 600

[[providers]]
name = "ollama"
base_url = "http://127.0.0.1:11434/v1"
model = "qwen3.5:4b"
max_concurrency = 1
request_timeout_s = 900                  # 1re réponse > 5 min possible sans GPU

[providers.extra_body]
reasoning_effort = "none"
```

`.env.example` (commité) liste les variables attendues. `.env` (ignoré par git) contient les vraies valeurs.

```mermaid
classDiagram
    class Settings {
        +list~Axis~ axes
        +int max_llm_calls
        +time deadline
        +int report_every_s
        +list~ProviderConfig~ providers
        +load(path) Settings$
    }
    class ProviderConfig {
        +str name
        +str base_url
        +str api_key
        +str model
        +int max_concurrency
        +float request_timeout_s
        +dict extra_body
        +resolve_env() ProviderConfig
    }
    Settings "1" *-- "1..*" ProviderConfig
```

`Settings.load` lit le TOML avec `tomllib`, puis remplace `*_env` par la valeur de la variable d'environnement. S'il manque une variable obligatoire, il lève une erreur claire **qui n'affiche jamais la valeur**.

## Client LLM (`llm/`)

```mermaid
classDiagram
    class LLMClient {
        <<interface>>
        +str name
        +complete(messages, json_mode, max_tokens) LLMResponse
        +health() HealthStatus
        +aclose()
    }
    class OpenAICompatClient {
        -ProviderConfig cfg
        -httpx.AsyncClient http
        -asyncio.Semaphore slots
        -RetryPolicy retry
        +complete(messages, json_mode, max_tokens) LLMResponse
        +health() HealthStatus
        +aclose()
    }
    class RetryPolicy {
        +int max_attempts
        +float base_delay_s
        +float max_delay_s
        +delay(attempt) float
        +is_retryable(error) bool
    }
    class CircuitBreaker {
        +int failure_threshold
        +float cooldown_s
        -State state
        -int failures
        -float opened_at
        +allow() bool
        +record_success()
        +record_failure()
    }
    class ProviderPool {
        +list~ProviderSlot~ slots
        +startup_check() list~HealthStatus~
        +healthy() list~ProviderSlot~
        +aclose()
    }
    class ProviderSlot {
        +LLMClient client
        +CircuitBreaker breaker
        +int max_concurrency
    }
    class LLMResponse {
        +str content
        +str provider
        +str model
        +float latency_s
        +int prompt_tokens
        +int completion_tokens
    }
    class LLMError
    class LLMAuthError
    class LLMUnavailableError
    class LLMTimeoutError

    LLMClient <|.. OpenAICompatClient
    OpenAICompatClient --> RetryPolicy
    OpenAICompatClient ..> LLMResponse
    ProviderPool *-- ProviderSlot
    ProviderSlot --> LLMClient
    ProviderSlot --> CircuitBreaker
    LLMError <|-- LLMAuthError
    LLMError <|-- LLMUnavailableError
    LLMError <|-- LLMTimeoutError
```

### Contrats

```python
class LLMClient(Protocol):
    name: str
    async def complete(self, messages: list[dict], *, json_mode: bool = False,
                       max_tokens: int | None = None, temperature: float = 0.1) -> LLMResponse: ...
    async def health(self) -> HealthStatus: ...
    async def aclose(self) -> None: ...
```

### Comportement de `OpenAICompatClient`

- `POST {base_url}/chat/completions` avec `model`, `messages`, `temperature`, `max_tokens`, `response_format={"type": "json_object"}` si `json_mode`, et `extra_body` fusionné.
- En-tête `Authorization: Bearer <api_key>` seulement si une clé est configurée.
- `httpx.Timeout(connect=10, read=request_timeout_s, write=30, pool=None)` et `httpx.Limits(max_connections=max_concurrency)`.
- **Concurrence** : chaque `complete` tient un slot du `Semaphore(max_concurrency)` pendant l'appel. C'est la seule limite par provider, et toutes les étapes la partagent.
- **Retries** (`RetryPolicy`, 3 tentatives, backoff exponentiel 2 s → 30 s + jitter) :
  - on réessaie sur erreurs de connexion, `429`, `5xx` ;
  - un timeout de lecture n'est réessayé qu'**une fois** (un appel de 10 min sur CPU coûte cher) ;
  - pas de retry sur `401/403`, qui lèvent `LLMAuthError` avec un message explicite : *« 403 : clé invalide ou IP non autorisée — vérifie la liste d'IP du proxy »*.
- **Annulation** : si la tâche est annulée (échéance), la requête httpx est abandonnée proprement et le slot est rendu (`async with`).

### Circuit breaker

```mermaid
stateDiagram-v2
    [*] --> CLOSED
    CLOSED --> OPEN: 3 échecs consécutifs
    OPEN --> HALF_OPEN: cooldown 60 s écoulé
    HALF_OPEN --> CLOSED: appel test réussi
    HALF_OPEN --> OPEN: appel test échoué
    CLOSED --> CLOSED: succès (remise à zéro)
```

Quand le Wi-Fi tombe, le breaker du proxy s'ouvre. Ses workers (étape 04) remettent leur tâche en file, et les workers Ollama la prennent : **la bascule se fait toute seule**, sans logique spéciale.

## Séquences

### Appel LLM avec retry et circuit breaker

```mermaid
sequenceDiagram
    participant Wk as Worker
    participant CB as CircuitBreaker
    participant C as OpenAICompatClient
    participant Sem as Semaphore
    participant API as API compatible OpenAI

    Wk->>CB: allow()
    alt circuit ouvert
        CB-->>Wk: False
        Wk->>Wk: remet le WorkItem en file
    else circuit fermé ou demi-ouvert
        CB-->>Wk: True
        Wk->>C: complete(messages, json_mode=True)
        C->>Sem: acquire
        loop jusqu'à max_attempts
            C->>API: POST /chat/completions
            alt 200
                API-->>C: choices[0].message.content
            else 429, 5xx ou erreur réseau
                API-->>C: erreur
                C->>C: sleep(backoff + jitter)
            else 401 ou 403
                API-->>C: refus
                C-->>Wk: LLMAuthError
            end
        end
        C->>Sem: release
        C-->>Wk: LLMResponse
        Wk->>CB: record_success() ou record_failure()
    end
```

### Vérification au démarrage (`ping`)

```mermaid
sequenceDiagram
    actor U as Utilisateur
    participant CLI
    participant Pool as ProviderPool
    participant Px as Client proxy
    participant Ol as Client Ollama
    participant IP as Service IP publique

    U->>CLI: python -m auditor ping
    CLI->>Pool: startup_check()
    par en parallèle (asyncio.gather)
        Pool->>Px: health() via GET /models + mini complete
    and
        Pool->>Ol: health()
    and
        CLI->>IP: GET IP publique
    end
    Px-->>Pool: HealthStatus ok, latence
    Ol-->>Pool: HealthStatus ok, latence
    Pool-->>CLI: statuts
    CLI-->>U: tableau provider, statut, latence, IP publique
```

`health()` fait d'abord un `GET /models`, puis une complétion de 1 token, pour vérifier aussi l'authentification et que le modèle est chargé.

## Tests

- `httpx.MockTransport` (sans réseau ni dépendance de plus) : réponse 200, 429 puis 200 (retry), 403 (`LLMAuthError`, pas de retry), timeout.
- `CircuitBreaker` : transitions avec une horloge injectable (`clock: Callable[[], float]`).
- `Settings.load` : variable d'environnement manquante, puis vérifier que le message d'erreur ne contient pas de secret.
- Manuel : `python -m auditor ping`, avec et sans Wi-Fi.

## Critère de fin

- [ ] `ping` affiche les deux providers et l'IP publique.
- [ ] Une `403` donne un message qui parle de la liste d'IP.
- [ ] Aucun secret dans `git grep` ni dans `auditor.toml`.
