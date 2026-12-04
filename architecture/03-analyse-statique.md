# Étape 03 — Analyse statique (multiprocess)

## But

Détecter **sans LLM** tout ce qui peut l'être par règles. Cette couche :

- couvre les 3 axes même si aucun LLM ne répond ;
- est rapide (quelques secondes) et exécutée **en parallèle sur tous les cœurs** ;
- produit deux sorties :
  - des **findings** (confiance ≥ 0.5, `HINT_THRESHOLD`), envoyés directement à l'agrégateur ;
  - des **indices** (confiance < 0.5), envoyés aussi à l'agrégateur (annexe « À vérifier ») **et** joints aux morceaux de code transmis au LLM, pour qu'il les confirme ou les écarte.

Fin d'étape : `python -m auditor scan <repo>` liste les findings statiques, regroupés par axe.

## Fichiers

```text
auditor/detectors/base.py           # Detector, RepoDetector, FileScanResult, RepoScanResult, make_finding, LineIndex…
auditor/detectors/html.py           # parse_tags (html.parser tolérant), Tag, markup_confidence
auditor/detectors/accessibility.py
auditor/detectors/security.py       # + mask_secrets / find_secret_values / mask_values (masquage partagé)
auditor/detectors/green.py
auditor/detectors/repo_level.py     # détecteurs sur l'inventaire entier
auditor/detectors/external.py       # gitleaks optionnel
auditor/detectors/registry.py       # file_detectors() / repo_detectors(), en cache par processus
auditor/detectors/runner.py         # StaticAnalysisRunner (ProcessPool), analyze_batch
auditor/data/vulnerable_versions.json
auditor/data/heavy_packages.json
```

## Diagramme de classes

```mermaid
classDiagram
    class Detector {
        <<abstract>>
        +str rule_id
        +Axis axis
        +Severity default_severity
        +frozenset~FileKind~ kinds
        +applies_to(file) bool
        +detect(file) list~Finding~
        +finding(file, line, ...) Finding
    }
    class RepoDetector {
        <<abstract>>
        +str name
        +detect(inventory) list~Finding~
    }
    class FileScanResult {
        +str path
        +list~Finding~ findings
        +list~Finding~ hints
        +list~str~ errors
        +float duration_s
    }
    class RepoScanResult {
        +list~Finding~ findings
        +list~Finding~ hints
        +list~str~ errors
    }
    class StaticAnalysisRunner {
        +bool use_processes
        +int max_workers
        +int batch_max_files = 25
        +int batch_max_bytes = 2000000
        +run(files) AsyncIterator~FileScanResult~
        +run_repo_level(inventory) RepoScanResult
        +shutdown()
    }
    class ExternalToolRunner {
        +float timeout_s = 120
        +list~str~ errors
        +available() list~str~$
        +run(root) list~Finding~
    }
    class registry {
        <<module>>
        +file_detectors() tuple~Detector~
        +repo_detectors() tuple~RepoDetector~
    }

    Detector <|-- ImgAltDetector
    Detector <|-- FormLabelDetector
    Detector <|-- HeadingOrderDetector
    Detector <|-- HtmlLangDetector
    Detector <|-- KeyboardDetector
    Detector <|-- ContrastDetector
    Detector <|-- FocusOutlineDetector
    Detector <|-- SecretDetector
    Detector <|-- SqlInjectionDetector
    Detector <|-- CommandInjectionDetector
    Detector <|-- XssSinkDetector
    Detector <|-- PermissiveConfigDetector
    Detector <|-- InsecureHttpDetector
    Detector <|-- ImgLazyDetector
    Detector <|-- ThirdPartyResourceDetector
    Detector <|-- RequestInLoopDetector
    Detector <|-- CostlyLoopDetector
    RepoDetector <|-- LargeAssetDetector
    RepoDetector <|-- VendoredDirDetector
    RepoDetector <|-- DependencyDetector
    RepoDetector <|-- CommittedEnvDetector
    StaticAnalysisRunner --> registry
    StaticAnalysisRunner ..> FileScanResult
    StaticAnalysisRunner ..> RepoScanResult
    registry o-- Detector
    registry o-- RepoDetector
```

