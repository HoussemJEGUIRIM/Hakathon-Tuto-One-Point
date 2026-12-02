# Étape 03 — Analyse statique (multiprocess)

## But

Détecter **sans LLM** tout ce qui peut l'être par règles. Cette couche :

- couvre les 3 axes même si aucun LLM ne répond ;
- est rapide (quelques secondes) et exécutée **en parallèle sur tous les cœurs** ;
- produit deux sorties :
  - des **findings** fiables (confiance ≥ 0.8), envoyés directement à l'agrégateur ;
  - des **indices** (confiance < 0.5), transmis au LLM pour qu'il les confirme ou les écarte.

Fin d'étape : `python -m auditor scan <repo>` liste les findings statiques, regroupés par axe.

## Fichiers

```text
auditor/detectors/base.py           # Detector, RepoDetector, FileScanResult
auditor/detectors/accessibility.py
auditor/detectors/security.py
auditor/detectors/green.py
auditor/detectors/repo_level.py     # détecteurs sur l'inventaire entier
auditor/detectors/external.py       # gitleaks / semgrep optionnels
auditor/detectors/registry.py       # liste des détecteurs actifs
auditor/detectors/runner.py         # StaticAnalysisRunner (ProcessPool)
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
        +set~FileKind~ kinds
        +applies_to(file) bool
        +detect(file) list~Finding~
    }
    class RepoDetector {
        <<abstract>>
        +str rule_id
        +Axis axis
        +detect(inventory) list~Finding~
    }
    class FileScanResult {
        +str path
        +list~Finding~ findings
        +list~Finding~ hints
        +list~str~ errors
        +float duration_s
    }
    class StaticAnalysisRunner {
        -ProcessPoolExecutor pool
        -int batch_max_files
        -int batch_max_bytes
        +run(files) AsyncIterator~FileScanResult~
        +run_repo_level(inventory) list~Finding~
        +shutdown()
    }
    class ExternalToolRunner {
        +available() list~str~
        +run(root, timeout_s) list~Finding~
    }
    class Registry {
        +file_detectors() list~Detector~
        +repo_detectors() list~RepoDetector~
    }

    Detector <|-- ImgAltDetector
    Detector <|-- FormLabelDetector
    Detector <|-- HeadingOrderDetector
    Detector <|-- HtmlLangDetector
    Detector <|-- ContrastDetector
    Detector <|-- SecretDetector
    Detector <|-- InjectionDetector
    Detector <|-- XssSinkDetector
    Detector <|-- PermissiveConfigDetector
    Detector <|-- ThirdPartyResourceDetector
    Detector <|-- RequestInLoopDetector
    RepoDetector <|-- LargeAssetDetector
    RepoDetector <|-- VendoredDirDetector
    RepoDetector <|-- DependencyDetector
    RepoDetector <|-- CommittedEnvDetector
    StaticAnalysisRunner --> Registry
    StaticAnalysisRunner ..> FileScanResult
    Registry o-- Detector
    Registry o-- RepoDetector
```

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
| `A11Y-CONTRAST` | Règle CSS avec `color` et `background-color` littéraux et un ratio WCAG < 4.5 | majeure |
| `A11Y-FOCUS` | `outline: none` ou `0` sans `:focus-visible` dans le fichier | majeure |

Le HTML est lu avec `html.parser` (bibliothèque standard), tolérant aux erreurs. JSX et Vue sont lus avec des regex : moins précis, donc ces résultats sont marqués comme indices.

### Sécurité (SCRIPT, CONFIG, MARKUP)

| Règle | Détection | Gravité |
|---|---|---|
| `SEC-SECRET` | Motifs connus (AWS `AKIA…`, `-----BEGIN PRIVATE KEY`, JWT, `password=` dans une URL de connexion) et chaînes à forte entropie (Shannon > 4.0) assignées à `key/token/secret/password` | critique |
| `SEC-ENV-COMMITTED` | Fichier `.env` (autre que `.env.example`) présent dans le dépôt | critique |
| `SEC-SQL-INJECTION` | `execute/query` avec concaténation, f-string, template literal ou `%` | critique |
| `SEC-CMD-INJECTION` | `exec`, `child_process.exec`, `os.system`, `subprocess(..., shell=True)` avec variable | critique |
| `SEC-XSS` | `innerHTML =`, `dangerouslySetInnerHTML`, `v-html`, `document.write`, `eval` | majeure |
| `SEC-PERMISSIVE-CONFIG` | `Access-Control-Allow-Origin: *`, `cors()` sans options, `DEBUG = True`, `debug=True` | majeure |
| `SEC-VULN-DEP` | Version listée dans `vulnerable_versions.json` (petite table embarquée, utilisable **hors ligne**) | majeure |
| `SEC-UNPINNED-DEP` | Version `*` ou `latest`, absence de lockfile | mineure |
| `SEC-INSECURE-HTTP` | URL `http://` vers un hôte autre que localhost | mineure |

