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
auditor/aggregate/severity.py     # SeverityPolicy, DEFAULT_FLOORS, DEFAULT_CEILINGS
auditor/aggregate/consumer.py     # FindingsConsumer : coroutine consommatrice de findings_queue
```

## Diagramme de classes

```mermaid
classDiagram
    class FindingAggregator {
        -list~Finding~ _raw
        +SeverityPolicy policy
        +float report_threshold = 0.5
        +int group_after = 3
        +add(finding)
        +add_many(findings)
        +snapshot() AggregatedFindings
        +__len__() int
        -_same_problem(a, b) bool$
        -_cluster(findings) list$
        -_merge(cluster) Finding$
        -_group(findings) Finding$
    }
    class SeverityPolicy {
        +dict~str,Severity~ floors
        +dict~str,Severity~ ceilings
        +apply(finding) Severity
    }
    class AggregatedFindings {
        +list~Finding~ reported
        +list~Finding~ low_confidence
        +dict counts
        +total int
        +by_axis(axis) list~Finding~
        +top(count) list~Finding~
    }
    class FindingsConsumer {
        +FindingAggregator aggregator
        +Persist persist
        +int received
        +run(queue)
    }
    FindingAggregator --> SeverityPolicy
    FindingAggregator ..> AggregatedFindings
    FindingsConsumer --> FindingAggregator
```

`Persist` est une coroutine `async (list[Finding]) -> None`. L'orchestrateur (étape 07) lui passe une fonction qui écrit les findings bruts dans le checkpoint : l'agrégateur ne connaît pas `CheckpointStore`.

**Principe** : l'agrégateur garde les findings **bruts**, tels que reçus. `snapshot()` recalcule toute la fusion à partir d'une copie **triée** (`_sort_key`, ordre total) : le résultat ne dépend jamais de l'ordre d'arrivée, ce qui rend la reprise exacte.

## Règles de correspondance

Deux findings désignent **le même problème** si :

- même `axis`, même `rule_id` (statique et LLM partagent les identifiants) et même fichier ;
- même ligne, ou lignes à **±2** près **si le LLM est impliqué** (recouvrement des chunks, imprécision du modèle). Deux constats statiques sur des lignes différentes restent deux problèmes distincts.

Cas particuliers :
- sur une même ligne, deux constats de la même source non LLM avec des titres différents restent distincts (par exemple deux avis de vulnérabilité sur un même paquet) ;
- `<AXE>-OTHER` (LLM hors checklist) ne fusionne qu'avec un autre `-OTHER` dont le titre est proche (Jaccard des mots ≥ 0.5) ;
- un finding sans ligne (niveau fichier ou dépôt) ne fusionne qu'avec un autre finding sans ligne.

Les findings bruts sont triés puis groupés par `(axis, rule_id, file)` (`itertools.groupby`) ; la comparaison deux à deux ne se fait qu'à l'intérieur de chaque groupe.

## Fusion

| Champ | Règle |
|---|---|
| `sources` | union (`{STATIC, LLM}`) |
| `confidence` | `max(a, b)`, + 0.15 si les sources sont différentes (plafond 0.98) |
| `severity` | la plus haute du groupe, puis `SeverityPolicy.apply` dans `snapshot()` |
| `title` | celui du statique ou de l'outil externe, sinon celui du constat le plus sûr |
| `evidence` | celle du statique ou de l'outil externe (exacte et déjà masquée), sinon la plus courte |
| `recommendation` | celle du LLM si présente (plus contextuelle), sinon la première disponible |
| `location` | la ligne la plus petite. Les autres vont dans `occurrences` |

## Regroupement

Au-delà de `group_after = 3` constats (après fusion) de même règle dans un même fichier, ils deviennent **un** finding avec la liste `occurrences` et un titre suffixé *« (40 occurrences) »*. Le rapport affiche par exemple *« `index.html` lignes 12, 18, 25… »* (12 lignes au plus).

Exception : `SEC-VULN-DEP`, `SEC-UNPINNED-DEP` et `GREEN-HEAVY-DEP` (`NEVER_GROUPED`) ne sont jamais regroupés, car chaque paquet est un problème distinct.

## Politique de gravité

| Règle | Plancher | Plafond | Raison |
|---|---|---|---|
| `SEC-SECRET`, `SEC-ENV-COMMITTED` | critique | — | Un secret commité est toujours critique |
| `SEC-SQL-INJECTION`, `SEC-CMD-INJECTION` | majeure | — | Le LLM ne peut pas les sous-évaluer |
| `A11Y-HEADINGS` | — | mineure | Le LLM ne peut pas les surévaluer |
| `GREEN-IMG-FORMAT`, `GREEN-THIRD-PARTY` | — | majeure | |
| `*-OTHER` | — | majeure | Sans règle connue, jamais critique |

Ajustement : un finding situé dans `test/`, `tests/`, `__tests__/`, `spec/`, `fixture(s)/` ou `example(s)/` perd un niveau de gravité, **sauf** `SEC-SECRET` et `SEC-ENV-COMMITTED` (`NEVER_DOWNGRADED`).

Les tables sont injectables (`SeverityPolicy(floors=..., ceilings=...)`) pour les tests.

## Seuil de confiance

- `confidence ≥ 0.5` (`report_threshold`) : dans `reported`, donc dans le corps du rapport ;
- `< 0.5` : dans `low_confidence`, en annexe « À vérifier » du rapport, sans entrer dans les comptes.

`counts` contient toujours les 3 axes et les 3 gravités, même à zéro. `top(n)` trie par gravité, puis nombre d'occurrences, puis confiance, puis chemin.

## Concurrence : pourquoi aucun verrou

Tous les producteurs (runner statique, outils externes, workers LLM) écrivent des **listes** de findings dans **une** `asyncio.Queue` (`findings_queue`). **Une seule** coroutine, `FindingsConsumer.run`, la lit et modifie l'agrégateur, jusqu'à la sentinelle `None`. Il n'y a qu'un écrivain et la boucle est mono-thread, donc il n'y a pas d'accès concurrent et pas de verrou.

`snapshot()` construit de nouveaux objets. Le rapport partiel peut l'écrire pendant que l'agrégation continue.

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
        Co->>Ck: persist(findings) → append_findings via to_thread
        Co->>Ag: add_many(findings) (stockage brut)
    end
    Rp->>Ag: snapshot()
    Ag->>Ag: tri, groupby, cluster, merge, group
    Ag->>Ag: SeverityPolicy.apply
    Ag-->>Rp: AggregatedFindings (nouveaux objets)
```

