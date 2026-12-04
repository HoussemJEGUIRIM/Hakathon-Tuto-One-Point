# Étape 06 — Rapport

## But

Produire le livrable jugé : un rapport **lisible par le jury** et un export **exploitable par une machine**, écrits dans `reports/<nom-du-dépôt>/` et commités.

- `AUDIT.md` : synthèse, priorités, détail par axe et gravité, couverture, limites ;
- `findings.json` : tous les findings, avec métadonnées d'exécution ;
- le rapport peut être **partiel** (échéance, crash). Il le dit clairement.

Fin d'étape : `python -m auditor audit <repo> --no-llm` produit un rapport complet issu de l'analyse statique. **C'est le premier livrable utilisable** : on peut le commiter dès le début du jour J.

## Fichiers

```text
auditor/report/models.py         # AuditReport, RunMetadata, Coverage
auditor/report/renderers.py      # Renderer (Protocol), MarkdownRenderer, JsonRenderer, SecretMasker, code_block
auditor/report/writer.py         # ReportWriter (écriture atomique), atomic_write, git_commit_reports
```

Il n'y a pas de `ReportBuilder` séparé : l'orchestrateur assemble l'`AuditReport` (`AuditPipeline._build_report`, étape 07) à partir de l'instantané de l'agrégateur et de son propre état. Les titres et corrections viennent des détecteurs (en français) ou du LLM, pas d'une table de textes.

## Diagramme de classes

```mermaid
classDiagram
    class RunMetadata {
        +str repo_name
        +str repo_path
        +str|None repo_commit
        +datetime started_at
        +datetime finished_at
        +list~str~ providers_used
        +str model
        +int llm_calls
        +int llm_failures
        +bool partial
        +str partial_reason
        +duration_s float
    }
    class Coverage {
        +int files_total
        +int files_static_scanned
        +dict chunks_analyzed_by_axis
        +dict chunks_skipped_by_axis
        +list~str~ skipped_items
        +list~str~ skipped_dirs
        +list~str~ external_tools
        +list~str~ errors
        +bool llm_enabled
    }
    class AuditReport {
        +RunMetadata meta
        +Coverage coverage
        +AggregatedFindings findings
    }
    class Renderer {
        <<interface>>
        +str filename
        +render(report) str
    }
    class MarkdownRenderer {
        +filename = "AUDIT.md"
    }
    class JsonRenderer {
        +filename = "findings.json"
    }
    class SecretMasker {
        +mask(text) str
    }
    class ReportWriter {
        +Path out_dir
        +list~Renderer~ renderers
        +write(report) list~Path~
        +write_sync(report) list~Path~
    }

    Renderer <|.. MarkdownRenderer
    Renderer <|.. JsonRenderer
    MarkdownRenderer --> SecretMasker
    JsonRenderer --> SecretMasker
    AuditReport *-- RunMetadata
    AuditReport *-- Coverage
    ReportWriter o-- Renderer
    ReportWriter ..> AuditReport
```

## Structure de `AUDIT.md`

```markdown
# Audit — <nom du dépôt>

> Généré par auditor le 04/12/2026 à 16:32 · commit cible `a1b2c3d` · durée 42 min
> Modèle : gemini-3.6-flash (gemini, proxy) · 318 appels LLM
> ⚠ Rapport partiel : échéance atteinte, 41 morceaux de code non analysés par le LLM (voir Couverture)

## Synthèse
| Axe | Critique | Majeure | Mineure | Total |
|---|---|---|---|---|
| Accessibilité | 0 | 12 | 5 | 17 |
| Sécurité | 3 | 4 | 2 | 9 |
| Green IT | 0 | 6 | 8 | 14 |

## Corrections prioritaires
1. [CRITIQUE] SEC-SECRET — Clé AWS commitée — `config/aws.js:12`
...

## Accessibilité
### [MAJEURE] A11Y-IMG-ALT — Images sans texte alternatif (14 occurrences)
- **Emplacement** : `public/index.html` lignes 12, 18, 25, …
- **Preuve** :
  ```html
  <img src="logo.png">
  ```
- **Correction** : ajouter un `alt` descriptif, ou `alt=""` si l'image est décorative.
- **Source** : LLM + statique · confiance 0.92 · `A11Y-3f2a91c0`

## Sécurité
...
## Green IT
...
## Couverture et méthodologie
## Limites
## Annexe — À vérifier (confiance faible)
```

Règles de rendu :

