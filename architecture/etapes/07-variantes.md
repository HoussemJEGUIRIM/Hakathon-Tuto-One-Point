# Étape 07 : chasse aux variantes

[← 06 Vérificateur](06-verificateur.md) · [Vue d'ensemble](../README.md) · [08 Fusion et priorisation →](08-fusion-et-priorisation.md)

## 1. Rôle

Un développeur qui écrit une fois `db.query("SELECT ... " + req.params.id)` l'a souvent écrit ailleurs aussi. Or les auditeurs n'ont peut-être pas tout lu, à cause du plafond d'appels ou du budget de temps.

Pour chaque constat du modèle **confirmé** (`kept`, confiance `high`), cette étape cherche donc les lignes semblables dans les fichiers de même nature. Chaque candidat repasse ensuite par le [vérificateur](06-verificateur.md), comme tout constat du modèle.

- **Agent IA :** non. La recherche est déterministe : comparaison textuelle après masquage des chaînes et des nombres. Seule la revérification des candidats appelle le modèle (étape 06).
- **Détection seule :** l'étape produit de nouveaux **constats localisés**, jamais de correction.

## 2. Entrées

| Donnée | Type | Source | Obligatoire |
| --- | --- | --- | --- |
| `found + llm_found` | `list[Finding]` | étapes 03, 05 et 06 | oui |
| Graines | constats avec `source` en `llm…`, `status == "kept"`, `confidence == "high"`, une ligne, un extrait d'au moins 15 caractères, et qui ne sont pas eux-mêmes des variantes | filtrées dans `hunt()` | — |
| `inv` | `Inventory` : fichiers de nature `script`, `jsx`, `python`, `backend` ou `markup`, hors tests et hors fichiers minifiés | étape 02 | oui |
| `ag.variants` | `bool` | `config.toml` | non, vrai par défaut |
| `ag.variants_per_finding` | `int` | `config.toml` (absent du fichier, valeur par défaut dans le code) | non, 5 |
| `ag.variants_max` | `int` | `config.toml` | non, 20 |

## 3. Sorties

| Donnée | Type | Consommateur | Fichier écrit |
| --- | --- | --- | --- |
| `var` | `list[Finding]` : copies de la graine avec un autre `file`, une autre `line` et un autre `snippet` masqué, confiance `medium`, `detail` qui commence par « Same code as `<fichier>:<ligne>` (variant of a confirmed finding). » | étape 06 (revérification), puis ajout à `llm_found` | aucun |
| `meta.variants` | `{candidates, kept}` | rapport | `run.json` |

## 4. Code actuel

- Orchestration : [`audit/__main__.py:275-280`](../../audit/__main__.py#L275)
- `hunt()` : [`audit/agents/variants.py:36`](../../audit/agents/variants.py#L36)
- `anchor_token()` : [`audit/agents/variants.py:29`](../../audit/agents/variants.py#L29)
- `norm()` : [`audit/agents/variants.py:25`](../../audit/agents/variants.py#L25)

## 5. Diagramme de séquence

```mermaid
sequenceDiagram
    autonumber
    participant M as main()
    participant H as variants.hunt
    participant INV as Inventory
    participant V as verifier.verify
    participant L as LLM

    alt agents.variants = false
        M->>M: étape sautée
    else
        M->>H: found + llm_found, inv, ag
        H->>H: graines : llm, kept, confiance high, extrait d'au moins 15 caractères
        H->>INV: fichiers de code, hors tests et minifiés
        loop chaque graine
            H->>H: tok = anchor_token(extrait), par exemple query ou innerHTML
            alt tok de moins de 3 caractères
                H->>H: graine ignorée
            else
                loop chaque fichier de même nature, script et jsx étant compatibles
                    loop chaque ligne
                        alt tok absent, ou ligne déjà prise à ±1
                            H->>H: suivante
                        else similarité après norm() inférieure à 0,75
                            H->>H: suivante
                        else
                            H->>H: copie de la graine : file, line, snippet masqué, confiance medium
                        end
                        opt 5 par graine ou 20 au total atteints
                            H->>H: arrêt
                        end
                    end
                end
            end
        end
        H-->>M: var, nombre de graines
        opt var non vide
            M->>V: verify(var) : ancrage, exclusions, second avis
            V->>L: verifier/fichier:ligne
            L-->>V: verdict
            V-->>M: var avec statut
            M->>M: llm_found.extend(var), meta.variants
        end
    end
```

## 6. Diagramme de classes

```mermaid
classDiagram
    class VariantHunt {
        <<module agents/variants>>
        +CODE_KINDS set
        +norm(line) str
        +anchor_token(snippet) str
        +hunt(findings, inv, cfg) tuple~list~Finding~, int~
    }
    class Finding {
        +str file
        +int line
        +str snippet
        +str confidence
        +str detail
        +str source
    }
    class Inventory
    class Verifier {
        +verify(findings, inv, llm, cfg)
    }
    VariantHunt ..> Inventory : lit
    VariantHunt ..> Finding : graine, puis copies via dataclasses.replace
    Verifier ..> Finding : revérifie les copies
```

## 7. Scénarios problématiques

| Scénario | Déclencheur | Comportement | Sortie ou trace | Lot qui l'améliore |
| --- | --- | --- | --- | --- |
| Aucune graine | pas de constat du modèle confirmé à confiance `high` (par exemple avec `--no-verify`, où la confiance reste `medium`) | rien n'est produit | `meta.variants` absent | aucun |
| Explosion du nombre de candidats | motif très courant (`res.send(`) | plafonds de 5 par graine et 20 au total | log « variant hunt: N similar place(s) » | aucun |
| Ressemblance trompeuse | même appel, mais une donnée sûre (constante, requête préparée) | le candidat repasse par l'ancrage et le second avis | `rejected` ou `to_confirm` | aucun |
| Variante d'une variante | une copie confirmée sert de graine | exclue : « variant of » est déjà dans le `detail` | — | aucun |
| Doublon avec un constat existant | ligne déjà signalée, ou voisine à ±1 | ignorée | — | aucun |
| Graine fausse confirmée | un faux positif confirmé par le second avis | ses variantes héritent de l'erreur | plusieurs faux positifs | **V1** et **D2** : un meilleur second avis |
| Code de test | ressemblance dans `tests/` | fichiers de test exclus | — | aucun |
| Échéance | `--deadline` proche | la recherche elle-même est rapide ; la revérification marque les candidats « Not reviewed » | `to_confirm` | aucun |

## 8. Lots de PLAN.md concernés

Aucun lot ne modifie cette étape. Elle profite indirectement de **V1** (moins de graines rejetées à tort) et de **D3** (identifiants de règle plus justes, qui se propagent aux copies).

## 9. Écart avec la cible « détection seule »

| Aujourd'hui | Cible |
| --- | --- |
| Les copies vident `patch`, `patch_explanation` et `patch_diff` ([`audit/agents/variants.py:61`](../../audit/agents/variants.py#L61)), mais **gardent le `fix`** de la graine, qui peut avoir été rédigé par le modèle | le `fix` de la graine est déjà la remédiation de référence de la règle (étape 05, cible), donc la copie n'hérite d'aucune correction du modèle |
