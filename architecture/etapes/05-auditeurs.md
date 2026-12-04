# Étape 05 : auditeurs (agents)

[← 04 Explorateur](04-explorateur.md) · [Vue d'ensemble](../README.md) · [06 Vérificateur →](06-verificateur.md)

## 1. Rôle

Le code est découpé en extraits de 150 lignes. Pour chaque couple (extrait, axe), un auditeur reçoit une **checklist fermée** : seules les questions qui concernent l'extrait sont posées. Il reçoit aussi les définitions utiles prises dans d'autres fichiers. Il répond par une liste de constats ancrés sur une ligne et un extrait cité exactement.

Une **passe d'ensemble** (« wide angle ») complète ce travail sur les petits dépôts : un seul appel par axe, avec tout le code, pour les problèmes qui ne se voient qu'en lisant plusieurs fichiers ensemble.

- **Agent IA :** oui.
- **Détection seule :** l'auditeur décrit le problème (`title`, `problem`, `line`, `snippet`, `category`, `severity`). Il ne rédige **aucune correction**. Voir l'[écart](#9-écart-avec-la-cible-détection-seule).

## 2. Entrées

| Donnée | Type | Source | Obligatoire |
| --- | --- | --- | --- |
| `inv` | `Inventory` | étape 02 | oui |
| `priority` | `list[str]` : ordre de lecture | étape 04 | oui |
| `axes` | `list[str]` | étape 01 | oui |
| `tool_findings` | `list[Finding]` | étape 03 | oui. Sert de liste « already reported, do NOT repeat » et à écarter les paquets déjà signalés par osv |
| `ag` | `chunk_lines` (150), `max_chunks_per_file` (3), `max_tasks` (80), `budget_minutes` (60), `workers`, `context`, `context_requests`, `router`, `report_every_minutes` (5), `deadline_ts`, `deadline_reserve_minutes` (4), `wide_angle`, `wide_angle_max_chars` (60 000) | étape 01 | non |
| `llm` | backend | étape 02 | oui |
| `CHECKLISTS`, `SIGNALS`, `CATEGORIES`, `CATEGORY_REFS` | questions fermées, routeur par regex, catégorie → règle, références | [`audit/prompts.py`](../../audit/prompts.py) | oui |

## 3. Sorties

| Donnée | Type | Consommateur | Fichier écrit |
| --- | --- | --- | --- |
| `llm_found` | `list[Finding]` : `source="llm:<modèle>"`, `confidence="medium"`, `status="kept"` provisoire, au plus 5 par appel | étape 06 | aucun |
| `auditor.COVERAGE` | `dict` : tâches possibles et faites, fichiers lus, partiellement lus, tronqués, non lus, `stopped`, `routed_out`, `questions`, `wide_angle` | étape 08 (couverture), rapport | `run.json` |
| Rapports partiels | rapport `stage="partial"` toutes les `report_every_minutes` | lecteur, en cas d'arrêt | `REPORT.md`, `findings.json`… (écrasés à chaque fois) |
| Journal | `auditor/<axe>/<fichier>:<a>-<b>`, `auditor+context/...`, `wide-angle/<axe>` | preuve de travail autonome | `runs/.../prompts.jsonl` |

Champs d'un constat du modèle (`audit_schema`) : `line`, `snippet`, `title`, `category` (énumération fermée par axe), `problem` et `severity`. Plus `need_context`, qui demande jusqu'à 3 définitions manquantes.

## 4. Code actuel

- Orchestration : [`audit/__main__.py:267-272`](../../audit/__main__.py#L267)
- `plan_tasks()` : [`audit/agents/auditor.py:22`](../../audit/agents/auditor.py#L22)
- `run()` : [`audit/agents/auditor.py:56`](../../audit/agents/auditor.py#L56), avec `work()` en [`:89`](../../audit/agents/auditor.py#L89)
- `wide_angle()` : [`audit/agents/auditor.py:224`](../../audit/agents/auditor.py#L224)
- Routeur : `prompts.route()` [`audit/prompts.py:88`](../../audit/prompts.py#L88)
- Prompts :
  - `SYSTEM_AUDIT` [`audit/prompts.py:9`](../../audit/prompts.py#L9)
  - `audit_schema` [`:141`](../../audit/prompts.py#L141)
  - `audit_user` [`:169`](../../audit/prompts.py#L169)
  - `SYSTEM_WIDE` [`:189`](../../audit/prompts.py#L189)
- Contexte : `context.Index` [`audit/context.py:82`](../../audit/context.py#L82), `for_chunk` [`:157`](../../audit/context.py#L157), `for_request` [`:246`](../../audit/context.py#L246)
- Rapport partiel : `partial()` [`audit/__main__.py:245`](../../audit/__main__.py#L245)

## 5. Diagrammes de séquence

### 5.1 Boucle des auditeurs

```mermaid
sequenceDiagram
    autonumber
    participant M as main()
    participant A as auditor.run
    participant P as plan_tasks
    participant RT as prompts.route
    participant W as work (thread)
    participant CX as context.Index
    participant L as LLM complete_json
    participant PR as partial()

    M->>A: inv, llm, priority, axes, tool_findings, ag, sink=llm_found
    A->>P: priority, axes, chunk=150, max_chunks=3
    P-->>A: tâches (fichier, axe, a, b), sans lockfiles, docs ni tests
    loop tant que la file d'attente ou des tâches en cours
        alt budget_minutes dépassé
            A->>A: stop_reason = time budget
        else deadline - réserve dépassée
            A->>A: stop_reason = deadline reached
        else tous les circuits ouverts
            A->>A: attendre par pas de 2 s
            opt plus de 180 s
                A->>A: stop_reason = backend unavailable
            end
        else toutes les report_every_minutes
            A->>PR: on_progress()
            PR-->>M: rapport stage=partial écrit
        end
        A->>RT: axe, texte de l'extrait
        alt aucune question ne s'applique
            RT-->>A: liste vide
            A->>A: routed_out++, aucun appel
        else
            RT-->>A: indices des questions
            A->>W: soumettre (fichier, axe, a, b, questions)
            W->>CX: for_chunk : définitions d'autres fichiers, middlewares, 2 500 caractères au plus
            W->>L: SYSTEM_AUDIT, audit_user, audit_schema(axe)
            alt None : échec après nouvelles tentatives
                L-->>W: None
                W-->>A: liste vide
            else réponse valide
                L-->>W: findings, need_context
                opt need_context non vide et context_requests
                    W->>CX: for_request : 3 symboles au plus
                    W->>L: second appel auditor+context
                    alt réponse valide
                        L-->>W: remplace la première réponse
                    else None
                        W->>W: garder la première réponse
                    end
                end
                loop 5 constats au plus
                    alt manifeste et paquet déjà signalé par osv
                        W->>W: écarter
                    else
                        W->>W: Finding rule=CATEGORIES[axe][category] ou axe.llm, source=llm, confidence=medium
                    end
                end
                W-->>A: list~Finding~ ajoutée à sink
            end
        end
    end
    A->>A: _coverage, puis COVERAGE.stopped
    A-->>M: llm_found
```

### 5.2 Passe d'ensemble (wide angle)

```mermaid
sequenceDiagram
    autonumber
    participant M as main()
    participant WA as auditor.wide_angle
    participant L as LLM complete_json

    alt COVERAGE.stopped commence par deadline ou time
        M->>M: passe d'ensemble sautée
    else
        M->>WA: inv, llm, axes, found, ag
        loop pour chaque axe
            alt échéance proche
                WA->>WA: skipped: deadline
            else code trop long : plus de wide_angle_max_chars ou num_ctx x 3 x 0,6
                WA->>WA: skipped: Nk characters
            else
                WA->>L: SYSTEM_WIDE, tout le code numéroté, schéma avec file en énumération
                alt None
                    WA->>WA: failed
                else
                    L-->>WA: 5 constats au plus sur plusieurs fichiers
                    WA->>WA: Finding detail + found by the whole-repo pass
                end
            end
        end
        WA-->>M: constats ajoutés à llm_found
    end
```

## 6. Diagramme de classes

```mermaid
classDiagram
    class AuditorRun {
        <<function auditor.run>>
        +run(inv, llm, priority, axes, tool_findings, cfg, sink, on_progress) list~Finding~
        -work(fi, axis, a, b, qs) list~Finding~
    }
    class Task {
        +FileInfo file
        +str axis
        +int start
        +int end
    }
    class Coverage {
        <<dict COVERAGE>>
        +int tasks_possible
        +int tasks_done
        +int files_eligible
        +int files_read
        +dict files_partly_read
        +list truncated_files
        +list files_unread
        +str stopped
        +dict routed_out
        +dict questions
        +dict wide_angle
    }
    class Index {
        +Inventory inv
        +dict defs
        +dict by_file
        +list middlewares
        +snippet(path, a, b) str
        +resolve(src, frm) str
        +lookup(name, prefer) tuple
    }
    class AuditAnswer {
        <<JSON schema audit_schema>>
        +list~ModelFinding~ findings
        +list~str~ need_context
    }
    class ModelFinding {
        +int line
        +str snippet
        +str title
        +enum category
        +str problem
        +enum severity
    }
    class Checklist {
        <<prompts>>
        +dict CHECKLISTS
        +dict SIGNALS
        +dict CATEGORIES
        +dict CATEGORY_REFS
        +route(axis, text) list~int~
    }
    class Finding
    AuditorRun ..> Task : planifie
    AuditorRun ..> Index : contexte
    AuditorRun ..> Checklist
    AuditorRun ..> AuditAnswer : demande au LLM
    AuditAnswer *-- ModelFinding
    AuditorRun ..> Finding : produit source=llm
    AuditorRun ..> Coverage : remplit
```

`ModelFinding` montre la **cible détection seule**. Le schéma actuel contient en plus un champ `fix`, voir la section 9.

## 7. Scénarios problématiques

| Scénario | Déclencheur | Comportement | Sortie ou trace | Lot qui l'améliore |
| --- | --- | --- | --- | --- |
| JSON invalide | réponse hors schéma, texte autour du JSON | `extract_json` retire les balises de code et cherche le premier `{…}`, puis `validate` ; 2 nouvelles tentatives avec l'erreur ; ensuite `None` et l'extrait ne donne aucun constat | `prompts.jsonl` (`error`, `attempt`) | aucun |
| Erreur du fournisseur | délai dépassé, HTTP, connexion (`LLMError`) | pas de nouvelle tentative au niveau de `complete_json` ; le `Fallback` peut passer au backend suivant | `meta.switch`, en-tête du rapport | voir [couche LLM](../transverse/couche-llm.md) |
| Tous les circuits ouverts | quota, 429 en série | attente de 180 s au plus, puis arrêt | `COVERAGE.stopped = "backend unavailable"` | aucun |
| Plafond d'appels atteint | plus de tâches que `max_tasks` | les tâches en trop ne sont pas lues | `stopped = "call cap (max_tasks)"`, fichiers non lus listés | aucun |
| Budget de temps dépassé | `budget_minutes` | arrêt des auditeurs ; la passe d'ensemble est sautée | `stopped = "time budget"` | aucun |
| Échéance | `--deadline` moins la réserve | arrêt ; le temps restant sert au vérificateur et au rapport | `stopped = "deadline … reached"`, puis `meta.partial` (étape 08) | aucun |
| Ctrl+C | `KeyboardInterrupt` | rapport partiel écrit tout de suite ; code de sortie 130, `os._exit` si des threads tournent encore ; une relance reprend depuis le cache | `partial = "interrupted with Ctrl+C"` | aucun |
| Échec d'écriture du rapport partiel | `OSError` | consigné, l'audit continue | console | aucun |
| Extrait sans question applicable | le routeur ne trouve aucun signal | aucun appel (économie) | `COVERAGE.routed_out` | aucun |
| Fichier trop long | plus de 3 × 150 lignes | seuls les 3 premiers extraits sont lus | `COVERAGE.truncated_files` | aucun |
| Code trop gros pour la passe d'ensemble | au-delà de la limite | passe sautée pour cet axe | `COVERAGE.wide_angle[axe] = "skipped: …"` | aucun |
| **Constat inventé** | ligne ou extrait faux | aucun filtre ici : c'est le travail de l'étape 06 (ancrage) | — | — |
| **Constat mal placé** | faille signalée côté donnée (`index.ejs:12`) au lieu de l'exécution (`trajets.js:23`) | le constat part au vérificateur | rejet ou doublon | **D1** : ajouter les lignes serveur qui lisent le paramètre, et rattacher à la règle |
| **Mauvais identifiant de règle** | catégorie mal choisie (jeton `Math.random()` rangé en `cryptography`, donc `sec.weak-hash`) | l'identifiant vient de `CATEGORIES`, une liste fermée, mais la catégorie peut être fausse | règle incohérente | **D3** et **B6** (`sec.weak-random`) |
| Constat sans référence | catégorie générique (`other`) | `references` vide | rapport sans RGAA, CWE ou RGESN | **D4** |
| Doublon avec un outil | le modèle répète une règle | la liste « already reported » est dans le prompt ; sinon `dedupe` à l'étape 08 | — | **V4** |
| Dépendance répétée | le modèle signale un paquet déjà vu par osv dans un manifeste | écarté | — | aucun |
| Injection de prompt dans le code | commentaire malveillant | `GUARD` ; le code est entouré de `<<<CODE … CODE>>>` et présenté comme une donnée | — | aucun |
| Secret envoyé au modèle | extrait qui contient une clé | `numbered()` applique `redact_line` à chaque ligne avant l'envoi : jetons connus, identifiants dans les URL, affectations `password=`, `secret=`… ; l'extrait du constat est masqué une seconde fois | `prompts.jsonl` ne garde que des valeurs masquées. Un secret de format inconnu, sans mot-clé, peut passer | aucun |

## 8. Lots de PLAN.md concernés

- **D1, D3, D4, D5, D6** : contexte d'exécution, identifiants imposés, références fermées, zones à risque, questions de checklist.
- **C5** : questions fermées ajoutées au prompt d'accessibilité (contraste sur image de fond, erreur signalée par la seule couleur).
- **H** : relance complète pour mesurer le rappel par axe et par moteur. La partie « lecture des correctifs » est hors périmètre.

## 9. Écart avec la cible « détection seule »

| Aujourd'hui | Cible |
| --- | --- |
| `audit_schema` **exige** un champ `fix` ([`audit/prompts.py:157-159`](../../audit/prompts.py#L157)) : chaque constat est accompagné d'une correction rédigée par le modèle | `fix` retiré de `properties` et de `required` : le modèle ne rédige aucune correction |
| `Finding(fix=c.get("fix") or ref["fix"])` ([`audit/agents/auditor.py:125`](../../audit/agents/auditor.py#L125) et [`:270`](../../audit/agents/auditor.py#L270)) | `Finding(fix=ref["fix"])` : uniquement la remédiation de référence de la règle, vide pour `*.llm` |
| `.opencode/agents/auditor-*.md` demandent un « suggested fix » | à aligner sur la détection seule |

Gain secondaire : moins de jetons produits par appel, donc un coût et une empreinte plus faibles.
