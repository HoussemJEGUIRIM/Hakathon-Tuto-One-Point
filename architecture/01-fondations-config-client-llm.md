# Étape 01 — Fondations : modèles, configuration, client LLM

## But

Poser les briques communes à toutes les étapes :

1. les **modèles de données** partagés (`Finding`, `Axis`, `Severity`…) ;
2. la **configuration** (fichier TOML + variables d'environnement, sans secret dans le dépôt) ;
3. un **client LLM async** compatible OpenAI, avec concurrence bornée, retries et circuit breaker ;
4. un **pool de providers** rangés par priorité (Gemini, proxy VPS, Ollama local) avec vérification au démarrage et bascule automatique.

Fin d'étape : `python -m auditor ping` affiche pour chaque provider sa priorité, son statut, sa latence, son modèle et le détail d'une erreur, puis le ou les providers actifs.

## Fichiers

```text
auditor/models.py
auditor/config.py         # Settings, ProviderConfig, HealthMode, parse_dotenv, load_environment
auditor/llm/client.py     # LLMClient (Protocol), OpenAICompatClient, RetryPolicy, LLMResponse, HealthStatus, erreurs
auditor/llm/circuit.py    # CircuitBreaker, CircuitState
auditor/llm/pool.py       # ProviderPool, ProviderSlot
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
        +rank int
        +parse(value) Severity$
    }
    class Source {
        <<enumeration>>
        STATIC
        LLM
        EXTERNAL
    }
    class Location {
        <<frozen>>
        +str file
        +int|None line
        +int|None end_line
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
        +id str
        +key() tuple
    }
    Finding --> Axis
    Finding --> Severity
    Finding --> Source
    Finding --> Location
```

- `id` : champ calculé (`computed_field`), hash stable `sha1(axis|rule_id|file|line)[:8]` préfixé par `Axis.prefix` (`A11Y`, `SEC`, `GREEN`), par exemple `SEC-3f2a91c0`. Il sert de référence dans le rapport et pour la reprise.
- `Location.line` vaut `None` pour un constat au niveau du fichier (dépendance, dossier commité…). `end_line` exige `line` et doit être ≥ `line`.
- `Severity.parse` normalise une gravité libre, française ou anglaise (`critique`, `high`, `moyenne`, `low`…) ; une valeur inconnue donne `MINOR`. `Severity.rank` (3, 2, 1) sert aux tris.
- `confidence` va de 0 à 1. Constantes des détecteurs : 0.9 (sûr), 0.7 (probable), 0.6 (possible), 0.45 (indice) ; LLM vérifié 0.6.
- Tous les modèles sont des `pydantic.BaseModel` : sérialisables en JSONL et picklables pour les processus.

## Configuration (`config.py`)

`auditor.toml` (commité, **sans secret**) — extrait :

```toml
[run]
axes = ["accessibility", "security", "green_it"]
max_llm_calls = 400
# deadline = "16:30"        # heure locale, optionnel
report_every_s = 300

# Ordre de bascule : gemini (0) → proxy VPS (5) → Ollama local (10).
[[providers]]
name = "gemini"
base_url = "https://generativelanguage.googleapis.com/v1beta/openai"   # URL publique
api_key_env = "GEMINI_API_KEY"                                         # seule la clé est secrète
model = "gemini-3.6-flash"
priority = 0
max_concurrency = 2             # quota par minute de l'offre gratuite
request_timeout_s = 120
health_mode = "models"

[providers.extra_body]
reasoning_effort = "minimal"    # la réflexion ne doit pas consommer les max_tokens

[[providers]]
name = "proxy"
base_url_env = "AUDITOR_PROXY_URL"       # l'URL reste hors du dépôt
api_key_env = "AUDITOR_PROXY_API_KEY"
model = "qwen3.5:4b"
priority = 5
max_concurrency = 1                      # mesuré avec `auditor bench`
request_timeout_s = 600
health_mode = "models"

[providers.extra_body]
reasoning_effort = "none"

[[providers]]
name = "ollama"
base_url = "http://127.0.0.1:11434/v1"
model = "qwen3.5:4b"
priority = 10
max_concurrency = 1
request_timeout_s = 900                  # 1re réponse > 5 min possible sans GPU
health_mode = "models"
```

`.env.example` (commité) liste les variables attendues (`GEMINI_API_KEY`, `AUDITOR_PROXY_URL`, `AUDITOR_PROXY_API_KEY`). `.env` (ignoré par git) contient les vraies valeurs. Les variables déjà présentes dans l'environnement du processus sont prioritaires sur `.env`.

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
        +str base_url_env
        +SecretStr api_key
        +str api_key_env
        +str model
        +int priority
        +int max_concurrency
        +float request_timeout_s
        +HealthMode health_mode
        +dict extra_body
        +is_resolved bool
        +resolve_env(environ) ProviderConfig
    }
    class HealthMode {
        <<enumeration>>
        MODELS
        CHAT
    }
    Settings "1" *-- "1..*" ProviderConfig
    ProviderConfig --> HealthMode