Le checkpoint enregistre les findings **bruts**, avant fusion. À la reprise, on rejoue `add_many` et on retrouve le même état : la fusion est déterministe et ne dépend pas de l'ordre, puisqu'elle est entièrement recalculée dans `snapshot()`.

## Tests

`tests/test_aggregate.py` :

| Cas | Attendu |
|---|---|
| Statique ligne 42 + LLM ligne 43, même règle | 1 finding, sources `{STATIC, LLM}`, confiance augmentée |
| Même règle, lignes 42 et 60 | 2 findings |
| Deux constats statiques sur des lignes voisines | 2 findings |
| Doublons LLM issus de chunks qui se recouvrent | 1 finding |
| 40 `A11Y-IMG-ALT` dans un fichier | 1 finding, 40 occurrences |
| Plusieurs `SEC-VULN-DEP` dans un manifeste | jamais regroupés |
| LLM met `SEC-SQL-INJECTION` en mineure | remonté en majeure |
| `SEC-SECRET` dans `tests/` | reste critique |
| Deux `-OTHER` aux titres proches / éloignés | fusionnés / séparés |
| Mêmes findings dans un autre ordre | même `snapshot()` |
| LLM seul, preuve non vérifiée (0.35) | dans `low_confidence`, hors des comptes |
| Consommateur | écrit le checkpoint puis agrège, s'arrête sur la sentinelle |

## Critère de fin

- [x] Tous les cas ci-dessus passent.
- [ ] Sur `mini_repo` (statique seul), aucun doublon visible.