**Masquage** : un `SEC-SECRET` ne garde jamais le secret en clair. `evidence` contient seulement les 4 premiers caractères suivis de `****`. Le rapport refait ce masquage (étape 06).

### Green IT

| Règle | Détection | Gravité |
|---|---|---|
| `GREEN-HEAVY-ASSET` | Image > 200 Ko (majeure si > 1 Mo), vidéo > 5 Mo | mineure / majeure |
| `GREEN-IMG-FORMAT` | PNG, JPG, BMP ou GIF lourds là où WebP ou AVIF conviendraient | mineure |
| `GREEN-IMG-LAZY` | `<img>` sans `loading="lazy"` ni dimensions | mineure |
| `GREEN-VENDORED` | `node_modules`, `dist` ou `build` commités (taille dans `SkippedDir`) | majeure |
| `GREEN-HEAVY-DEP` | Paquet listé dans `heavy_packages.json` (`moment`, `lodash` complet, `jquery` dans une app React…) | mineure |
| `GREEN-THIRD-PARTY` | Polices Google, scripts tiers (`<script src="https://…">`), trackers | mineure |
| `GREEN-REQUEST-IN-LOOP` | `fetch/axios/requests` dans une boucle, `setInterval` qui interroge le réseau — *indice* | majeure |
| `GREEN-COSTLY-LOOP` | Boucles imbriquées sur les mêmes collections, requête SQL dans une boucle (N+1) — *indice* | mineure |

Les règles marquées *indice* sont trop incertaines en regex. Leur confiance est basse, et le LLM tranche.

## Exécution multiprocess

### Pourquoi des processus

Les regex et le parsing HTML sont du calcul CPU. Avec des threads, le GIL les exécuterait l'un après l'autre. `ProcessPoolExecutor(max_workers=max(1, os.cpu_count() - 1))` utilise vraiment tous les cœurs et en laisse un à la boucle async et à Ollama.

### Lots

Envoyer un fichier à un processus a un coût (sérialisation). Les fichiers sont regroupés en **lots** d'au plus 25 fichiers ou 2 Mo. Chaque lot est traité par la fonction **de niveau module** :

```python
def analyze_batch(files: list[SourceFile]) -> list[FileScanResult]:
    detectors = registry.file_detectors()     # chargé une fois par processus (cache module)
    ...                                       # try/except par fichier ET par détecteur
```

### Contraintes Windows (`spawn`)

- Sous Windows, chaque processus **réimporte** le module. Le lancement doit donc être protégé par `if __name__ == "__main__":` dans `auditor/__main__.py`.
- Les détecteurs sont des classes de niveau module, sans état. On ne passe aux processus que des `SourceFile` (pydantic, picklable).
- Le pool est créé **une seule fois** par exécution, car démarrer un processus sous Windows coûte environ 100 à 300 ms.
- Option `--no-processes` : même runner avec un `ThreadPoolExecutor`, pour déboguer (points d'arrêt, traces lisibles).

### Séquence

```mermaid
sequenceDiagram
    participant Src as iter_files
    participant R as StaticAnalysisRunner
    participant L as Event loop
    participant PP as ProcessPool
    participant Ext as ExternalToolRunner
    participant Out as Consommateurs

    par outils externes en parallèle
        R->>Ext: run(root)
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
    R-->>Out: findings niveau dépôt
```

Les détecteurs de niveau dépôt (`LargeAssetDetector`, `VendoredDirDetector`, `DependencyDetector`, `CommittedEnvDetector`) travaillent sur les métadonnées de l'inventaire. Ils sont très légers et tournent dans le processus principal, après l'exploration.

### Outils externes (optionnels)

| Outil | Commande | Hors ligne |
|---|---|---|
| gitleaks | `gitleaks detect --no-git -s <repo> -f json -r -` | oui |
| semgrep | `semgrep --config <règles locales> --metrics off --json <repo>` | oui, si les règles sont téléchargées avant |

Détection par `shutil.which` : si l'outil est absent, il est ignoré sans erreur. Chaque outil a un timeout (120 s). Ses résultats sont convertis en `Finding` avec la source `EXTERNAL`.

## Tests

- Tests unitaires par détecteur sur de petits extraits : un positif, un négatif, un cas limite (`alt=""`, `.env.example`).
- `mini_repo` : chaque défaut planté est trouvé, et aucun finding ne vient de `node_modules`.
- Masquage : aucun `SEC-SECRET` ne contient la fausse clé en clair.
- Les modes processus et threads donnent les mêmes résultats sur `mini_repo`.
- Mesurer le temps de `scan` sur un dépôt moyen et comparer `--no-processes` au mode processus.

## Critère de fin

- [ ] `scan` trouve tous les défauts plantés dans `mini_repo` sur les 3 axes.
- [ ] Un détecteur qui lève une exception n'arrête pas le scan (erreur comptée dans `FileScanResult.errors`).
- [ ] Fonctionne sous Windows en mode processus.