Aides communes de `base.py` : `make_finding` (tronque la preuve à 200 caractères), `LineIndex` (offset → numéro de ligne), `shannon_entropy`, `mask_secret`, `split_by_confidence`, et les niveaux de confiance `CONFIDENT` 0.9, `LIKELY` 0.7, `POSSIBLE` 0.6, `HINT` 0.45.

## Règles par axe

Les identifiants de règle sont **les mêmes** que dans les checklists des agents LLM (étape 04), ce qui rend la fusion triviale (étape 05).

### Accessibilité (MARKUP, STYLE)

| Règle | Détection | Gravité |
|---|---|---|
| `A11Y-IMG-ALT` | `<img>` sans attribut `alt` (`alt=""` est accepté : image décorative) | majeure |
| `A11Y-FORM-LABEL` | `input/select/textarea` sans `<label for>`, sans `aria-label` ni `aria-labelledby` | majeure |
| `A11Y-HEADINGS` | Saut de niveau (h1 → h3), aucun ou plusieurs `h1` | mineure |
| `A11Y-LANG` | `<html>` sans `lang` | majeure |
| `A11Y-KEYBOARD` | `onClick` sur `div/span` sans `role`, `tabindex` ni gestionnaire clavier — *indice* | majeure |
| `A11Y-LINK-TEXT` | Lien ou bouton sans texte accessible — **LLM seul** (pas de détecteur statique) | majeure |
| `A11Y-CONTRAST` | Règle CSS avec `color` et `background-color` littéraux et un ratio WCAG < 4.5 | majeure |
| `A11Y-FOCUS` | `outline: none` ou `0` sans `:focus-visible` dans le fichier | majeure |

Le balisage est lu avec `html.parser` (bibliothèque standard, via `detectors/html.py`), tolérant aux erreurs. Pour JSX et TSX, dont la syntaxe n'est pas du HTML, `markup_confidence` baisse la confiance (0.6 au lieu de 0.9) ; HTML, PHP, Vue, Svelte et les moteurs de gabarits gardent 0.9.

### Sécurité (SCRIPT, CONFIG, MARKUP)

| Règle | Détection | Gravité |
|---|---|---|
| `SEC-SECRET` | Motifs connus (AWS `AKIA…`, `-----BEGIN PRIVATE KEY`, JWT, `password=` dans une URL de connexion) et chaînes à forte entropie (Shannon > 4.0) assignées à `key/token/secret/password` | critique |
| `SEC-ENV-COMMITTED` | Fichier `.env` (autre que `.env.example`) présent dans le dépôt | critique |
| `SEC-SQL-INJECTION` | Chaîne SQL construite par concaténation, f-string, template literal, `%` ou interpolation PHP | critique |
| `SEC-CMD-INJECTION` | `exec/execSync` (Node), `os.system/popen`, `subprocess(..., shell=True)`, `system/exec/shell_exec/passthru…` (PHP) avec un argument non littéral | critique |
| `SEC-XSS` | `innerHTML =`, `outerHTML`, `insertAdjacentHTML`, `dangerouslySetInnerHTML`, `v-html`, `document.write`, `eval`, `echo $_GET…` (PHP) non échappé | majeure |
| `SEC-PERMISSIVE-CONFIG` | `Access-Control-Allow-Origin: *`, `cors()` sans options, `DEBUG = True`, `debug=True`, vérification TLS désactivée | majeure |
| `SEC-VULN-DEP` | Version listée dans `data/vulnerable_versions.json` (petite table embarquée, utilisable **hors ligne**) ; confiance 0.85 si la version est exacte, 0.5 sinon | majeure |
| `SEC-UNPINNED-DEP` | Version `*`, `latest`, `x`, `next` ou absente, et manifeste sans lockfile | mineure |
| `SEC-INSECURE-HTTP` | URL `http://` vers un hôte autre que localhost, `example.com` ou un espace de noms XML (`www.w3.org`…) | mineure |
| `SEC-INPUT-VALIDATION`, `SEC-AUTH` | Entrée non validée, route sensible sans authentification — **LLM seul** | majeure |

