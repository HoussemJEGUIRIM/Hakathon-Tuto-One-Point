# Étape 02 — Exploration du dépôt

## But

Transformer un dossier en **inventaire exploitable** :

- liste des fichiers classés par type (balisage, style, script, config, manifeste, asset…) ;
- contenu des fichiers texte, chargé en parallèle (threads) ;
- dossiers lourds repérés **sans être lus** (`node_modules`, `dist`…), car leur présence est déjà un constat Green IT ;
- manifestes de dépendances lus (`package.json`, `requirements.txt`…) ;
- découpage des fichiers en **chunks** adaptés à un modèle 4B.

Fin d'étape : `python -m auditor explore <repo>` affiche les statistiques, l'arborescence résumée et le nombre de chunks par type.

## Fichiers

```text
auditor/explore/explorer.py     # RepoExplorer
auditor/explore/classifier.py   # FileClassifier
auditor/explore/chunker.py      # Chunker
auditor/explore/manifests.py    # ManifestParser
auditor/explore/models.py       # SourceFile, Chunk, RepoInventory…
```

## Diagramme de classes

```mermaid
classDiagram
    class FileKind {
        <<enumeration>>
        MARKUP
        STYLE
        SCRIPT
        CONFIG
        MANIFEST
        LOCKFILE
        IMAGE
        FONT
        MEDIA
        DOC
        BINARY
        OTHER
    }
    class SourceFile {
        +str path
        +FileKind kind
        +str language
        +int size_bytes
        +int line_count
        +bool is_text
        +bool is_minified
        +str sha1
        +str content
    }
    class Chunk {
        +str id
        +str path
        +FileKind kind
        +int start_line
        +int end_line
        +str text
        +numbered() str
    }
    class DependencyManifest {
        +str path
        +str ecosystem
        +dict dependencies
        +dict dev_dependencies
        +bool has_lockfile
    }
    class SkippedDir {
        +str path
        +str reason
        +int size_bytes
        +int file_count
    }
    class RepoInventory {
        +str root
        +list~SourceFile~ files
        +list~DependencyManifest~ manifests
        +list~SkippedDir~ skipped_dirs
        +tree_summary(max_lines) str
        +by_kind(kind) list~SourceFile~
        +stats() dict
    }
    class RepoExplorer {
        -ExploreOptions opts
        -FileClassifier classifier
        -asyncio.Semaphore read_slots
        +walk(root) WalkResult
        +iter_files(walk) AsyncIterator~SourceFile~
        +explore(root) RepoInventory
        +parse_manifests(files) list~DependencyManifest~
        -_walk_sync(root) WalkResult
        -_read_sync(entry) SourceFile
    }
    class ExploreOptions {
        +set~str~ ignored_dirs
        +set~str~ vendored_dirs
        +int max_text_bytes
        +int read_concurrency
    }
    class FileClassifier {
        +classify(path, head_bytes) tuple
    }
    class Chunker {
        +int max_lines
        +int max_chars
        +int overlap
        +split(file) list~Chunk~
    }
    class ManifestParser {
        +parse(file, siblings) DependencyManifest
    }

    RepoExplorer --> ExploreOptions
    RepoExplorer --> FileClassifier
    RepoExplorer --> ManifestParser
    RepoExplorer ..> RepoInventory
    RepoInventory *-- SourceFile
    RepoInventory *-- DependencyManifest
    RepoInventory *-- SkippedDir
    SourceFile --> FileKind
    Chunker ..> Chunk
    Chunk --> FileKind
```

## Règles de parcours

