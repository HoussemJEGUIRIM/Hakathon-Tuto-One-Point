# Étape 08 : fusion et priorisation

[← 07 Variantes](07-variantes.md) · [Vue d'ensemble](../README.md) · [09 Rapport →](09-rapport.md)

## 1. Rôle

Cette étape réunit les constats des règles et outils (étape 03) et ceux du modèle qui ont passé la vérification (étapes 05 à 07). Elle fait trois choses :

- elle **fusionne les doublons** (même problème au même endroit) ;
- elle ajuste les **sévérités** selon le modèle de menace ;
- elle **trie** les constats par gravité, puis calcule la **couverture** et l'état « partiel » du rapport.

Le Top 10 lui-même est choisi au rendu, à l'étape 09.

- **Agent IA :** non. L'étape est déterministe.
- **Détection seule :** oui. Elle ne fait que réordonner et regrouper des constats.

## 2. Entrées

| Donnée | Type | Source | Obligatoire |
| --- | --- | --- | --- |
| `found` | `list[Finding]` des règles et outils | étape 03 | oui |
| `llm_found` | `list[Finding]` du modèle, variantes comprises, avec leur statut | étapes 05, 06 et 07 | non |
| `tm` | modèle de menace | étape 03 | oui |
| `auditor.COVERAGE` | `dict` | étape 05 | non |
| `meta.tools`, `zst` | `dict` | étape 03 | oui |

## 3. Sorties

| Donnée | Type | Consommateur | Fichier écrit |
| --- | --- | --- | --- |
| `merged` | `list[Finding]` : `dedupe(found + constats du modèle non rejetés)` suivi des constats rejetés | étape 09 | — |
| `meta.threat_model.adjusted` | `{raised, lowered}`, cumulé avec l'étape 03 | rapport | `run.json` |
| `Finding.severity_note` | `"Raised/Lowered from X by the threat model: …"` | rapport | `findings.json` |
| `meta.coverage` | `dict` : fichiers lus par les règles et par le modèle, outils, éléments, faits, matrice | rapport (section couverture) | `run.json` |
| `meta.partial` | `str` ou absent : raison pour laquelle le rapport est partiel | rapport (bandeau en tête) | `run.json`, `REPORT.md` |

## 4. Code actuel

- Orchestration : [`audit/__main__.py:281-295`](../../audit/__main__.py#L281)
- `dedupe()` : [`audit/findings.py:72`](../../audit/findings.py#L72), avec `key()` en [`:46`](../../audit/findings.py#L46), `EQUIVALENT` en [`:68`](../../audit/findings.py#L68) et `sort_key()` en [`:63`](../../audit/findings.py#L63)
- `threat.adjust()` : [`audit/threat.py:76`](../../audit/threat.py#L76). Les secrets n'y sont jamais ajustés (`NEVER`, ainsi que la source gitleaks).
- `coverage.compute()` : [`audit/coverage.py:21`](../../audit/coverage.py#L21) ; `coverage.matrix()` : [`:238`](../../audit/coverage.py#L238)

## 5. Diagramme de séquence

```mermaid
sequenceDiagram
    autonumber
    participant M as main()
    participant D as dedupe
    participant TH as threat.adjust
    participant CV as coverage.compute
    participant FIX as add_fixes et proof.prove

    M->>M: séparer llm_found : non rejetés et rejetés
    M->>D: found + constats du modèle non rejetés
    loop chaque Finding, trié par fichier puis ligne
        D->>D: k = axe, famille de règle, fichier, ligne
        opt hors accessibilité, source différente
            D->>D: tolérer une ligne d'écart : instruction sur deux lignes
        end
        alt clé déjà vue
            D->>D: garder le plus sévère, joindre les sources par +, unir les références
        else
            D->>D: nouvelle entrée
        end
    end
    D->>D: retirer les paires EQUIVALENT, par exemple heading-h1 et heading-order
    D-->>M: constats triés par sévérité, axe, fichier, ligne
    M->>M: merged = dédupliqués + rejetés, ces derniers gardés pour la traçabilité
    M->>TH: merged, tm
    loop chaque Finding sans severity_note, hors secrets et gitleaks
        alt sécurité ou green dans un chemin d'outillage de dev
            TH->>TH: baisser d'un niveau
        else données personnelles et règle sensible
            TH->>TH: monter d'un niveau
        end
    end
    TH-->>M: raised, lowered
    rect rgb(255, 235, 235)
    Note over M,FIX: Hors du périmètre des agents : correcteur et preuve.<br/>Sans effet avec --no-fix.
    M->>FIX: add_fixes(merged), puis prove(merged)
    end
    M->>CV: inv, COVERAGE, tools, axes, zst
    CV-->>M: meta.coverage
    alt COVERAGE.stopped commence par deadline
        M->>M: meta.partial = deadline, N chunks sur M lus
    else des constats portent Not reviewed: deadline reached
        M->>M: meta.partial = N constats du modèle sans second avis
    end
```

## 6. Diagramme de classes

```mermaid
classDiagram
    class Findings {
        <<module findings>>
        +AXES
        +SEVERITIES
        +SEV_RANK
        +EQUIVALENT
        +sort_key(f) tuple
        +dedupe(findings) list~Finding~
    }
    class Finding {
        +str axis
        +str rule
        +str file
        +int line
        +str severity
        +str source
        +list references
        +str severity_note
        +str status
        +key() tuple
    }
    class Threat {
        <<module threat>>
        +NEVER
        +PERSONAL_RULES
        +DEV_PATH
        +model(inv) ThreatModel
        +adjust(findings, tm) dict
    }
    class ThreatModel {
        +str kind
        +int routes
        +bool authentication
        +list personal_fields
        +bool personal_data
    }
    class Coverage {
        <<module coverage>>
        +ROWS
        +compute(inv, ai, tools, axes, tests) dict
        +matrix(c, kept) list~dict~
        +markdown(c) list~str~
    }
    Findings ..> Finding
    Threat ..> ThreatModel
    Threat ..> Finding : severity, severity_note
    Coverage ..> Finding
```

## 7. Scénarios problématiques

| Scénario | Déclencheur | Comportement | Sortie ou trace | Lot qui l'améliore |
| --- | --- | --- | --- | --- |
| **Doublon entre une règle et le modèle** | `green.select-star` (règle) et « Excess data in SQL query » (`green.llm`) sur la même ligne | familles de règles différentes, donc pas de fusion | deux constats pour un seul défaut | **V4** : même fichier, ligne à ±2, même famille, et le texte du modèle passe dans `detail` |
| Doublon entre deux constats du modèle | même CWE, lignes voisines | pas de fusion sur `main` | IDOR signalée deux fois | déjà fait sur une autre branche (« Déjà fait », point 3) |
| Instruction sur deux lignes | deux sources différentes sur les lignes n et n+1 | fusion, sauf en accessibilité | — | aucun |
| Deux règles équivalentes | `a11y.link-name` et `a11y.img-alt` sur le même élément | on garde la première | — | aucun |
| Constat rejeté | `status = rejected` | **conservé**, hors fusion, pour la traçabilité | `findings.json → rejected` | aucun |
| Sévérité ajustée à tort | un fichier sous `scripts/` qui est en réalité servi | baissée d'un niveau au plus, une seule fois | `severity_note` | aucun |
| Secret dans un outil de dev | `.github/` contient une clé | **jamais** ajusté (`NEVER`) | reste critique | aucun |
| **Top 10 déséquilibré** | 10 constats sur 10 en sécurité, dépendances transitives en tête | le tri ne réserve aucune place par axe | voir [étape 09](09-rapport.md) | **G1** |
| Dépendance placée sur le lockfile | osv donne la ligne du lockfile | le constat garde cette ligne | non compté par le banc | **E1, E2** |
| Échéance atteinte pendant l'audit | `COVERAGE.stopped` ou constats non revus | `meta.partial` renseigné | bandeau « Partial report » | aucun |
| Ctrl+C pendant la fusion | `KeyboardInterrupt` | rapport partiel avec les constats du modèle ancrés, en `to_confirm` | code de sortie 130 | aucun |

## 8. Lots de PLAN.md concernés

- **V4** : fusion des doublons entre une règle et le modèle (`same_problem`).
- **D1** : rattacher un constat du modèle au constat de règle qui porte sur le même paramètre (`merge_related`, prévu, pas encore sur `main`).
- **E3** : regrouper les dépendances par paquet et par manifeste (`key()`).
- **G1** : la priorisation par axe se fait au rendu (étape 09).

## 9. Écart avec la cible « détection seule »

| Aujourd'hui | Cible |
| --- | --- |
| `verifier.add_fixes(merged, …)` et `meta["patches"] = proof.prove(merged, …)` ([`audit/__main__.py:285-286`](../../audit/__main__.py#L285)) sont appelés entre la fusion et la couverture | retirés de la séquence. Avec `--no-fix`, `add_fixes` ne sélectionne rien et `prove` renvoie `{proven: 0, proposed: 0}` |
| `dedupe` recopie `patch` et `patch_explanation` d'un doublon vers le constat gardé ([`audit/findings.py:94-96`](../../audit/findings.py#L94)) | sans objet : ces champs restent vides |
