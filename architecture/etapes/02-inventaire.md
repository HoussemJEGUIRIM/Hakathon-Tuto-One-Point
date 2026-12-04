# Étape 02 : inventaire, et ouverture du backend LLM

[← 01 Cible et configuration](01-cible-et-configuration.md) · [Vue d'ensemble](../README.md) · [03 Règles et outils →](03-regles-et-outils.md)

## 1. Rôle

Cette étape parcourt le dépôt une seule fois et classe chaque fichier selon sa nature : markup, jsx, script, style, python, backend, config, image, font, media, doc ou other. Toutes les étapes suivantes partent de cet inventaire, et aucune ne relit le disque en dehors de lui.

Juste après, `main()` ouvre le backend LLM et le teste. Si ce test échoue, l'audit continue **sans modèle**.

- **Agent IA :** non, c'est une étape déterministe.

## 2. Entrées

| Donnée | Type | Source | Obligatoire |
| --- | --- | --- | --- |
| `repo` | `Path` | étape 01 | oui |
| `cfg.inventory.ignore` | `list[str]` : dossiers à ignorer en plus des dossiers par défaut | `config.toml` | non |
| `cfg` (backend, fallback, providers) | `dict` | étape 01 | oui, pour ouvrir le backend |
| `run_dir`, `ROOT/.cache/llm` | `Path` | étape 01 | oui, pour ouvrir le backend |

## 3. Sorties

| Donnée | Type | Consommateur | Fichier écrit |
| --- | --- | --- | --- |
| `inv` | `Inventory(root, files: list[FileInfo], ignored)` | toutes les étapes | aucun |
| `inv.ignored` | `list[str]` : dossiers écartés | étape 08 (couverture), rapport | aucun |
| `inv.summary()` | `dict` : fichiers, octets, répartition par nature, manifestes | console, couverture | aucun |
| `llm` | `Backend`, `Pool` ou `Fallback`, ou `Backend("none")` | étapes 04 à 06 | `runs/.../prompts.jsonl` (créé au premier appel) |
| `meta.engine` | `str` : libellé du moteur, ou `"tools only"` | rapport | `run.json` |

## 4. Code actuel

- `build_inventory()` : [`audit/inventory.py:132`](../../audit/inventory.py#L132)
- `FileInfo` : [`audit/inventory.py:39`](../../audit/inventory.py#L39)
- `Inventory` : [`audit/inventory.py:68`](../../audit/inventory.py#L68)
- `classify()` : [`audit/inventory.py:106`](../../audit/inventory.py#L106)
- `looks_minified()` : [`audit/inventory.py:118`](../../audit/inventory.py#L118)
- Ouverture du backend : [`audit/__main__.py:205-212`](../../audit/__main__.py#L205), avec `get_backend()` dans [`audit/llm/__init__.py:475`](../../audit/llm/__init__.py#L475)

## 5. Diagramme de séquence

```mermaid
sequenceDiagram
    autonumber
    participant M as main()
    participant B as build_inventory
    participant FS as os.walk
    participant FI as FileInfo
    participant GB as get_backend
    participant L as Backend LLM

    M->>B: repo, inventory.ignore
    loop pour chaque dossier
        B->>FS: lister
        alt dossier dans IGNORED_DIRS ou ignore
            B->>B: ajouter à ignored, ne pas descendre
        else env ou venv avec pyvenv.cfg ou bin/activate
            B->>B: virtualenv Python, ignoré
        end
        loop pour chaque fichier, trié
            alt lien symbolique
                B->>B: ignoré
            else stat() lève OSError
                B->>B: ignoré
            else
                B->>FI: path, abs, kind=classify(), size, ext
                FI->>FI: minified = looks_minified()
            end
        end
    end
    B-->>M: Inventory(root, files, ignored)

    M->>GB: cfg, run_dir, cache_dir
    GB-->>M: Backend, Pool ou Fallback
    alt llm.enabled()
        M->>L: check()
        alt erreur : exécutable absent, modèle non installé, clé refusée
            L-->>M: message d'erreur
            M->>GB: backend none
            GB-->>M: Backend none, outils seuls
        else OK
            L-->>M: None
        end
    end
    M->>M: meta.engine = label ou "tools only"
```

## 6. Diagramme de classes

```mermaid
classDiagram
    class Inventory {
        +Path root
        +list~FileInfo~ files
        +list~str~ ignored
        -dict _index
        +by_kind(kinds) list~FileInfo~
        +get(rel) FileInfo
        +manifests() list~FileInfo~
        +summary() dict
        +tree(max_entries) str
    }
    class FileInfo {
        +str path
        +Path abs
        +str kind
        +int size
        +str ext
        +bool minified
        -str _text
        +bool is_text
        +text() str
        +lines() list~str~
    }
    class Kind {
        <<enumeration>>
        markup
        jsx
        script
        style
        python
        backend
        config
        image
        font
        media
        doc
        other
    }
    Inventory "1" *-- "*" FileInfo
    FileInfo --> Kind
```

`FileInfo.text()` lit le fichier seulement au premier appel (UTF-8, `errors="replace"`), puis garde le texte en mémoire. Il renvoie `""` au-delà de 1,5 Mo (`MAX_TEXT_BYTES`) ou en cas d'`OSError`.

## 7. Scénarios problématiques

| Scénario | Déclencheur | Comportement | Sortie ou trace | Lot qui l'améliore |
| --- | --- | --- | --- | --- |
| Fichier trop gros | plus de 1,5 Mo | `text()` renvoie `""` : aucune règle ni aucun agent ne le lit | le fichier reste dans l'inventaire | aucun |
| Fichier illisible | `OSError` au `stat()` ou à la lecture | fichier ignoré, ou texte vide | aucune trace explicite | aucun |
| Encodage autre que UTF-8 | fichier en Latin-1, par exemple | lu avec des caractères de remplacement | des extraits peuvent ne plus s'ancrer à l'étape 06 | aucun |
| Lien symbolique | fichier ou dossier lié | ignoré, pour ne jamais sortir du dépôt ni boucler | aucune | aucun |
| Code minifié | `.min.`, bundle, ou plus de 400 caractères par ligne | `minified = True` : écarté des auditeurs et de la vue d'ensemble | couverture | aucun |
| Dossiers lourds | `node_modules`, `dist`, `build`, `vendor`… | écartés | listés dans `inventory.ignored`, puis dans la couverture | aucun |
| Dossier `env/` qui n'est pas un virtualenv | `config/env` de NodeGoat | **gardé**, car on n'écarte `env/` que si un marqueur de virtualenv est présent | aucune | aucun |
| Dépôt vide | aucun fichier lisible | inventaire vide, les étapes suivantes ne produisent rien | rapport vide, mais écrit | aucun |
| Backend injoignable | `check()` échoue : `claude` absent, Ollama arrêté, modèle non installé, 401 | repli sur `none` : l'audit continue avec les seules règles | console : « Carrying on with the tools only » ; `meta.engine = "tools only"` | aucun |
| Bancs de test audités | `bench/` présent dans le dépôt audité | lu comme du code ordinaire | faux positifs | **A** : ajouter `bench/` aux exclusions |

## 8. Lots de PLAN.md concernés

- **A** : `.gitattributes` (fins de ligne LF) et exclusion de `bench/`.
- **C3** (`components.py`) et **F2** s'appuient sur la classification `kind` pour trouver les composants et les fichiers clients.

## 9. Écart avec la cible « détection seule »

Aucun.