- tri dans chaque axe : gravité, puis fichier, puis ligne, puis règle (ordre de `snapshot()`) ;
- les « Corrections prioritaires » (10 au plus) mélangent les axes, triées par gravité puis nombre d'occurrences, puis confiance (`AggregatedFindings.top`) ;
- chaque axe a toujours une section, même vide (*« Aucun problème détecté sur les N fichiers analysés. »*), car le jury vérifie que les 3 axes sont couverts ;
- les preuves sont dans des blocs de code dont le langage vient de l'extension du fichier. Si une preuve contient ```` ``` ````, `code_block` utilise une clôture plus longue (````` ```` `````) ;
- au plus 12 lignes d'occurrences affichées, puis `…` ; au plus 50 morceaux non analysés et 30 erreurs listés ;
- la section « Couverture et méthodologie » donne les fichiers inventoriés et analysés, les morceaux LLM analysés et non analysés par axe, les outils externes et les dossiers non lus ; « Limites » rappelle ce que l'outil ne garantit pas, puis les erreurs rencontrées ;
- les chemins sont relatifs au dépôt cible.

`findings.json` est le `model_dump(mode="json")` complet de l'`AuditReport` (`meta`, `coverage`, `findings.reported`, `findings.low_confidence`, `findings.counts`), chaque finding avec son `id` calculé.

## Masquage des secrets (double sécurité)

Le détecteur masque déjà les secrets (étape 03), et le parser LLM aussi (étape 04). `SecretMasker` (qui appelle `mask_secrets`) repasse **sur tout le texte rendu** : le Markdown entier, et chaque chaîne du JSON **avant** sérialisation (une fois échappés en `\"`, les guillemets ne correspondraient plus aux motifs). Ainsi, une clé recopiée par le LLM dans une recommandation n'atteint jamais le dépôt rendu.

## Écriture atomique

`atomic_write` écrit dans `<nom>.tmp` (UTF-8, fins de ligne LF), puis appelle `os.replace` (atomique, Windows compris). `ReportWriter.write_sync` rend et écrit chaque fichier ; `ReportWriter.write` l'exécute dans un thread (`asyncio.to_thread`). Un crash pendant le rendu ou l'écriture laisse donc **l'ancienne version intacte**, jamais un fichier tronqué.

Pour un Ctrl+C, `write_sync` (sans `await`) est appelée depuis le bloc `except CancelledError` de l'orchestrateur (étape 07), où un `await` ne serait pas sûr.

## Séquence

```mermaid
sequenceDiagram
    participant Or as Orchestrateur
    participant Ag as FindingAggregator
    participant Wr as ReportWriter
    participant Md as MarkdownRenderer
    participant Js as JsonRenderer
    participant FS as Disque

    Or->>Ag: snapshot()
    Ag-->>Or: AggregatedFindings
    Or->>Or: _build_report(snapshot, RunMetadata, Coverage)
    Or->>Wr: write(report)
    Wr->>Wr: to_thread(write_sync)
    loop pour chaque renderer
        Wr->>Md: render(report)
        Md-->>Wr: texte Markdown masqué
        Wr->>FS: AUDIT.md.tmp puis os.replace
        Wr->>Js: render(report)
        Js-->>Wr: texte JSON masqué
        Wr->>FS: findings.json.tmp puis os.replace
    end
    Wr-->>Or: chemins écrits
```

## Commit (optionnel)

`--git-commit` : après le rapport (final ou partiel), `git_commit_reports` exécute `git add -- reports/<repo>` puis `git commit -m "audit: <repo>" -- reports/<repo>`, **uniquement** sur ce dossier, et **sans push**. Le push reste une action manuelle et consciente. Désactivé par défaut. Le statut (« rapport commité (pense à pousser avant 17h) » ou la raison de l'échec) est affiché à la fin.

## Tests

`tests/test_report.py` :

- structure du Markdown (synthèse, 3 sections d'axe, couverture, limites) et JSON complet ;
- la fausse clé n'apparaît dans aucune sortie ;
- un rapport partiel affiche l'avertissement et la liste des morceaux non analysés ; occurrences et annexe « À vérifier » ;
- une preuve contenant ```` ``` ```` garde un Markdown valide ;
- écriture atomique : un rendu qui échoue laisse l'ancien rapport intact ; `--git-commit` ne commite que le dossier du rapport.

## Critère de fin

- [x] `audit --no-llm` produit `AUDIT.md` et `findings.json` avec les 3 axes.
- [x] Aucun secret en clair dans les sorties.
- [x] Interrompre pendant l'écriture ne corrompt pas l'ancien rapport.
