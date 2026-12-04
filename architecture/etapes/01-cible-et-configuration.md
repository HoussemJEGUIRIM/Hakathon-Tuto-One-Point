# Étape 01 : cible et configuration

[← Vue d'ensemble](../README.md) · Étape suivante : [02 Inventaire](02-inventaire.md)

## 1. Rôle

Cette étape lit la ligne de commande et `config.toml`, puis trouve le dépôt à auditer : un dossier local ou un clone d'une URL git. Elle prépare aussi les dossiers de sortie et le dictionnaire `meta` qui accompagne tout l'audit.

- **Agent IA :** non. L'étape est déterministe.

## 2. Entrées

| Donnée | Type | Source | Obligatoire |
| --- | --- | --- | --- |
| `target` | `str` : chemin local ou URL git | ligne de commande | oui |
| Options CLI | `--backend`, `--model`, `--fallback`, `--workers`, `--effort`, `--axes`, `--max-tasks`, `--budget`, `--deadline HH:MM`, `--report-every`, `--no-explorer`, `--no-verify`, `--no-fix`, `--out`, `--name`, `--config` | ligne de commande ([`audit/__main__.py:122-146`](../../audit/__main__.py#L122)) | non |
| `config.toml` | TOML : `backend`, `fallback`, `retries`, `[ollama]`, `[claude]`, `[providers.*]`, `[agents]`, `[tools]`, `[footprint]`, `[inventory]` | fichier, `--config` par défaut `ROOT/config.toml` | oui |
| `.env` | variables `KEY=VALUE` (clés des fournisseurs) | `ROOT/.env`, les variables déjà définies gagnent | non |
| `PRISME_RUNS_DIR` | variable d'environnement | environnement | non |

## 3. Sorties

| Donnée | Type | Consommateur | Fichier écrit |
| --- | --- | --- | --- |
| `cfg` | `dict` : configuration fusionnée, CLI au-dessus du fichier | toutes les étapes | aucun |
| `ag` | `dict` : `cfg["agents"]`, avec `deadline_ts` calculé | étapes 04 à 08 | aucun |
| `repo` | `Path` : racine du dépôt audité | étape 02 | clone dans `targets/<nom>/` si la cible est une URL |
| `out_dir` | `Path` : `<out>/<nom>` | étape 09 | aucun pour l'instant |
| `run_dir` | `Path` : `runs/<nom>/<horodatage>` | couche LLM (journal) | `prompts.jsonl`, créé au premier appel |
| `meta` | `dict` : `repo`, `date`, `commit`, `base_link`, `log`, `axes` | toutes les étapes, puis le rapport | `run.json` (étape 09) |
| `gpu` | `GpuSampler` démarré | étape 09 (empreinte) | aucun |

## 4. Code actuel

- `main()` : [`audit/__main__.py:120`](../../audit/__main__.py#L120)
- `load_config()` : [`audit/__main__.py:78`](../../audit/__main__.py#L78), avec repli `_mini_toml()` ([`:36`](../../audit/__main__.py#L36)) sous Python < 3.11
- `resolve_target()` : [`audit/__main__.py:94`](../../audit/__main__.py#L94)
- `github_base()` : [`audit/__main__.py:110`](../../audit/__main__.py#L110)
- `deadline_ts()` : [`audit/__main__.py:324`](../../audit/__main__.py#L324)
- `load_dotenv()` : [`audit/llm/__init__.py:426`](../../audit/llm/__init__.py#L426)

## 5. Diagramme de séquence

```mermaid
sequenceDiagram
    autonumber
    actor U as Utilisateur
    participant M as main()
    participant C as load_config
    participant E as load_dotenv
    participant T as resolve_target
    participant G as git
    participant FS as Système de fichiers

    U->>M: python -m audit cible [options]
    M->>C: config.toml
    alt Python >= 3.11
        C-->>M: tomllib.load
    else Python < 3.11
        C-->>M: _mini_toml (sous-ensemble TOML)
    end
    M->>E: ROOT/.env
    E-->>M: clés chargées (les variables existantes gagnent)
    M->>M: vérifier --backend dans backend_names(cfg)
    alt backend inconnu
        M-->>U: ap.error, arrêt
    end
    opt --deadline HH:MM
        M->>M: deadline_ts(HH:MM)
        alt format invalide ou heure passée
            M-->>U: sys.exit avec message
        end
    end
    M->>T: target
    alt target est une URL git
        alt targets/nom absent
            T->>G: git clone --depth 200
            alt échec du clone
                G-->>T: code != 0
                T-->>U: sys.exit("git clone failed.")
            end
        else targets/nom déjà présent
            T->>T: réutiliser le clone existant
        end
    else dossier local
        alt dossier absent
            T-->>U: sys.exit("Folder not found")
        end
    end
    T-->>M: repo: Path
    M->>FS: out_dir, run_dir
    M->>G: git rev-parse --short HEAD
    G-->>M: commit, ou "not a git repo"
    M->>M: meta = repo, date, commit, base_link, log, axes
    M->>M: GpuSampler().start()
```

## 6. Diagramme de classes

```mermaid
classDiagram
    class Config {
        +str backend
        +str fallback
        +int retries
        +dict ollama
        +dict claude
        +dict~str,Provider~ providers
        +AgentsConfig agents
        +dict tools
        +dict footprint
        +dict inventory
    }
    class AgentsConfig {
        +list~str~ axes
        +bool explorer
        +int explorer_steps
        +int chunk_lines
        +int max_chunks_per_file
        +bool context
        +bool context_requests
        +int max_tasks
        +float budget_minutes
        +int workers
        +str deadline
        +float deadline_ts
        +float deadline_reserve_minutes
        +float report_every_minutes
        +bool verify_with_llm
        +int verify_max
        +int fix_max
        +bool wide_angle
        +int wide_angle_max_chars
        +bool router
        +bool variants
        +int variants_max
        +list~str~ exclusions
    }
    class Provider {
        +str base_url
        +str api_key_env
        +str model
        +int max_concurrency
        +float timeout
        +int breaker_failures
        +float breaker_cooldown_s
    }
    class Meta {
        +str repo
        +str date
        +str commit
        +str base_link
        +str log
        +list~str~ axes
        +str engine
        +dict tools
        +dict coverage
        +dict threat_model
        +str partial
        +str step
    }
    class GpuSampler {
        +start() GpuSampler
        +stop()
        +bool available
        +wh() float
    }
    Config *-- AgentsConfig
    Config *-- Provider
    Meta ..> Config : construit à partir de
```

`Config`, `AgentsConfig`, `Provider` et `Meta` sont des `dict` dans le code. Le diagramme les montre comme des classes pour en lister les clés.

## 7. Scénarios problématiques

| Scénario | Déclencheur | Comportement | Sortie ou trace | Lot qui l'améliore |
| --- | --- | --- | --- | --- |
| Échec du clone | URL invalide, dépôt privé, pas de réseau | `sys.exit("git clone failed.")`, sans nouvelle tentative | aucun rapport, message dans la console | aucun : comportement voulu, on ne produit pas un rapport vide |
| Clone périmé réutilisé | `targets/<nom>` existe déjà | le clone existant sert sans `git pull` | `meta.commit` donne le commit réellement audité | aucun : le commit dans le rapport suffit à le repérer |
| Dossier absent | chemin local faux | `sys.exit("Folder not found: …")` | message dans la console | aucun |
| `--deadline` invalide | format différent de `HH:MM` | `sys.exit` | message dans la console | aucun |
| `--deadline` déjà passée | heure antérieure à maintenant | `sys.exit` | message dans la console | aucun |
| Backend inconnu | `--backend xyz` | refusé par `ap.error` : le nom n'est pas dans `backend_names(cfg)` ([`audit/__main__.py:151`](../../audit/__main__.py#L151)) | message dans la console, code 2 | aucun |
| Axe inconnu | `--axes securite` (faute de frappe) | **non validé** : l'axe est ignoré par les règles, mais `AXIS_LABEL[axe]` lève `KeyError` à l'étape 05 | arrêt avec trace Python après le rapport `tools` | à ajouter : valider `--axes` contre `findings.AXES` |
| Python < 3.11 | `tomllib` absent | `_mini_toml` lit un sous-ensemble du TOML | aucune ; une syntaxe TOML avancée peut être mal lue | aucun |
| Clé de fournisseur absente | variable `api_key_env` vide | l'étape passe ; l'échec se voit à `llm.check()` (étape 02 bis) | voir [couche LLM](../transverse/couche-llm.md) | aucun |
| Pas un dépôt git | dossier sans `.git` | `commit = "not a git repo"`, pas de `base_link` | les liens du rapport sont relatifs | aucun |

## 8. Lots de PLAN.md concernés

- **V2** : la clé `exclusions` de `[agents]` change (`"rate limit"` devient `"missing rate limit"`).
- **V1** : nouvelle clé `trusted_verifiers` dans `[review]`.
- **F3**, hors périmètre de la détection seule : option `--run-tests`.
- **Rapports finaux** : `--fallback none` exigé, pour qu'un rapport ne mélange pas deux modèles.

## 9. Écart avec la cible « détection seule »

- `--no-fix` existe et met `fix_max = 0` ([`audit/__main__.py:181-182`](../../audit/__main__.py#L181)).
- **Cible :** ce comportement devient la valeur par défaut, et `fix_max` sort de `config.toml` (aujourd'hui `fix_max = 15`).
