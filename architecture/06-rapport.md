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
auditor/report/builder.py        # ReportBuilder
auditor/report/markdown.py       # MarkdownRenderer
auditor/report/json_report.py    # JsonRenderer
auditor/report/masking.py        # SecretMasker
auditor/report/writer.py         # ReportWriter (écriture atomique)
auditor/data/rule_texts.json     # titre et correction types par règle (français)
```

## Diagramme de classes

```mermaid
classDiagram
    class RunMetadata {
        +str repo_name
        +str repo_commit
        +datetime started_at
        +datetime finished_at
        +list~str~ providers_used
        +str model
        +int llm_calls
        +int llm_failures
        +bool partial
        +str partial_reason
    }
    class Coverage {
        +int files_total
        +int files_static_scanned
        +dict chunks_analyzed_by_axis
        +dict chunks_skipped_by_axis
        +list~str~ skipped_dirs
        +list~str~ external_tools
    }
    class AuditReport {
        +RunMetadata meta
        +Coverage coverage
        +AggregatedFindings findings
        +summary_table() dict
    }
    class ReportBuilder {
        +build(snapshot, meta, coverage) AuditReport
    }
    class Renderer {
        <<interface>>
        +str filename
        +render(report) str
    }
    class MarkdownRenderer
    class JsonRenderer
    class SecretMasker {
        +mask(text) str
    }
    class ReportWriter {
        +Path out_dir
        +list~Renderer~ renderers
        +write(report) list~Path~
    }

    Renderer <|.. MarkdownRenderer
    Renderer <|.. JsonRenderer
    MarkdownRenderer --> SecretMasker
    JsonRenderer --> SecretMasker
    ReportBuilder ..> AuditReport
    AuditReport *-- RunMetadata
    AuditReport *-- Coverage
    ReportWriter o-- Renderer
```

## Structure de `AUDIT.md`

```markdown
# Audit — <nom du dépôt>

> Généré par auditor le 04/12 à 16:32 · commit cible a1b2c3d · durée 42 min
> Modèle : qwen3.5:4b (proxy, ollama) · 318 appels LLM
> ⚠ Rapport partiel : échéance atteinte, 41 chunks non analysés (voir Couverture)

## Synthèse
| Axe | Critique | Majeure | Mineure | Total |
|---|---|---|---|---|
| Accessibilité | 0 | 12 | 5 | 17 |
| Sécurité | 3 | 4 | 2 | 9 |
| Green IT | 0 | 6 | 8 | 14 |

## Top 10 des corrections prioritaires
1. [CRITIQUE] SEC-SECRET — Clé AWS commitée — `config/aws.js:12`
...

## Accessibilité
### [MAJEURE] A11Y-IMG-ALT — Images sans texte alternatif (14 occurrences)
- **Fichier** : `public/index.html` lignes 12, 18, 25, …
- **Preuve** :
  ```html
  <img src="logo.png">
  ```
- **Correction** : ajouter un `alt` descriptif, ou `alt=""` si l'image est décorative.
- **Source** : statique + LLM · confiance 0.92 · `A11Y-3f2a91c0`

## Sécurité
...
## Green IT
...
## Couverture et méthodologie
## Limites
## Annexe — À vérifier (confiance faible)
```

Règles de rendu :

- tri dans chaque axe : gravité, puis confiance, puis chemin ;
- le Top 10 mélange les axes, trié par gravité puis par nombre d'occurrences ;
- chaque axe a toujours une section, même vide (*« Aucun problème détecté sur N fichiers analysés »*), car le jury vérifie que les 3 axes sont couverts ;
- les preuves sont dans des blocs de code. Si une preuve contient ```` ``` ````, on utilise une clôture plus longue (````` ```` `````) ;
- les chemins sont relatifs au dépôt cible.

## Masquage des secrets (double sécurité)

Le détecteur masque déjà les secrets (étape 03). `SecretMasker` repasse **sur tout le texte rendu**, preuves, titres et recommandations compris, avec les mêmes motifs. Ainsi, une clé recopiée par le LLM dans une recommandation n'atteint jamais le dépôt rendu.

## Écriture atomique

`ReportWriter.write` rend chaque fichier en mémoire, l'écrit dans `<nom>.tmp`, puis appelle `os.replace` (atomique, Windows compris). L'écriture passe par `asyncio.to_thread`. Un crash pendant l'écriture laisse donc **l'ancienne version intacte**, jamais un fichier tronqué.

Pour un arrêt brutal (Ctrl+C, échéance), une variante `write_sync` sans `await` est appelée depuis le `finally` de l'orchestrateur (étape 07).

## Séquence

```mermaid
sequenceDiagram
    participant Or as Orchestrateur
    participant Ag as FindingAggregator
    participant Bd as ReportBuilder
    participant Wr as ReportWriter
    participant Md as MarkdownRenderer
    participant Js as JsonRenderer
    participant FS as Disque

    Or->>Ag: snapshot()
    Ag-->>Or: AggregatedFindings
    Or->>Bd: build(snapshot, meta, coverage)
    Bd-->>Or: AuditReport
    Or->>Wr: write(report)
    par rendu
        Wr->>Md: render(report)
        Md-->>Wr: texte Markdown masqué
    and
        Wr->>Js: render(report)
        Js-->>Wr: texte JSON masqué
    end
    Wr->>FS: to_thread écrire .tmp puis os.replace
    FS-->>Wr: ok
    Wr-->>Or: chemins écrits
```

## Commit (optionnel)

`--git-commit` : après le rapport **final**, exécute `git add reports/<repo>` puis `git commit -m "audit: <repo>"`, **uniquement** sur ce dossier, et **sans push**. Le push reste une action manuelle et consciente. Désactivé par défaut.

## Tests

- Golden test : `mini_repo` en `--no-llm` donne un `AUDIT.md` comparé à un fichier de référence (dates neutralisées).
- La fausse clé de `mini_repo` n'apparaît nulle part dans `reports/`.
- Un rapport partiel affiche l'avertissement et la liste des chunks non analysés.
- Une preuve contenant ```` ``` ```` garde un Markdown valide.

## Critère de fin

- [ ] `audit --no-llm` produit `AUDIT.md` et `findings.json` avec les 3 axes.
- [ ] Aucun secret en clair dans les sorties.
- [ ] Interrompre pendant l'écriture ne corrompt pas l'ancien rapport.