```

Chargement en deux temps :

1. `Settings.load(path)` lit le TOML avec `tomllib` et le valide. Il **refuse** un champ `api_key` écrit dans le fichier (*« ne mets pas la clé dans auditor.toml, utilise api_key_env et le fichier .env »*), un nom de provider en double, une échéance qui n'est pas au format `HH:MM`, et un provider qui donne à la fois (ou aucun de) `base_url` et `base_url_env`.
2. `load_environment(".env")` fusionne `.env` (lu par `parse_dotenv` : commentaires, guillemets, préfixe `export`) et `os.environ`. `ProviderConfig.resolve_env(environ)` remplace alors `base_url_env` et `api_key_env` par leurs valeurs (clé stockée en `SecretStr`) et vérifie que l'URL commence par `http://` ou `https://`.

S'il manque une variable, `ConfigError` nomme **la variable, jamais sa valeur**. Les erreurs pydantic sont reformatées sans les valeurs d'entrée (`include_input=False`), qui pourraient être secrètes.

`health_mode` choisit la vérification de santé : `models` fait `GET /models` puis une complétion d'un token ; `chat` (défaut) ne fait que la complétion en POST, pour un proxy qui ne relaie pas les GET.

## Client LLM (`llm/`)

```mermaid
classDiagram
    class LLMClient {
        <<interface>>
        +str name
        +complete(messages, json_mode, max_tokens, temperature) LLMResponse
        +health(timeout) HealthStatus
        +aclose()
    }
    class OpenAICompatClient {
        +ProviderConfig cfg
        -httpx.AsyncClient _http
        -asyncio.Semaphore _slots
        -RetryPolicy _retry
        +complete(messages, json_mode, max_tokens, temperature) LLMResponse
        +health(timeout) HealthStatus
        +aclose()
    }
    class RetryPolicy {
        <<frozen dataclass>>
        +int max_attempts = 3
        +float base_delay_s = 2
        +float max_delay_s = 30
        +int max_timeout_retries = 1
        +float jitter = 0.25
        +delay(attempt) float
        +is_retryable(error) bool$
    }
    class CircuitBreaker {
        +int failure_threshold = 3
        +float cooldown_s = 60
        +state CircuitState
        +allow() bool
        +record_success()
        +record_failure()
        +trip()
        +remaining_cooldown() float
    }
    class ProviderPool {
        +list~ProviderSlot~ slots
        +list~str~ config_errors
        +from_settings(settings, environ) ProviderPool$
        +startup_check(timeout) list~HealthStatus~
        +available() list~ProviderSlot~
        +active() list~ProviderSlot~
        +get(name) ProviderSlot
        +aclose()
    }
    class ProviderSlot {
        +ProviderConfig config
        +LLMClient client
        +CircuitBreaker breaker
        +name str
        +priority int
        +max_concurrency int
    }
    class LLMResponse {
        +str content
        +str provider
        +str model
        +float latency_s
        +int prompt_tokens
        +int completion_tokens
    }
    class HealthStatus {
        +str provider
        +bool ok
        +str model
        +float latency_s
        +str detail
    }
    class LLMError {
        +str message
        +str provider
        +int status_code
    }
    class LLMAuthError
    class LLMUnavailableError {
        +float retry_after_s
    }
    class LLMTimeoutError
    class LLMBadRequestError

    LLMClient <|.. OpenAICompatClient
    OpenAICompatClient --> RetryPolicy
    OpenAICompatClient ..> LLMResponse
    OpenAICompatClient ..> HealthStatus
    ProviderPool *-- ProviderSlot
    ProviderSlot --> LLMClient
    ProviderSlot --> CircuitBreaker
    LLMError <|-- LLMAuthError
    LLMError <|-- LLMUnavailableError
    LLMError <|-- LLMTimeoutError
    LLMError <|-- LLMBadRequestError
```

