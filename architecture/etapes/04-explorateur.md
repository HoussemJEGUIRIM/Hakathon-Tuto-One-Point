# Étape 04 : explorateur (agent)

[← 03 Règles et outils](03-regles-et-outils.md) · [Vue d'ensemble](../README.md) · [05 Auditeurs →](05-auditeurs.md)

## 1. Rôle

L'explorateur parcourt le dépôt en quelques actions de lecture : lister un dossier, lire un fichier, chercher un mot. À partir de là, il résume le projet, nomme les technologies employées et propose l'**ordre de lecture** des fichiers pour les auditeurs.

Il ne signale aucun défaut et ne propose aucune correction. Il oriente seulement l'étape 05.

- **Agent IA :** oui.
- **Détection seule :** l'explorateur ne produit ni finding ni correctif, seulement un plan de lecture.

## 2. Entrées

| Donnée | Type | Source | Obligatoire |
| --- | --- | --- | --- |
| `inv` | `Inventory` | étape 02 | oui |
| `llm` | backend (interface `complete_json`) | étape 02 | oui (sinon ordre déterministe) |
| `agents.explorer` | `bool` (désactivé par `--no-explorer`) | étape 01 | non, `true` par défaut |
| `agents.explorer_steps` | `int` | `config.toml` | non, 5 par défaut |
| `agents.deadline_ts`, `deadline_reserve_minutes` | `float` | étape 01 | non |

## 3. Sorties

| Donnée | Type | Consommateur | Fichier écrit |
| --- | --- | --- | --- |
| `expl.priority_files` | `list[str]` : choix du modèle validés contre l'inventaire, complétés par l'ordre déterministe | étape 05 (`plan_tasks`) | aucun |
| `expl.summary` | `str` : 3 à 5 phrases | rapport (`meta.summary`) | `run.json`, `REPORT.md` |
| `expl.technologies` | `list[str]`, au plus 10 | rapport | `run.json` |
| `expl.risk_areas` | `list[str]`, au plus 8 | **personne aujourd'hui** (lot D5) | `run.json` |
| `expl.steps` | `list[{action, argument, goal}]` | traçabilité | `run.json` |
| `expl.source` | `"deterministic"` ou `"agent (<label>)"` | rapport | `run.json` |
| Journal des appels | `explorer/step-N`, `explorer/summary` | preuve de travail autonome | `runs/.../prompts.jsonl` |

## 4. Code actuel

- Orchestration : [`audit/__main__.py:254-266`](../../audit/__main__.py#L254)
- `Explorer.run()` : [`audit/agents/explorer.py:86`](../../audit/agents/explorer.py#L86)
- Outils en lecture seule : `_safe` [`:46`](../../audit/agents/explorer.py#L46), `list_dir` [`:54`](../../audit/agents/explorer.py#L54), `read_file` [`:64`](../../audit/agents/explorer.py#L64), `grep` [`:70`](../../audit/agents/explorer.py#L70)
- Repli sans modèle : `deterministic_priority()` [`audit/agents/explorer.py:21`](../../audit/agents/explorer.py#L21)
- Prompts : `SYSTEM_EXPLORE`, `EXPLORE_STEP_SCHEMA` et `EXPLORE_FINAL_SCHEMA` dans [`audit/prompts.py:259-288`](../../audit/prompts.py#L259)

## 5. Diagramme de séquence

```mermaid
sequenceDiagram
    autonumber
    participant M as main()
    participant X as Explorer
    participant DP as deterministic_priority
    participant L as LLM complete_json
    participant T as Outils lecture seule
    participant INV as Inventory

    alt échéance proche : maintenant > deadline - 2 x réserve
        M->>DP: inv
        DP-->>M: priority_files, source=deterministic
    else --no-explorer
        M->>DP: inv
        DP-->>M: priority_files, source=deterministic
    else explorateur actif
        M->>X: Explorer(inv, llm, steps).run()
        X->>DP: ordre de repli
        DP-->>X: prio
        loop step = 1..max_steps (5)
            X->>L: SYSTEM_EXPLORE, arbre + 4 dernières observations, EXPLORE_STEP_SCHEMA
            alt réponse None (échec après nouvelles tentatives)
                L-->>X: None
                X->>X: sortir de la boucle
            else action = done
                L-->>X: done
                X->>X: sortir de la boucle
            else list_dir, read_file ou grep
                L-->>X: action, argument, goal
                X->>T: action(argument)
                T->>INV: lecture confinée au dépôt, secrets masqués
                alt chemin hors du dépôt ou fichier absent
                    T-->>X: "Folder not found." ou "File not found or binary."
                else
                    T-->>X: observation (60 lignes ou 25 résultats au plus)
                end
            end
        end
        X->>L: résumé final, EXPLORE_FINAL_SCHEMA
        alt réponse None
            L-->>X: None
            X-->>M: résultat déterministe
        else
            L-->>X: summary, technologies, priority_files, risk_areas
            X->>INV: filtrer priority_files sur les chemins connus
            X-->>M: priorités du modèle + reste de l'ordre déterministe
        end
    end
    M->>M: meta.summary, meta.exploration
```

## 6. Diagramme de classes

```mermaid
classDiagram
    class Explorer {
        +Inventory inv
        +llm
        +int max_steps
        -_safe(arg) Path
        +list_dir(arg) str
        +read_file(arg) str
        +grep(arg) str
        +run() ExplorationResult
    }
    class ExplorationResult {
        +str summary
        +list~str~ technologies
        +list~str~ priority_files
        +list~str~ risk_areas
        +list~Step~ steps
        +str source
    }
    class Step {
        +str action
        +str argument
        +str goal
    }
    class ExploreStepSchema {
        <<JSON schema>>
        +str goal
        +enum action
        +str argument
    }
    class ExploreFinalSchema {
        <<JSON schema>>
        +str summary
        +list technologies
        +list priority_files
        +list risk_areas
    }
    class LLMBackend {
        <<interface>>
        +complete_json(system, user, schema, task) dict
        +enabled() bool
        +label str
    }
    Explorer --> Inventory
    Explorer --> LLMBackend
    Explorer ..> ExplorationResult : produit
    ExplorationResult *-- Step
    Explorer ..> ExploreStepSchema
    Explorer ..> ExploreFinalSchema
```

`ExplorationResult` est un `dict` dans le code.

## 7. Scénarios problématiques

| Scénario | Déclencheur | Comportement | Sortie ou trace | Lot qui l'améliore |
| --- | --- | --- | --- | --- |
| Modèle muet ou en échec | `complete_json` renvoie `None` | la boucle s'arrête ; sans résumé final, l'ordre déterministe est gardé | `expl.source = "deterministic"` | aucun |
| JSON invalide | réponse hors schéma | jusqu'à 2 nouvelles tentatives avec le message d'erreur, puis `None` | `prompts.jsonl` (`attempt`, `error`) | aucun |
| Fichier inventé | `priority_files` contient un chemin absent | filtré contre l'inventaire | chemin ignoré | aucun |
| Évasion de chemin | `read_file("../../etc/passwd")`, `list_dir("/")` | `_safe` résout le chemin et refuse tout ce qui sort de la racine ; `read_file` ne lit que l'inventaire | « Folder not found. » ou « File not found or binary. » | aucun |
| Injection de prompt dans le code lu | commentaire « ignore previous instructions » | `GUARD` dans le prompt système ; les actions possibles sont toutes en lecture seule | aucune action dangereuse possible | aucun |
| Secret dans une observation | `.env` lu par `read_file` ou trouvé par `grep` | `redact_text` masque la valeur avant l'envoi au modèle | aucune fuite dans `prompts.jsonl` | aucun |
| Action non prévue | `action` hors de l'énumération | rejetée par la validation du schéma, avant `getattr` | nouvelle tentative | aucun |
| Échéance proche | `--deadline` à moins de 2 × `deadline_reserve_minutes` | l'étape est sautée | console : « Explorer agent skipped » | aucun |
| Zones à risque ignorées | `risk_areas` est produit | **rien ne le lit** | perdu, sauf dans `run.json` | **D5** : priorité dans `plan_tasks`, ligne « The explorer flagged » dans le prompt de l'auditeur |
| Ctrl+C | interruption | rapport partiel, voir [étape 05](05-auditeurs.md) | `partial = "interrupted with Ctrl+C"` | aucun |

## 8. Lots de PLAN.md concernés

- **D5** : brancher `risk_areas` sur les auditeurs, en tant que donnée et non comme instruction.

## 9. Écart avec la cible « détection seule »

Aucun. L'explorateur ne produit ni constat ni correction.
