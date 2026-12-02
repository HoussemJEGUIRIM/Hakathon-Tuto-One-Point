# Étape 05 — Agrégation des findings

## But

Plusieurs sources (statique, outils externes, LLM sur des chunks qui se recouvrent) signalent souvent **le même problème**. L'agrégateur :

1. **déduplique** les doublons exacts et quasi exacts ;
2. **fusionne** statique et LLM (la confiance monte quand les deux sont d'accord) ;
3. **regroupe** les occurrences répétées (40 images sans `alt` dans un fichier = 1 constat, 40 occurrences) ;
4. **normalise les gravités** selon une politique fixe ;
5. donne à tout moment un **instantané** cohérent pour un rapport partiel.

Fin d'étape : tests unitaires verts. L'agrégateur est du code pur, sans I/O.

## Fichiers

```text
auditor/aggregate/aggregator.py   # FindingAggregator, AggregatedFindings
auditor/aggregate/severity.py     # SeverityPolicy
auditor/aggregate/consumer.py     # coroutine consommatrice de findings_queue
```

## Diagramme de classes

```mermaid
classDiagram
    class FindingAggregator {
        -dict~tuple,Finding~ by_key
        -SeverityPolicy policy
        -float report_threshold
        -int group_after
        +add(finding)
        +add_many(findings)
        +snapshot() AggregatedFindings
        -match(finding) Finding
        -merge(existing, incoming) Finding
    }
    class SeverityPolicy {
        +dict~str,Severity~ floor
        +dict~str,Severity~ ceiling
        +apply(finding) Severity
    }
    class AggregatedFindings {
        +list~Finding~ reported
        +list~Finding~ low_confidence
        +dict counts
        +by_axis(axis) list~Finding~
        +top(n) list~Finding~
    }
    class FindingsConsumer {
        +FindingAggregator aggregator
        +CheckpointStore checkpoint
        +run(findings_queue)
    }
    FindingAggregator --> SeverityPolicy
    FindingAggregator ..> AggregatedFindings
    FindingsConsumer --> FindingAggregator
```

`CheckpointStore` est défini à l'étape 07. Ici, `FindingsConsumer` l'appelle simplement pour écrire chaque finding reçu.

## Règles de correspondance

Deux findings désignent **le même problème** si :

- même `axis` et même `rule_id` (statique et LLM partagent les identifiants) ;
- même fichier ;
- lignes à **±2** près (recouvrement des chunks, imprécision du LLM).

Cas particuliers :
- `<AXE>-OTHER` (LLM hors checklist) ne fusionne qu'avec un autre `-OTHER` dont le titre est proche (Jaccard des mots ≥ 0.5) ;
- les findings de niveau dépôt (sans ligne) se fusionnent par `rule_id` et fichier.

Pour retrouver vite un finding existant, un index `(axis, rule_id, file) → liste triée par ligne` évite un parcours en O(n²).

## Fusion

| Champ | Règle |
|---|---|
| `sources` | union (`{STATIC, LLM}`) |
| `confidence` | `max(a, b)`, + 0.15 si les sources sont différentes (plafond 0.98) |
| `severity` | la plus haute des deux, puis `SeverityPolicy.apply` |
| `evidence` | celle du statique (exacte et déjà masquée), sinon la plus courte qui est vérifiée |
| `recommendation` | celle du LLM si présente (plus contextuelle), sinon le texte type de la règle |
| `location` | la ligne la plus petite. Les autres vont dans `occurrences` |

## Regroupement

Au-delà de `group_after = 3` constats de même règle dans un même fichier, ils deviennent **un** finding avec la liste `occurrences`. Le rapport affiche par exemple *« 40 occurrences : lignes 12, 18, 25… »*.

## Politique de gravité

| Règle | Plancher | Plafond | Raison |
|---|---|---|---|
| `SEC-SECRET`, `SEC-ENV-COMMITTED` | critique | — | Un secret commité est toujours critique |
| `SEC-SQL-INJECTION`, `SEC-CMD-INJECTION` | majeure | — | Le LLM ne peut pas les sous-évaluer |
| `A11Y-HEADINGS` | — | mineure | Le LLM ne peut pas les surévaluer |
| `GREEN-IMG-FORMAT`, `GREEN-THIRD-PARTY` | — | majeure | |
| `*-OTHER` | — | majeure | Sans règle connue, jamais critique |

Ajustement : un finding situé dans `test/`, `tests/`, `__tests__/`, `fixtures/` ou `examples/` perd un niveau de gravité, **sauf** `SEC-SECRET`.

## Seuil de confiance

- `confidence ≥ 0.5` : dans le rapport ;
- `< 0.5` : dans `low_confidence`, en annexe « À vérifier » du rapport, sans entrer dans les comptes.

## Concurrence : pourquoi aucun verrou

Tous les producteurs (runner statique, outils externes, workers LLM) écrivent dans **une** `asyncio.Queue` (`findings_queue`). **Une seule** coroutine, `FindingsConsumer.run`, la lit et modifie l'agrégateur. Il n'y a qu'un écrivain et la boucle est mono-thread, donc il n'y a pas d'accès concurrent et pas de verrou.

`snapshot()` construit une copie. Le rapport partiel peut l'écrire pendant que l'agrégation continue.

```mermaid
sequenceDiagram
    participant St as Runner statique
    participant Wk as Workers LLM
    participant Q as findings_queue
    participant Co as FindingsConsumer
    participant Ck as CheckpointStore
    participant Ag as FindingAggregator
    participant Rp as Rapport partiel

    par producteurs
        St->>Q: put(findings statiques)
    and
        Wk->>Q: put(findings LLM)
    end
    loop jusqu'à la sentinelle de fin
        Co->>Q: get()
        Q-->>Co: lot de findings
        Co->>Ck: append(findings) via to_thread
        Co->>Ag: add_many(findings)
        Ag->>Ag: match puis merge ou insert
        Ag->>Ag: SeverityPolicy.apply
    end
    Rp->>Ag: snapshot()
    Ag-->>Rp: AggregatedFindings (copie)
```

Le checkpoint enregistre les findings **bruts**, avant fusion. À la reprise, on rejoue `add_many` et on retrouve le même état : la fusion est déterministe et ne dépend pas de l'ordre (le seuil de regroupement est appliqué dans `snapshot()`).

## Tests

| Cas | Attendu |
|---|---|
| Statique ligne 42 + LLM ligne 43, même règle | 1 finding, sources `{STATIC, LLM}`, confiance augmentée |
| Même règle, lignes 42 et 60 | 2 findings |
| 40 `A11Y-IMG-ALT` dans un fichier | 1 finding, 40 occurrences |
| LLM met `SEC-SQL-INJECTION` en mineure | remonté en majeure |
| `SEC-SECRET` dans `tests/` | reste critique |
| Mêmes findings dans un autre ordre | même `snapshot()` |
| LLM seul, preuve non vérifiée (0.35) | dans `low_confidence` |

## Critère de fin

- [ ] Tous les cas ci-dessus passent.
- [ ] Sur `mini_repo` (statique seul), aucun doublon visible.
