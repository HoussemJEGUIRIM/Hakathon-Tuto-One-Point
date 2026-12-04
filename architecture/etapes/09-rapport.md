# Étape 09 : rapport

[← 08 Fusion et priorisation](08-fusion-et-priorisation.md) · [Vue d'ensemble](../README.md)

## 1. Rôle

Cette étape écrit les sorties de l'audit, lisibles par une personne et par une machine. Elle est appelée **trois fois** au cours d'un audit :

1. `stage="tools"`, à la fin de l'étape 03 : un rapport existe donc toujours, même si les agents échouent ensuite.
2. `stage="partial"`, toutes les `report_every_minutes` pendant les auditeurs, et au Ctrl+C.
3. `stage="final"`, à la fin de l'audit.

Caractéristiques :

- **Agent IA :** non. L'étape est déterministe.
- **Détection seule :** le rapport présente des **constats**. La seule remédiation affichée est la **fiche de référence** de la règle. Aucun correctif rédigé par un modèle n'y figure.

## 2. Entrées

| Donnée | Type | Source | Obligatoire |
| --- | --- | --- | --- |
| `found` | `list[Finding]` avec statut | étape 03 (tools), étape 05 (partial) ou étape 08 (final) | oui |
| `meta` | `dict` : `repo`, `date`, `commit`, `base_link`, `log`, `axes`, `engine`, `tools`, `ecoindex`, `threat_model`, `coverage`, `summary`, `exploration`, `variants`, `partial`, `switch` | étapes 01 à 08 | oui |
| `llm.stats()` | appels, cache, échecs, secondes, jetons, coût | couche LLM | non |
| `gpu`, `cfg.footprint` | relevés de puissance, facteurs d'émission | étape 01 | non |
| `audit/data/rgaa_criteria.json` | critères RGAA, pour la déclaration d'accessibilité | dépôt Prisme | oui |

## 3. Sorties

Toutes les sorties vont dans `out_dir = reports/<nom>/`. Chaque appel les **écrase**.

| Fichier | Contenu | Producteur | Lecteur |
| --- | --- | --- | --- |
| `findings.json` | `{meta, findings (kept), to_confirm, rejected}`, chaque constat avec son `id` | `write_all` [`audit/report.py:94`](../../audit/report.py#L94) | banc (`bench/score.py`), outils |
| `findings.sarif` | SARIF 2.1.0, constats `kept` seulement | `sarif()` [`audit/report.py:387`](../../audit/report.py#L387) | GitHub code scanning, IDE |
| `REPORT.md` | synthèse et notes, Top 10, gains rapides, EcoIndex, détail par axe, constats à confirmer, matrice de couverture, empreinte, méthode | `markdown()` [`audit/report.py:108`](../../audit/report.py#L108) | jury, équipe |
| `AUDIT.html` | version accessible, sans script | `html_report.render` [`audit/html_report.py:47`](../../audit/html_report.py#L47) | public |
| `statements/accessibility-statement.md`, `statements/ecodesign-statement.md` | brouillons de déclarations RGAA et RGESN, remplis à partir des constats | `statements.write` [`audit/statements.py:199`](../../audit/statements.py#L199) | propriétaire du site |
| `run.json` | `meta` complet, avec `step`, `duration_s`, `llm` et `footprint` | `write()` [`audit/__main__.py:336`](../../audit/__main__.py#L336) | traçabilité |
| `reports/README.md` | index de tous les rapports | `write_index` [`audit/report.py:413`](../../audit/report.py#L413) (final seulement) | lecteur du dépôt |
| `runs/<nom>/<horodatage>/prompts.jsonl` | un enregistrement par appel au modèle | couche LLM | **preuve que les agents ont travaillé seuls** |
| ~~`patches/<id>.diff`~~ | diff d'un correctif | `write_all` [`audit/report.py:89-93`](../../audit/report.py#L89) | **hors périmètre** (section 9) |

## 4. Code actuel

- `write()` : [`audit/__main__.py:336`](../../audit/__main__.py#L336). Il calcule `footprint`, appelle `report.write_all`, puis écrit `run.json`.
- `write_all()` : [`audit/report.py:84`](../../audit/report.py#L84)
- Top 10 : [`audit/report.py:168-184`](../../audit/report.py#L168). Au plus 2 constats par règle ; chaque constat du modèle compte pour une règle à lui seul.
- Notes par axe : `grade()` [`audit/report.py:20`](../../audit/report.py#L20)
- Regroupement des occurrences au rendu : `_occurrences()` [`audit/report.py:57`](../../audit/report.py#L57)
- Empreinte : `footprint.compute` [`audit/footprint.py:87`](../../audit/footprint.py#L87)

## 5. Diagramme de séquence

```mermaid
sequenceDiagram
    autonumber
    participant M as main()
    participant W as write()
    participant FP as footprint.compute
    participant R as report.write_all
    participant ST as statements.write
    participant H as html_report.render
    participant FS as reports/nom/

    M->>W: found, meta, stage = tools, partial ou final
    W->>W: meta.step, duration_s, llm.stats(), switch
    W->>FP: durée, statistiques LLM, GPU, facteurs
    FP-->>W: Wh, gCO2e, appels, constats trouvés sans modèle
    W->>R: found, meta, out_dir
    R->>R: kept, to_confirm, rejected, triés par sort_key
    R->>FS: findings.json
    R->>FS: findings.sarif
    R->>ST: kept, meta
    ST->>FS: statements/*.md
    R->>R: markdown : bandeau partiel si stage est tools ou partial, ou si meta.partial
    R->>R: Top 10, au plus 2 constats par règle
    R->>FS: REPORT.md
    R->>H: kept, tbc, meta, matrice de couverture
    H->>FS: AUDIT.html
    R-->>W: kept, to_confirm, rejected
    W->>FS: run.json
    opt stage = final
        M->>R: write_index(reports/)
        alt OSError
            R-->>M: ignorée
        else
            R->>FS: reports/README.md
        end
    end
```

## 6. Diagramme de classes

```mermaid
classDiagram
    class Report {
        <<module report>>
        +QUICK_WIN_RULES
        +GRADE_TXT
        +grade(counts) str
        +write_all(findings, meta, out_dir) dict
        +markdown(kept, tbc, rejected, meta) str
        +sarif(kept, meta) dict
        +write_index(reports_dir) Path
        -_occurrences(items, limit)
        +link(f, meta) str
    }
    class HtmlReport {
        <<module html_report>>
        +render(kept, tbc, meta, grade, grade_txt, rows) str
    }
    class Statements {
        <<module statements>>
        +accessibility(kept, meta) str
        +ecodesign(kept, meta) str
        +write(kept, meta, out_dir) list~str~
    }
    class Footprint {
        <<module footprint>>
        +compute(duration_s, llm_stats, backend, gpu, cfg, n_total, n_tools) dict
        +markdown(e) list~str~
    }
    class Coverage {
        +matrix(c, kept) list~dict~
        +markdown(c) list~str~
    }
    class FindingsJson {
        <<fichier>>
        +dict meta
        +list findings
        +list to_confirm
        +list rejected
    }
    class Finding
    Report ..> HtmlReport
    Report ..> Statements
    Report ..> Coverage
    Report ..> Finding
    Report ..> FindingsJson : écrit
    Footprint ..> Report : meta.footprint
```

## 7. Scénarios problématiques

| Scénario | Déclencheur | Comportement | Sortie ou trace | Lot qui l'améliore |
| --- | --- | --- | --- | --- |
| Échec du modèle après l'étape 03 | backend tombé, quota épuisé | le rapport `tools` existe déjà sur disque | rapport complet sans IA | aucun |
| Audit interrompu | Ctrl+C, échéance | rapport `partial` : les constats du modèle **ancrés** passent en `to_confirm`, avec « Not reviewed yet (partial report) » | bandeau « Partial report » avec la raison | aucun |
| Rapport partiel impossible à écrire | `OSError` pendant les auditeurs | consigné, l'audit continue | console | aucun |
| Index impossible à écrire | `OSError` sur `reports/README.md` | ignoré | — | aucun |
| Disque plein ou droits refusés au rapport final | `OSError` dans `write_all` | **non intercepté** : arrêt avec trace ; le dernier rapport `partial` ou `tools` reste | trace Python | à ajouter |
| Changement de backend en cours d'audit | `Fallback` | note en tête du rapport : heure, ancien et nouveau backend, raison ; chaque constat nomme son modèle (`source`) | `meta.switch` | rapports finaux lancés avec `--fallback none` |
| **Top 10 tout en sécurité** | beaucoup de constats critiques en sécurité | aucune place réservée par axe | accessibilité et écoconception reléguées en bas | **G1** : au moins 2 places par axe, Top 3 par axe |
| **Dépendances transitives en tête** | `form-data` et `tar` sur `package.json:1` | elles passent devant la XSS et l'IDOR | Top 10 trompeur | **G1** (une ligne pour toutes les dépendances) et **E2** |
| Références sans lien | `RGAA 7.3`, `CWE-89` en texte brut | — | — | **G2** : `references.url()` |
| Langue | rapport en anglais, public français | — | — | **G3**, décision de l'équipe |
| Pratiques correctes invisibles | site propre (piscine) | le rapport ne liste que des défauts | le jury ne voit pas que l'agent sait distinguer | section « Ce qui est bien fait » (plan, Objectif jury) |
| Fins de ligne | Windows, `core.autocrlf` | fichiers mélangeant LF et CRLF | diffs illisibles | **A** : `.gitattributes` |
| Faux positif restant au rendu final | relecture humaine | on le retire à la main, avec une note, sans relancer | — | plan, étape « Relecture humaine » |

## 8. Lots de PLAN.md concernés

- **G1, G2, G3, G4** : Top 10 par axe, liens vers les critères, langue, chiffres de la page de présentation.
- **E** (une seule ligne de `report.py`) : affichage d'une ligne de dépendance.
- **A** : banc de mesure qui lit `findings.json` (`audit/bench.py`).
- **H** : relance complète. Le livrable est un rapport de mesure dans `bench/results/`.

## 9. Écart avec la cible « détection seule »

| Aujourd'hui | Cible |
| --- | --- |
| `patches/<id>.diff` écrit pour chaque constat qui a un `patch_diff` ([`audit/report.py:89-93`](../../audit/report.py#L89)) | aucun fichier : `patch_diff` reste vide |
| Ligne « **Patches**: N written as diffs… » dans la synthèse ([`:147-152`](../../audit/report.py#L147)) | absente, car le compteur vaut 0 |
| Bloc « Proven patch / Suggested patch » par constat ([`:292-307`](../../audit/report.py#L292)) et lien dans `AUDIT.html` ([`audit/html_report.py:100-104`](../../audit/html_report.py#L100)) | absents |
| Section Méthode : « fixer (patches for serious findings) » ([`audit/report.py:351`](../../audit/report.py#L351)) | « Agents: explorer, auditors, verifier (detection only) » |
| Texte « **Fix** » par constat, avec le Top 10 qui reprend `f.fix` | gardé, mais ce texte vient de la **fiche de référence** de la règle (étape 05, cible). Libellé conseillé : « Reference remediation » |
| `statements.py:192` cite des « proven patches » | phrase à retirer |
