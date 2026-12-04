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
auditor/explore/explorer.py     # RepoExplorer, ExploreOptions, PathEntry, WalkResult, ExploreError
auditor/explore/classifier.py   # FileClassifier
auditor/explore/chunker.py      # Chunker
auditor/explore/manifests.py    # ManifestParser
auditor/explore/models.py       # FileKind, SourceFile, Chunk, DependencyManifest, SkippedDir, RepoInventory, format_size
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
        +bool too_large
        +str|None sha1
        +str|None content
        +str|None error
        +name str
        +directory str
        +has_content bool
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
        +str|None error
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
        +get(path) SourceFile
        +stats() dict
    }
    class RepoExplorer {
        +ExploreOptions options
        +FileClassifier classifier
        +ManifestParser manifest_parser
        +walk(root) WalkResult
        +iter_files(walk) AsyncIterator~SourceFile~
        +explore(root) RepoInventory
        +read_file(path, root) SourceFile
        +parse_manifests(files) list~DependencyManifest~
        -_walk_sync(root) WalkResult
        -_read_sync(entry) SourceFile
    }
    class ExploreOptions {
        <<frozen dataclass>>
        +frozenset ignored_dirs
        +frozenset vendored_dirs
        +int max_text_bytes = 1000000
        +int read_concurrency = 32
        +int head_bytes = 8192
    }
    class WalkResult {
        +Path root
        +list~PathEntry~ entries
        +list~SkippedDir~ skipped_dirs
    }
    class PathEntry {
        +str path
        +Path abs_path
        +int size
    }
    class FileClassifier {
        +classify(path, head) tuple~FileKind, str~
        +is_binary_extension(path) bool$
    }
    class Chunker {
        +int max_lines = 120
        +int max_chars = 6000
        +int overlap = 10
        +int soft_window = 20
        +split(file) list~Chunk~
    }
    class ManifestParser {
        +parse(file, siblings) DependencyManifest|None
    }

    RepoExplorer --> ExploreOptions
    RepoExplorer ..> WalkResult
    WalkResult *-- PathEntry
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
| Ignorés (`DEFAULT_IGNORED_DIRS`) | `.git`, `.hg`, `.svn`, `.idea`, `.vscode`, `__pycache__`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache`, `.tox`, `.gradle` | Non parcourus |
| Vendored / générés (`DEFAULT_VENDORED_DIRS`) | `node_modules`, `bower_components`, `vendor`, `dist`, `build`, `.venv`, `venv`, `.next`, `.nuxt`, `.svelte-kit`, `.parcel-cache`, `coverage`, `target` | **Non lus**, mais enregistrés en `SkippedDir` avec taille et nombre de fichiers (constat Green IT à l'étape 03) |
| Texte ≤ 1 Mo | sources, configs, manifestes | Contenu chargé (`content`, `sha1`, `line_count`) |
| Texte > 1 Mo | bundles, dumps | Métadonnées seulement, `too_large = True` |
| Binaires | images, polices, médias, archives | Métadonnées seulement (taille, extension), utilisées par les détecteurs Green IT |
| Illisibles | droits, fichier disparu | Métadonnées seulement, raison dans `SourceFile.error` (journalisée, jamais fatale) |

Les liens symboliques ne sont pas suivis. Un fichier est binaire si son extension est connue comme binaire (il n'est alors **pas ouvert**) ou s'il y a un octet `NUL` dans ses 8 premiers Ko. Pour le décodage, on essaie UTF-8, puis UTF-8 avec BOM, puis latin-1 (qui ne peut pas échouer). Les fins de ligne sont normalisées en LF.

Un fichier est **minifié** si la longueur moyenne de ses lignes dépasse 500 caractères. Il est inventorié mais n'est jamais envoyé au LLM.

## Classification

| `FileKind` | Extensions / noms |
|---|---|
| MARKUP | `.html .htm .xhtml .jsx .tsx .vue .svelte .twig .hbs .handlebars .ejs .erb .jinja .j2`, et `.php` si ses 8 premiers Ko contiennent des balises HTML |
| STYLE | `.css .scss .sass .less .styl` |
| SCRIPT | `.js .mjs .cjs .ts .mts .cts .py .java .kt .rb .go .cs .rs .c .h .cpp .hpp .swift .sh .bash .ps1 .sql`, `.php` sans HTML |
| CONFIG | `.env` et `.env.*`, `.yml .yaml .json .toml .ini .cfg .conf .properties .xml`, `Dockerfile*`, `docker-compose.yml`, `nginx.conf`, `.htaccess`, `Makefile`, `.npmrc`, `.babelrc`, `.eslintrc`…, `*.config.js/ts` |
| MANIFEST | `package.json pyproject.toml requirements*.txt composer.json pom.xml Gemfile go.mod build.gradle(.kts) Pipfile setup.py setup.cfg` |
| LOCKFILE | `package-lock.json npm-shrinkwrap.json yarn.lock pnpm-lock.yaml bun.lock(b) poetry.lock Pipfile.lock uv.lock pdm.lock composer.lock Gemfile.lock go.sum` |
| IMAGE / FONT / MEDIA | `.png .jpg .jpeg .gif .bmp .tif(f) .ico .webp .avif .svg` / `.woff .woff2 .ttf .otf .eot` / `.mp4 .webm .mov .avi .mp3 .wav .ogg` |
| DOC | `.md .rst .txt .adoc` |
| BINARY / OTHER | autres extensions binaires connues (archives, exécutables, PDF, Office…) / le reste |

L'ordre des tests compte : lockfile, puis manifeste, puis `.env`, puis noms de config, puis extension. Un fichier peut avoir deux rôles (`.jsx` = balisage et script) : la classe porte le type principal, et les agents (étape 04) déclarent une liste de types pertinents.

## Découpage en chunks

Paramètres par défaut pour un modèle 4B : `max_lines=120`, `max_chars=6000`, `overlap=10`, `soft_window=20`.

- On coupe de préférence sur une ligne vide trouvée dans les `soft_window` dernières lignes de la fenêtre.
- Une ligne seule plus longue que `max_chars` est tronquée et marquée ` …[tronqué]`.
- Seuls les fichiers texte chargés et non minifiés sont découpés.
- `Chunk.id = "{path}:{start}-{end}"`.
- `Chunk.numbered()` préfixe chaque ligne par son numéro (`42| ...`). Le modèle cite ainsi des numéros de ligne justes.
- Le recouvrement de 10 lignes peut produire des doublons, que l'agrégation (étape 05) fusionne.

## Concurrence

- `walk(root)` exécute `_walk_sync` (`os.scandir`, sans suivre les liens symboliques) dans **un** thread via `asyncio.to_thread`. Il renvoie un `WalkResult` : la liste des fichiers avec leur taille, et les `SkippedDir`. Le parcours est séparé de la lecture pour que l'orchestrateur (étape 07) dispose des dossiers ignorés avant même la lecture.
- `iter_files(walk)` lit en parallèle : une tâche par fichier, limitée par `Semaphore(read_concurrency=32)`, chacune faisant `asyncio.to_thread(_read_sync, entry)`. Les fichiers binaires par extension ne sont pas ouverts du tout.
- `iter_files` est un **générateur async** qui renvoie les fichiers dans l'ordre où leur lecture se termine (`asyncio.as_completed`). L'analyse statique (étape 03) commence avant la fin des lectures. Sortir de la boucle plus tôt annule les lectures restantes.
- `explore(root)` enchaîne `walk`, `iter_files` et `parse_manifests`, puis construit le `RepoInventory`. Il sert à la commande `explore` ; l'orchestrateur (étape 07) construit lui-même l'inventaire au fil de l'eau.
- `read_file(path, root)` lit un seul fichier de façon synchrone (commande `agent`).
- Un dossier absent ou qui n'est pas un dossier lève `ExploreError`.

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
| PyPI | `requirements*.txt`, `pyproject.toml` | lignes PEP 508 / `tomllib` (PEP 621 et Poetry) |
| Composer | `composer.json` | `json` (sans `php` ni `ext-*`) |
| Maven | `pom.xml` | `xml.etree.ElementTree` (scope `test` en dev) |
| Go | `go.mod` | lignes `require` |
| RubyGems | `Gemfile` | lignes `gem`, groupes `development`/`test` en dev |

`has_lockfile` vaut vrai si un lockfile du même écosystème (`LOCKFILES_BY_ECOSYSTEM`) se trouve dans le même dossier. Une erreur de lecture ne lève jamais : elle est rangée dans `DependencyManifest.error`.

## Tests

- `tests/fixtures/mini_repo/` (commité) : `index.html` (img sans alt, input sans label, h1 puis h3), `server.js` et `app.js` (concaténation SQL, `innerHTML`, `cors()` ouvert, requêtes en boucle), `api/orders.php` et `templates/cart.php`, `styles.css`, un `.env` avec une fausse clé, un `package.json` avec `moment` et `lodash` sans lockfile. Les fichiers lourds (image PNG de 2 Mo, `node_modules/` factice) sont créés par les tests dans un dossier temporaire, pour ne pas alourdir le dépôt.
- `tests/test_explorer.py`, `test_classifier.py`, `test_chunker.py`, `test_manifests.py` : la classification de chaque fichier, que `node_modules` est un `SkippedDir` jamais lu, que les fichiers binaires n'ont pas de contenu, que les chunks se recouvrent et que leurs numéros de ligne sont justes, chaque format de manifeste.
- Sur un vrai dépôt de taille moyenne : mesurer le temps d'exploration, qui doit rester de l'ordre de la seconde.

## Critère de fin

- [x] `explore` affiche le nombre de fichiers par type, les dossiers ignorés avec leur taille et le nombre de chunks (`--tree-lines` borne l'arborescence affichée).
- [x] Aucun fichier de `node_modules` n'est lu.
- [x] `iter_files` renvoie chaque fichier dès que sa lecture est terminée (ordre d'achèvement, pas ordre alphabétique).