Un secret n'est signalé ni dans un fichier d'exemple (`.example`, `sample`, `template`…), ni quand la valeur est un emplacement réservé (`changeme`, `xxx`, `${VAR}`…) ou une lecture de variable d'environnement (`process.env`, `os.environ`, `getenv`…).

**Masquage** : un `SEC-SECRET` ne garde jamais le secret en clair. `evidence` contient seulement les 4 premiers caractères suivis de `****` (ou `****` seul pour un secret de 8 caractères ou moins). Les mêmes motifs sont exposés par `security.py` (`find_secret_values`, `mask_values`, `mask_secrets`) et réutilisés partout : code envoyé au LLM (étape 04), rapport (étape 06), journaux (étape 09).

### Green IT

| Règle | Détection | Gravité |
|---|---|---|
| `GREEN-HEAVY-ASSET` | Image > 200 Ko (majeure si > 1 Mo), média > 5 Mo | mineure / majeure |
| `GREEN-IMG-FORMAT` | PNG, JPG, BMP, GIF ou TIFF > 100 Ko là où WebP ou AVIF conviendraient | mineure |
| `GREEN-IMG-LAZY` | `<img>` sans `loading="lazy"` | mineure |
| `GREEN-VENDORED` | Dossier de `SkippedDir` commité : dépendances (`node_modules`, `vendor`, `.venv`…) en majeure, artefacts de build (`dist`, `build`…) en mineure | majeure / mineure |
| `GREEN-HEAVY-DEP` | Paquet listé dans `data/heavy_packages.json` (`moment`, `lodash` complet, `jquery`…) | mineure |
| `GREEN-THIRD-PARTY` | Polices hébergées (Google Fonts, Typekit…), scripts et `@import` tiers, trackers | mineure |
| `GREEN-REQUEST-IN-LOOP` | `fetch/axios/requests` dans une boucle, `setInterval` qui interroge le réseau | majeure |
| `GREEN-COSTLY-LOOP` | Requête SQL dans une boucle (N+1), boucles imbriquées sur les mêmes collections — *indice* | mineure |
| `GREEN-NO-CACHE`, `GREEN-DOM-IN-LOOP` | Données recalculées sans cache, DOM modifié élément par élément — **LLM seul** | mineure |

Les règles marquées *indice* sont trop incertaines en regex. Leur confiance est basse, et le LLM tranche. Les règles « LLM seul » n'existent que dans les checklists de l'étape 04.

## Exécution multiprocess

### Pourquoi des processus

Les regex et le parsing HTML sont du calcul CPU. Avec des threads, le GIL les exécuterait l'un après l'autre. `ProcessPoolExecutor(max_workers=max(1, os.cpu_count() - 1))` utilise vraiment tous les cœurs et en laisse un à la boucle async et à Ollama.

### Lots

Envoyer un fichier à un processus a un coût (sérialisation). Les fichiers sont regroupés en **lots** d'au plus 25 fichiers ou 2 Mo de contenu. Chaque lot est traité par la fonction **de niveau module** :

```python
def analyze_batch(files: list[SourceFile]) -> list[FileScanResult]:
    return [analyze_file(file) for file in files]   # analyze_file : try/except par détecteur

# registry.file_detectors() est décoré par @lru_cache : instancié une fois par processus
```

Un détecteur qui lève une exception ajoute `"RULE: Error: message"` à `FileScanResult.errors` ; un lot entier qui échoue (processus tué) donne une erreur sur chacun de ses fichiers. Le scan continue dans les deux cas.

### Contraintes Windows (`spawn`)

