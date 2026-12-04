# Étape 09 — Journalisation et qualité

## But

Pouvoir **comprendre après coup** ce qui s'est passé pendant un audit de plusieurs heures (provider écarté, réessais, réponse brute du modèle, détecteur en échec), sans jamais écrire un secret sur disque ; et garder le code vérifiable à chaque push.

Fin d'étape : `python -m auditor -vv scan <repo>` affiche le détail dans la console, et `logs/auditor.log` contient tout au niveau debug, secrets masqués.

## Fichiers

```text
auditor/logs.py                  # setup_logging, SecretMaskingFormatter
auditor/cli.py                   # options --log-level, -v/-vv, --log-file, --no-log-file
.github/workflows/ci.yaml        # ruff, pip-audit, pytest (Ubuntu 3.11/3.13, Windows 3.13)
.github/workflows/docs.yaml      # construction et publication de la doc Sphinx (étape 10)
pyproject.toml                   # [tool.ruff] : règles E, F, W, I, UP, B, D (docstrings Google)
```

## Journalisation (`logs.py`)

```mermaid
classDiagram
    class SecretMaskingFormatter {
        +format(record) str
    }
    class logging_Formatter {
        <<stdlib>>
    }
    logging_Formatter <|-- SecretMaskingFormatter
    class setup_logging {
        <<function>>
        +level = "warning"
        +log_file = logs/auditor.log
        +file_level = "debug"
        +stream = sys.stderr
        → Path|None
    }
    setup_logging ..> SecretMaskingFormatter
```

- Chaque module déclare `logger = logging.getLogger(__name__)` : tous les loggers sont sous `auditor`.
- `setup_logging(level, log_file, file_level="debug", stream=None)` configure **deux** handlers sur le logger `auditor` :
  - la console (`sys.stderr`, pour que la sortie des commandes reste propre) au niveau demandé ;
  - un `RotatingFileHandler` (5 Mo × 3, UTF-8) au niveau `debug`, si le fichier peut être ouvert (sinon un avertissement, et l'audit continue).
- Rappeler `setup_logging` remplace la configuration précédente (handlers marqués `_auditor_handler`), sans doubler les lignes.
- Les loggers bavards `httpx`, `httpcore` et `asyncio` sont limités à `WARNING` : au niveau debug, `httpcore` décrirait chaque en-tête de requête, clé comprise.
- Le format du fichier ajoute la milliseconde et le **nom de la tâche asyncio** (`[llm-gemini-0]`, `[aggregator]`, `[report-ticker]`…), pour suivre un worker précis.

| Option CLI (avant la sous-commande) | Console | Fichier |
|---|---|---|
| *(aucune)* | `warning` | `debug` dans `logs/auditor.log` |
| `-v` | `info` (étapes du pipeline, un résumé par morceau LLM) | `debug` |
| `-vv` ou `--log-level debug` | `debug` (chaque requête HTTP, réponse brute du modèle) | `debug` |
| `--log-file chemin` / `--no-log-file` | inchangé | autre chemin / aucun fichier |

### Masquage des secrets

`SecretMaskingFormatter.format` formate l'enregistrement **complet** (message, arguments, trace d'exception) puis applique `mask_secrets` (étape 03) au texte final. Un secret qui apparaîtrait dans un message d'erreur httpx ou dans une trace est donc masqué. En plus :

- la clé API est stockée en `SecretStr` et n'est jamais passée à un logger ;
- `load_environment` ne journalise que les **noms** des variables lues dans `.env` ;
- `logs/` est dans `.gitignore`.

### Ce qui est journalisé, par niveau

| Niveau | Exemples |
|---|---|
| `debug` | requête et code HTTP, taille du prompt, réponse brute du modèle (tronquée à 2000 caractères), fichier lu, constats par fichier, constat LLM rejeté et pourquoi |
| `info` | configuration chargée, providers actifs, workers lancés, fin de l'analyse statique, rapport écrit, constats par morceau LLM |
| `warning` | réessai HTTP, circuit ouvert, réponse vide ou non JSON, provider ignoré, échéance atteinte, rapport partiel |
| `error` | aucun provider disponible, détecteur en échec, item LLM abandonné, clé refusée |

## Qualité : CI GitHub Actions

`ci.yaml` tourne à chaque push (toutes les branches), sur les pull requests, chaque lundi à 6 h (nouvelles vulnérabilités publiées même si le code ne change pas) et à la demande.

| Job | Commande | Pourquoi |
|---|---|---|
| Ruff | `ruff check .` | Style, imports, bugs probables, **docstrings Google obligatoires** (règles `D`) |
| pip-audit | `pip-audit --skip-editable` | Dépendances vulnérables (le paquet local `auditor` est ignoré) |
| Tests | `pytest -q` sur Ubuntu (Python 3.11 et 3.13) et Windows (3.13) | Windows compte : la machine du jour J l'utilise, et l'étape 03 dépend des processus `spawn` |

Aucun test n'appelle le réseau : les providers sont simulés par `httpx.MockTransport` ou de faux `LLMClient`.

Les règles `D` de ruff garantissent que chaque module, classe et fonction publique a une docstring au format Google (`Args:`, `Returns:`, `Raises:`, `Attributes:`). C'est ce qui permet de générer la référence d'API Sphinx (étape 10) sans écrire de documentation à part.

## Tests

`tests/test_logs.py` : niveau console et fichier debug, `-v` sans fichier, secrets masqués dans les messages **et** les traces, reconfiguration sans lignes en double, niveau inconnu refusé, transitions du circuit breaker et réessais du client journalisés.

## Critère de fin

- [x] `-v` / `-vv` changent le niveau de la console, le fichier reste en debug.
- [x] Aucune clé en clair dans `logs/auditor.log`, même après une erreur HTTP.
- [ ] La CI passe sur Ubuntu et Windows (à vérifier sur chaque pull request).