### Contrats

```python
class LLMClient(Protocol):
    name: str
    async def complete(self, messages: list[dict], *, json_mode: bool = False,
                       max_tokens: int | None = None, temperature: float = 0.1) -> LLMResponse: ...
    async def health(self, timeout: float | None = None) -> HealthStatus: ...  # ne lève jamais
    async def aclose(self) -> None: ...
```

### Comportement de `OpenAICompatClient`

- Le constructeur refuse une configuration non résolue (`ValueError` : appeler `resolve_env()` d'abord).
- `POST {base_url}/chat/completions` avec `model`, `messages`, `temperature`, `max_tokens`, `response_format={"type": "json_object"}` si `json_mode`. `extra_body` est fusionné **sous** ces champs : il ne peut pas les écraser.
- En-tête `Authorization: Bearer <api_key>` seulement si une clé est configurée.
- `httpx.Timeout(connect=10, read=request_timeout_s, write=30, pool=None)` et `httpx.Limits(max_connections=max_concurrency)`.
- **Concurrence** : chaque requête tient un slot du `Semaphore(max_concurrency)` pendant l'appel (`async with`). C'est la seule limite par provider, et toutes les étapes la partagent.
- **Retries** (`RetryPolicy`, 3 tentatives, backoff exponentiel 2 s → 30 s + jitter de 25 %) :
  - on réessaie sur erreurs de connexion, `429`, `5xx` (`LLMUnavailableError`) ; un en-tête `Retry-After` numérique remplace le backoff calculé (plafonné à 30 s) ;
  - un timeout de lecture (`LLMTimeoutError`) n'est réessayé qu'**une fois** (`max_timeout_retries`), car un appel de 10 min sur CPU coûte cher ;
  - pas de retry sur `401/403` (`LLMAuthError` : *« clé API refusée (HTTP 403) — vérifie la variable AUDITOR_PROXY_API_KEY »*) ni sur les autres `4xx` (`LLMBadRequestError`). Un `404` rappelle de vérifier `base_url` (`…/v1` ou `…/openai`) et le nom du modèle ; un `405` suggère `health_mode = "chat"`.
- Une réponse vide (`content` blanc) est journalisée en avertissement : `max_tokens` trop bas ou réflexion trop longue (d'où `reasoning_effort` dans `extra_body`).
- **Annulation** : si la tâche est annulée (échéance, Ctrl+C), la requête httpx est abandonnée et le slot est rendu (`async with`).

### Circuit breaker

```mermaid
stateDiagram-v2
    [*] --> CLOSED
    CLOSED --> OPEN: 3 échecs consécutifs
    CLOSED --> OPEN: trip() (clé refusée, KO au démarrage)
    OPEN --> HALF_OPEN: cooldown 60 s écoulé
    HALF_OPEN --> CLOSED: appel test réussi
    HALF_OPEN --> OPEN: appel test échoué
    CLOSED --> CLOSED: succès (remise à zéro)
```

- En `HALF_OPEN`, `allow()` n'autorise **qu'un** appel de test à la fois.
- `trip()` ouvre le circuit immédiatement : utilisé par `startup_check` pour un provider KO et par les workers sur `LLMAuthError`.
- Le breaker est mono-thread (une seule boucle asyncio) : pas de verrou. L'horloge est injectable pour les tests.

### Bascule par priorité (`ProviderPool`)

- `from_settings` résout chaque provider ; un provider mal configuré (variable absente, URL invalide) est **ignoré** et son message est ajouté à `config_errors`. Un `GEMINI_API_KEY` vide fait donc simplement passer la main au proxy.
- `available()` : providers dont le circuit n'est pas ouvert.
- `active()` : parmi eux, ceux du **meilleur niveau de priorité** (plus petit nombre). Ollama (10) ne travaille que si Gemini (0) et le proxy (5) sont tous écartés.

Quand le réseau tombe, le breaker de Gemini s'ouvre, `active()` renvoie le proxy, puis Ollama : les workers de ces niveaux (étape 04), qui dormaient, prennent la file. **La bascule se fait toute seule**, et le retour au niveau préféré aussi après le cooldown.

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
    alt circuit ouvert (ou test déjà en cours)
        CB-->>Wk: False
        Wk->>Wk: remet le WorkItem en file sans compter de tentative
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
                C->>C: sleep(Retry-After ou backoff + jitter)
            else 401 ou 403
                API-->>C: refus
                C-->>Wk: LLMAuthError
                Wk->>CB: trip()
            else autre 4xx
                API-->>C: refus
                C-->>Wk: LLMBadRequestError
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
    participant G as Client gemini
    participant Px as Client proxy
    participant Ol as Client ollama

    U->>CLI: python -m auditor ping [--timeout 120]
    CLI->>CLI: Settings.load + load_environment
    CLI->>Pool: from_settings (providers sans variable ignorés)
    CLI->>Pool: startup_check(timeout)
    par en parallèle (asyncio.gather)
        Pool->>G: health()
    and
        Pool->>Px: health()
    and
        Pool->>Ol: health()
    end
    G-->>Pool: HealthStatus
    Px-->>Pool: HealthStatus
    Ol-->>Pool: HealthStatus
    Pool->>Pool: record_success() ou trip() par provider
    Pool-->>CLI: statuts
    CLI-->>U: tableau Provider, Priorité, Statut, Latence, Modèle, Détail + provider actif
```

`health()` fait, selon `health_mode`, un `GET /models` puis une complétion d'un token (mode `models`), ou seulement la complétion (mode `chat`), **sans retry**. Elle vérifie ainsi l'authentification et que le modèle est chargé, et ne lève jamais : l'erreur est dans `HealthStatus.detail`.

Code de sortie de `ping` : 0 si au moins un provider répond, 1 sinon, 2 si la configuration est invalide.

## Tests

- `tests/test_client.py` — `httpx.MockTransport` (sans réseau) : réponse 200, 429 puis 200 (retry, `Retry-After`), 403 (`LLMAuthError`, pas de retry), 404/405 (`LLMBadRequestError`), timeout réessayé une seule fois.
- `tests/test_circuit.py` — transitions avec une horloge injectable, un seul appel de test en demi-ouvert.
- `tests/test_pool.py` — priorités, `active()`, provider ignoré faute de variable, `startup_check`.
- `tests/test_config.py` — variable d'environnement manquante, clé écrite dans le TOML, `.env` : le message d'erreur ne contient jamais de secret.
- Manuel : `python -m auditor ping`, avec et sans Wi-Fi.

## Critère de fin

- [x] `ping` affiche chaque provider avec sa priorité, et le provider actif.
- [x] Une `403` donne un message qui nomme la variable de la clé à vérifier.
- [x] Aucun secret dans `git grep` ni dans `auditor.toml`.