| Catégorie | Exemples | Traitement |
|---|---|---|
| Ignorés | `.git`, `.idea`, `.vscode`, `__pycache__` | Non parcourus |
| Vendored / générés | `node_modules`, `vendor`, `dist`, `build`, `.venv`, `.next` | **Non lus**, mais enregistrés en `SkippedDir` avec taille et nombre de fichiers (constat Green IT à l'étape 03) |
| Texte ≤ 1 Mo | sources, configs, manifestes | Contenu chargé |
| Texte > 1 Mo | bundles, dumps | Métadonnées seulement |
| Binaires | images, polices, médias | Métadonnées seulement (taille, extension), utilisées par les détecteurs Green IT |

Un fichier est binaire s'il y a un octet `NUL` dans ses 8 premiers Ko. Pour le décodage, on essaie UTF-8, puis UTF-8 avec BOM, puis latin-1 (qui ne peut pas échouer).

Un fichier est **minifié** si la longueur moyenne de ses lignes dépasse 500 caractères. Il est inventorié mais n'est jamais envoyé au LLM.

## Classification

| `FileKind` | Extensions / noms |
|---|---|
| MARKUP | `.html .htm .jsx .tsx .vue .svelte .twig .hbs .ejs .php` (si balises HTML) |
| STYLE | `.css .scss .sass .less` |
| SCRIPT | `.js .mjs .ts .py .php .java .rb .go .cs` |
| CONFIG | `.env* .yml .yaml .ini .conf Dockerfile nginx.conf .htaccess *.config.js` |
| MANIFEST | `package.json requirements.txt pyproject.toml composer.json pom.xml Gemfile go.mod` |
| LOCKFILE | `package-lock.json yarn.lock pnpm-lock.yaml poetry.lock composer.lock` |
| IMAGE / FONT / MEDIA | `.png .jpg .gif .bmp .svg .webp .avif` / `.woff .woff2 .ttf .otf` / `.mp4 .mp3` |

Un fichier peut avoir deux rôles (`.jsx` = balisage et script). La classe porte le type principal, et les agents (étape 04) déclarent une liste de types pertinents.

## Découpage en chunks

Paramètres de départ pour `qwen3.5:4b` : `max_lines=120`, `max_chars=6000`, `overlap=10`.

- On coupe de préférence sur une ligne vide trouvée dans les 20 dernières lignes de la fenêtre.
- `Chunk.id = "{path}:{start}-{end}"`.
- `Chunk.numbered()` préfixe chaque ligne par son numéro (`42| ...`). Le modèle cite ainsi des numéros de ligne justes.
- Le recouvrement de 10 lignes peut produire des doublons, que l'agrégation (étape 05) fusionne.

## Concurrence

- `walk(root)` exécute `_walk_sync` (`os.scandir`, sans suivre les liens symboliques) dans **un** thread via `asyncio.to_thread`. Il renvoie un `WalkResult` : la liste des fichiers avec leur taille, et les `SkippedDir`. Le parcours est séparé de la lecture pour que l'orchestrateur (étape 07) dispose des dossiers ignorés avant même la lecture.
- `iter_files(walk)` lit en parallèle : une tâche par fichier, limitée par `Semaphore(read_concurrency=32)`, chacune faisant `asyncio.to_thread(_read_sync, entry)`. Les fichiers binaires par extension ne sont pas ouverts du tout.
- `iter_files` est un **générateur async** qui renvoie les fichiers dans l'ordre où leur lecture se termine (`asyncio.as_completed`). L'analyse statique (étape 03) commence avant la fin des lectures. Sortir de la boucle plus tôt annule les lectures restantes.
- `explore(root)` enchaîne `walk`, `iter_files` et `parse_manifests`, puis construit le `RepoInventory`. Il sert aux commandes de test et aux détecteurs de niveau dépôt.

```mermaid
sequenceDiagram
    participant Cl as Appelant
    participant Ex as RepoExplorer
    participant T as Pool de threads
    participant Fc as FileClassifier
    participant Mp as ManifestParser

    Cl->>Ex: walk(root)
    Ex->>T: to_thread(_walk_sync, root)
    T-->>Ex: WalkResult (entrées + SkippedDir)
    Ex-->>Cl: WalkResult
    Cl->>Ex: iter_files(walk)
    loop pour chaque entrée
        Ex->>Ex: create_task(_read(entry))
    end
    par jusqu'à 32 lectures simultanées
        Ex->>T: to_thread(_read_sync, entry)
        T->>Fc: classify(path, head_bytes)
        Fc-->>T: kind, language
        T-->>Ex: SourceFile
    end
    loop as_completed
        Ex-->>Cl: yield SourceFile
    end
    opt via explore(root)
        Ex->>Mp: parse(manifeste, fichiers voisins)
        Mp-->>Ex: DependencyManifest
    end
```

## Manifestes gérés

| Écosystème | Fichier | Lecture |
|---|---|---|
| npm | `package.json` | `json` (dependencies, devDependencies) |
| PyPI | `requirements.txt`, `pyproject.toml` | lignes / `tomllib` |
| Composer | `composer.json` | `json` |
| Maven | `pom.xml` | `xml.etree.ElementTree` |

`has_lockfile` vaut vrai si un lockfile du même écosystème se trouve dans le même dossier.

## Tests

- Créer `tests/fixtures/mini_repo/` avec : un `index.html` (img sans alt, input sans label, h1 puis h3), un `server.js` (concaténation SQL, `innerHTML`, `cors()` ouvert), un `.env` avec une fausse clé, une image PNG de 2 Mo, un `package.json` avec `moment` et `lodash` sans lockfile, et un dossier `node_modules/` factice.
- Vérifier : la classification de chaque fichier, que `node_modules` est un `SkippedDir` jamais lu, que les fichiers binaires n'ont pas de contenu, que les chunks se recouvrent et que leurs numéros de ligne sont justes.
- Sur un vrai dépôt de taille moyenne : mesurer le temps d'exploration, qui doit rester de l'ordre de la seconde.

## Critère de fin

- [ ] `explore` affiche le nombre de fichiers par type, les dossiers ignorés avec leur taille et le nombre de chunks.
- [ ] Aucun fichier de `node_modules` n'est lu.
- [ ] `iter_files` renvoie chaque fichier dès que sa lecture est terminée (ordre d'achèvement, pas ordre alphabétique).