- Sous Windows, chaque processus **réimporte** le module. Le lancement doit donc être protégé par `if __name__ == "__main__":` dans `auditor/__main__.py`.
- Les détecteurs sont des classes de niveau module, sans état. On ne passe aux processus que des `SourceFile` (pydantic, picklable).
- Le pool est créé **une seule fois** par exécution, car démarrer un processus sous Windows coûte environ 100 à 300 ms.
- Option `--no-processes` (`use_processes=False`) : même runner avec un `ThreadPoolExecutor`, pour déboguer (points d'arrêt, traces lisibles).
- Le runner est un gestionnaire de contexte (`with StaticAnalysisRunner(...) as runner:`) qui arrête le pool à la sortie.

### Séquence

```mermaid
sequenceDiagram
    participant Src as iter_files
    participant R as StaticAnalysisRunner
    participant L as Event loop
    participant PP as ProcessPool
    participant Ext as ExternalToolRunner
    participant Out as Consommateurs

    par outils externes en parallèle (tâche lancée par l'orchestrateur)
        Out->>Ext: run(root)
        Ext->>Ext: create_subprocess_exec gitleaks
        Ext-->>Out: findings EXTERNAL
    and analyse des fichiers
        loop fichiers reçus au fil de l'eau
            Src-->>R: SourceFile
            R->>R: ajoute au lot courant
            opt lot plein
                R->>L: run_in_executor(PP, analyze_batch, lot)
            end
        end
        R->>L: soumet le dernier lot
        par un lot par cœur
            L->>PP: analyze_batch(lot)
            PP-->>L: list de FileScanResult
        end
        loop as_completed
            L-->>R: résultats d'un lot
            R-->>Out: yield FileScanResult
        end
    end
    R->>R: run_repo_level(inventory)
    R-->>Out: RepoScanResult (findings niveau dépôt)
```

Les détecteurs de niveau dépôt (`LargeAssetDetector`, `VendoredDirDetector`, `DependencyDetector`, `CommittedEnvDetector`) travaillent sur les métadonnées de l'inventaire. Ils sont très légers et tournent dans le processus principal, après l'exploration.

### Outils externes (optionnels)

| Outil | Commande | Hors ligne |
|---|---|---|
| gitleaks | `gitleaks detect --no-git --source <repo> --report-format json --report-path <tmp>/gitleaks.json --no-banner --exit-code 0` | oui |

Détection par `shutil.which` : si gitleaks est absent, il est ignoré sans erreur. Il a un timeout (120 s, le processus est tué au-delà). Ses résultats sont convertis par `parse_gitleaks_report` en `SEC-SECRET` (confiance 0.9, secret masqué) avec la source `EXTERNAL`. Les échecs (lancement, timeout, code de retour) sont rangés dans `ExternalToolRunner.errors` et repris dans la couverture du rapport.

> semgrep était prévu au départ mais n'est pas intégré : ses règles demandent un téléchargement préalable, et les détecteurs maison couvrent déjà les cas du hackathon.

## Tests

- `tests/test_detectors.py` — un positif, un négatif, un cas limite par détecteur (`alt=""`, `.env.example`, placeholders).
- `tests/test_static_analysis.py` — `mini_repo` : chaque défaut planté est trouvé, aucun finding ne vient de `node_modules`, la fausse clé n'apparaît jamais en clair, les modes processus et threads donnent les mêmes résultats, un détecteur qui plante n'arrête pas le scan.
- Mesurer le temps de `scan` sur un dépôt moyen et comparer `--no-processes` au mode processus.

## Critère de fin

- [x] `scan` trouve tous les défauts plantés dans `mini_repo` sur les 3 axes (`--show-hints` affiche aussi les indices).
- [x] Un détecteur qui lève une exception n'arrête pas le scan (erreur comptée dans `FileScanResult.errors`).
- [ ] Fonctionne sous Windows en mode processus (couvert par la CI `windows-latest`, à revérifier sur la machine du jour J).
