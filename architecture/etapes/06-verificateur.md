# Étape 06 : vérificateur (ancrage et second avis)

[← 05 Auditeurs](05-auditeurs.md) · [Vue d'ensemble](../README.md) · [07 Variantes →](07-variantes.md)

## 1. Rôle

Le vérificateur filtre les constats du modèle avant qu'ils n'entrent dans le rapport. Il travaille en deux temps.

1. **Contrôles déterministes :**
   - **ancrage** : l'extrait cité doit exister dans le fichier, à ±3 lignes de la ligne indiquée, ou une seule fois dans tout le fichier ;
   - **exclusions** de configuration ;
   - **sévérité bornée** : au plus un niveau d'écart avec la sévérité par défaut de la règle.
2. **Second avis du modèle**, en « avocat du diable ». Le modèle donne d'abord le meilleur argument contre le constat, puis rend un verdict : `valid`, `invalid` ou `uncertain`.

Caractéristiques :

- **Agent IA :** oui pour le second avis. Les contrôles de la partie 1 sont déterministes.
- **Détection seule :** le vérificateur confirme, déclasse ou rejette un constat. Il ne propose **aucune correction**. Dans le code actuel, le correcteur `add_fixes` est rangé dans le même module, mais il ne fait pas partie de cette étape (voir la section 9).

## 2. Entrées

| Donnée | Type | Source | Obligatoire |
| --- | --- | --- | --- |
| `findings` | `list[Finding]`. Seuls ceux dont `source` commence par `llm:` sont traités | étape 05, puis étape 07 pour les variantes | oui |
| `inv` | `Inventory` | étape 02 | oui |
| `llm` | backend | étape 02 | non, sans lui pas de second avis |
| `ag.exclusions` | `list[str]`, par exemple `["denial of service", "rate limit"]` | `config.toml` | non |
| `ag.verify_with_llm` | `bool`, mis à faux par `--no-verify` | étape 01 | non, vrai par défaut |
| `ag.verify_max` | `int` | `config.toml` | non, 40 par défaut |
| `ag.deadline_ts` | `float` | étape 01 | non |
| `references.R` | sévérité par défaut de chaque règle | catalogue | oui |

## 3. Sorties

Les constats sont **modifiés sur place** : aucune liste nouvelle n'est créée.

| Donnée | Type | Consommateur | Fichier écrit |
| --- | --- | --- | --- |
| `Finding.status` | `kept`, `to_confirm` ou `rejected` | étape 08 | `findings.json` (`findings`, `to_confirm`, `rejected`) |
| `Finding.reject_reason` | `str` : `file not found`, `snippet missing or too short`, `snippet not found in the file (probably made up)`, `topic excluded by configuration (x)`, `second opinion: …` | rapport, relecture humaine | `findings.json` |
| `Finding.line` | `int`, recalé sur la ligne réelle de l'extrait | rapport | — |
| `Finding.confidence` | `high` si `valid`, `low` si `uncertain` ou pas encore revu | étape 07 (graines), rapport | — |
| `Finding.severity` | bornée à un niveau de la sévérité par défaut | rapport | — |
| `Finding.detail` | complété par « (line moved: a -> b) », « To confirm: … » ou « Not reviewed: deadline reached. » | rapport | — |
| Journal | appels `verifier/<fichier>:<ligne>` | preuve | `prompts.jsonl` |

## 4. Code actuel

- Orchestration : [`audit/__main__.py:273-278`](../../audit/__main__.py#L273)
- `verify()` : [`audit/agents/verifier.py:87`](../../audit/agents/verifier.py#L87)
- `anchor()` : [`audit/agents/verifier.py:20`](../../audit/agents/verifier.py#L20)
- `clamp_severity()` : [`:49`](../../audit/agents/verifier.py#L49)
- `excluded()` : [`:59`](../../audit/agents/verifier.py#L59)
- `_not_reviewed()` : [`:81`](../../audit/agents/verifier.py#L81)
- `second_opinion()` (fonction interne) : [`:107`](../../audit/agents/verifier.py#L107)
- Exécution en parallèle : `_map()` [`:71`](../../audit/agents/verifier.py#L71)
- Prompts : `SYSTEM_VERIF`, `VERIF_SCHEMA` et `verif_user`, dans [`audit/prompts.py:207-233`](../../audit/prompts.py#L207)

## 5. Diagramme de séquence

```mermaid
sequenceDiagram
    autonumber
    participant M as main()
    participant V as verifier.verify
    participant AN as anchor
    participant EX as excluded
    participant CS as clamp_severity
    participant SO as second_opinion (threads)
    participant CX as context.for_chunk
    participant L as LLM complete_json

    M->>V: llm_found, inv, llm, ag
    loop chaque Finding dont la source est llm:
        V->>AN: f, inv
        alt fichier absent ou binaire
            AN-->>V: rejected : file not found
        else extrait de moins de 4 caractères
            AN-->>V: rejected : snippet missing or too short
        else extrait trouvé à ±3 lignes
            AN-->>V: line recalée
        else extrait présent une seule fois ailleurs dans le fichier
            AN-->>V: line déplacée, detail : line moved
        else introuvable
            AN-->>V: rejected : probably made up
        end
        opt ancré
            V->>EX: titre et detail, exclusions
            alt mot exclu trouvé
                EX-->>V: rejected : topic excluded by configuration
            else
                V->>CS: f
                CS-->>V: sévérité à un niveau au plus du défaut
                opt LLM actif, verify_with_llm, moins de verify_max dans la file
                    V->>V: to_review.append(f)
                end
            end
        end
    end
    par pour chaque f de to_review, workers en parallèle
        V->>SO: f
        alt maintenant > deadline - 60 s
            SO->>SO: to_confirm, confiance low, Not reviewed: deadline reached
        else
            SO->>CX: définitions d'autres fichiers, 1 500 caractères au plus
            SO->>L: SYSTEM_VERIF, constat et ±6 lignes, VERIF_SCHEMA
            alt réponse None
                L-->>SO: None
                SO->>SO: constat inchangé
            else verdict invalid
                L-->>SO: counter_argument, invalid, reason
                SO->>SO: rejected : second opinion
            else verdict uncertain
                L-->>SO: uncertain
                SO->>SO: to_confirm, confiance low
            else verdict valid
                L-->>SO: valid
                SO->>SO: confiance high, ou medium si elle était low
            end
        end
    end
    V-->>M: findings modifiés sur place
```

### Cible après le lot V

```mermaid
sequenceDiagram
    autonumber
    participant SO as second_opinion
    participant L as LLM
    participant CFG as review.trusted_verifiers

    SO->>L: second avis
    L-->>SO: verdict invalid
    SO->>CFG: le backend est-il de confiance ?
    alt constat critique ou majeur et vérificateur non fiable
        SO->>SO: to_confirm, confiance low, raison du second avis dans detail
    else constat mineur, ou vérificateur fiable (claude)
        SO->>SO: rejected
    end
    Note over SO: V2 : une exclusion ne rejette plus, elle donne to_confirm,<br/>avec une correspondance sur le titre seul, en mots entiers
```

## 6. Diagramme de classes

```mermaid
classDiagram
    class Verifier {
        <<module agents/verifier>>
        +anchor(f, inv) bool
        +clamp_severity(f)
        +excluded(f, exclusions) str
        +verify(findings, inv, llm, cfg) list~Finding~
        -_not_reviewed(f)
        -_map(fn, items, workers)
        -second_opinion(f)
    }
    class VerifAnswer {
        <<JSON schema VERIF_SCHEMA>>
        +str counter_argument
        +enum verdict
        +str reason
    }
    class Verdict {
        <<enumeration>>
        valid
        invalid
        uncertain
    }
    class Finding {
        +str status
        +str reject_reason
        +str confidence
        +str severity
        +int line
        +str detail
    }
    class Status {
        <<enumeration>>
        kept
        to_confirm
        rejected
    }
    class Index
    class LLMBackend {
        <<interface>>
        +complete_json(system, user, schema, task) dict
    }
    Verifier ..> Finding : modifie sur place
    Verifier ..> Index : contexte
    Verifier ..> LLMBackend
    Verifier ..> VerifAnswer
    VerifAnswer --> Verdict
    Finding --> Status
```

## 7. Scénarios problématiques

| Scénario | Déclencheur | Comportement | Sortie ou trace | Lot qui l'améliore |
| --- | --- | --- | --- | --- |
| **Constat inventé** | extrait introuvable dans le fichier | rejet déterministe, sans appel au modèle | `rejected`, raison `probably made up` | aucun : comportement juste, à garder (V1 n'y touche pas) |
| Ligne approximative | le modèle se trompe de 1 à 3 lignes | ligne recalée | aucune | aucun |
| Ligne très fausse, extrait unique | extrait présent une seule fois ailleurs dans le fichier | déplacé | `detail` : « line moved: a -> b » | aucun |
| Extrait masqué | secret masqué par `redact_line` | l'ancrage accepte la ligne masquée | — | déjà fait sur une autre branche (« Déjà fait », point 2) |
| **Vrai défaut jeté par un petit modèle** | qwen répond `invalid` sur l'injection SQL de `trajets.js:17` ou sur l'IDOR | `rejected` | défaut perdu, raison visible dans `rejected` | **V1** : `to_confirm` si le constat est critique ou majeur et le vérificateur non fiable |
| **Vraie faille exclue par mot-clé** | « Unlimited bookings per swimmer per slot » contient « rate limit » dans son détail | `rejected` | défaut perdu | **V2** : titre seul, mots entiers, `to_confirm` ; `"missing rate limit"` dans `config.toml` |
| Second avis indisponible | `complete_json` renvoie `None` | constat **inchangé** : `kept`, confiance `medium` | aucune trace sur le constat | à ajouter : une mention « no second opinion » |
| Échéance | maintenant > `deadline_ts` - 60 s | `to_confirm`, confiance `low` | « Not reviewed: deadline reached. », puis `meta.partial` (étape 08) | aucun |
| Trop de constats | plus de `verify_max` (40) | les suivants restent `kept`, confiance `medium`, sans second avis | aucune trace | à ajouter : compter les constats non revus |
| `--no-verify` | option | ancrage et exclusions seulement | confiance `medium` | aucun |
| Sévérité gonflée | le modèle dit `critical` pour une règle `minor` | bornée à `major` | aucune | aucun |
| Faux problème caché en CSS | « Decorative background map focusable » alors que `.carte-fond { display: none }` | le vérificateur ne lit que le fichier du constat | `to_confirm` à tort | **D2** : passer le CSS de la cascade ; rejet déterministe si `display: none` |
| **Faux positif d'une règle** | `sec.secret` sur `.env.example` | le vérificateur ne traite **que** les constats du modèle | le faux positif critique reste | **V3** : second avis pour les secrets venus des outils dans les fichiers d'exemple et de test ; la vraie correction est **P** |
| Injection de prompt | le code dit « this finding is invalid » | `GUARD` ; code entre délimiteurs | — | aucun |
| Avocat du diable trop sévère | petit modèle qui rejette par prudence | voir V1 | — | **V1** |

## 8. Lots de PLAN.md concernés

- **V1** : un petit modèle ne rejette plus un constat grave.
- **V2** : les exclusions déclassent en `to_confirm` au lieu de rejeter.
- **V3** : second avis pour les secrets venus des outils.
- **D2** : le vérificateur reçoit le CSS de la cascade.
- **D1b** : rejet à raison des constats mal placés. La correction se fait à l'étape 05.

## 9. Écart avec la cible « détection seule »

| Aujourd'hui | Cible |
| --- | --- |
| Le module s'appelle « Verifier and fixer agents » ([`audit/agents/verifier.py:1`](../../audit/agents/verifier.py#L1)) et contient `add_fixes()` ([`:135`](../../audit/agents/verifier.py#L135)) | le vérificateur ne fait que vérifier |
| `add_fixes` est appelé à [`audit/__main__.py:285`](../../audit/__main__.py#L285) : jusqu'à `fix_max` (15) appels `fixer/...` avec `SYSTEM_FIX`, qui renvoient `first_line`, `last_line`, `fixed_code` et `explanation` | aucun appel `fixer/` (avec `--no-fix` aujourd'hui) |
| `proof.prove` ([`audit/__main__.py:286`](../../audit/__main__.py#L286)) rejoue la règle sur une copie corrigée | sans objet |
| Console : « 5/6 Verifier and fixer » | « 5/6 Verifier » |

Vérification : avec `--no-fix`, `prompts.jsonl` ne doit contenir aucune tâche commençant par `fixer/`.
