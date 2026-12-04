# Modèle de données (transverse)

[← Vue d'ensemble](../README.md)

## 1. Le constat : `Finding`

Un `Finding` est l'unique objet métier qui circule entre les étapes. Il est créé de deux façons :

- par une règle ou un outil, via `mk()` ;
- par un agent, à l'étape 05.

Il est ensuite modifié sur place par le vérificateur et par le modèle de menace, puis sérialisé dans `findings.json`.

Définition : [`audit/findings.py:19`](../../audit/findings.py#L19)

| Champ | Type | Valeurs | Écrit par |
| --- | --- | --- | --- |
| `axis` | `str` | `accessibility`, `security`, `green` | règle, agent |
| `rule` | `str` | identifiant du catalogue, par exemple `sec.sqli` ou `a11y.llm` | règle ; agent via `CATEGORIES` |
| `title` | `str` | 8 mots au plus pour le modèle | règle, agent |
| `file` | `str` | chemin POSIX relatif au dépôt | règle, agent, variantes |
| `line` | `int \| None` | `None` = tout le fichier | règle, agent ; recalé par `anchor` |
| `snippet` | `str` | ligne citée, secrets masqués | règle, agent |
| `severity` | `str` | `critical`, `major`, `minor` | règle ; borné par le vérificateur ; ajusté par `threat` |
| `fix` | `str` | **remédiation de référence** de la règle | `references.rule(...)` ; voir l'écart en section 4 |
| `references` | `list[str]` | RGAA, WCAG, CWE, OWASP, RWEB, RGESN | catalogue, `CATEGORY_REFS` |
| `source` | `str` | `rule`, `gitleaks`, `osv-scanner`, `semgrep`, `html-validate`, `eslint`, `creedengo`, `ecoindex`, `llm:<modèle>`, ou plusieurs reliés par `+` après fusion | règle, outil, agent ; `dedupe` |
| `confidence` | `str` | `high`, `medium`, `low` | règle (`high`), agent (`medium`), vérificateur |
| `detail` | `str` | justification, complétée par les étapes suivantes | règle, agent, vérificateur, variantes |
| `status` | `str` | `kept`, `to_confirm`, `rejected` | vérificateur, rapport partiel |
| `reject_reason` | `str` | raison du rejet | vérificateur |
| `severity_note` | `str` | « Raised/Lowered from X by the threat model: … » | `threat.adjust` |
| ~~`patch`~~, ~~`patch_explanation`~~, ~~`patch_status`~~, ~~`patch_file`~~, ~~`patch_diff`~~ | `str` | — | **hors périmètre** : le correcteur et la preuve ; restent vides en cible |

Propriétés et méthodes :

- `id` : 10 caractères hexadécimaux de SHA-1 sur `axis|rule|file|line|snippet[:80]` ;
- `key()` : `(axis, famille de règle, file, line)`, utilisé pour la fusion ;
- `to_dict()` et `from_dict()`.

Il n'existe pas de statut `confirmed`. Un constat `kept` est un constat retenu. Les occurrences ne sont regroupées qu'au rendu (`report._occurrences`). Le seul cas de regroupement en amont est celui des fichiers de test : `zones.apply` ajoute alors un attribut dynamique `occurrences`.

## 2. Diagramme de classes global

```mermaid
classDiagram
    direction LR
    class Finding {
        +str axis
        +str rule
        +str title
        +str file
        +int line
        +str snippet
        +str severity
        +str fix
        +list~str~ references
        +str source
        +str confidence
        +str detail
        +str status
        +str reject_reason
        +str severity_note
        +id() str
        +key() tuple
        +to_dict() dict
        +from_dict(d) Finding
    }
    class Inventory {
        +Path root
        +list~FileInfo~ files
        +list~str~ ignored
        +get(rel) FileInfo
        +by_kind(kinds) list
        +manifests() list
        +summary() dict
        +tree(n) str
    }
    class FileInfo {
        +str path
        +Path abs
        +str kind
        +int size
        +str ext
        +bool minified
        +text() str
        +lines() list~str~
    }
    class Index {
        +dict defs
        +list middlewares
        +lookup(name) tuple
        +snippet(path, a, b) str
    }
    class RuleCatalogue {
        <<references.R>>
        +rule(id, axis, title, severity, refs, fix)
        +get(id) dict
    }
    class Explorer {
        +run() dict
    }
    class Auditor {
        <<module>>
        +plan_tasks()
        +run()
        +wide_angle()
        +COVERAGE dict
    }
    class Verifier {
        <<module>>
        +anchor()
        +excluded()
        +clamp_severity()
        +verify()
    }
    class VariantHunt {
        <<module>>
        +hunt()
    }
    class LLMBackend {
        <<interface>>
        +complete_json() dict
    }
    class Report {
        <<module>>
        +write_all()
        +markdown()
        +sarif()
    }
    class Meta {
        <<dict>>
        +repo
        +commit
        +engine
        +tools
        +coverage
        +threat_model
        +exploration
        +variants
        +partial
        +switch
        +llm
        +footprint
    }
    Inventory "1" *-- "*" FileInfo
    Index --> Inventory
    RuleCatalogue <.. Finding : rule
    Explorer --> Inventory
    Explorer --> LLMBackend
    Auditor --> Inventory
    Auditor --> Index
    Auditor --> LLMBackend
    Auditor ..> Finding : crée source=llm
    Verifier --> LLMBackend
    Verifier ..> Finding : statut, confiance, ligne
    VariantHunt ..> Finding : copies localisées
    Report ..> Finding
    Report ..> Meta
```

## 3. Cycle de vie d'un constat

```mermaid
stateDiagram-v2
    [*] --> Kept_regle : mk() par une règle ou un outil
    [*] --> Propose : agent auditeur, source llm, confiance medium

    Kept_regle --> Retire : fichier de test, règle a11y, green ou http
    Kept_regle --> Kept : dedupe, zones, threat

    Propose --> Rejete : ancrage impossible (fichier absent, extrait inventé)
    Propose --> Rejete : exclusion de configuration (cible V2 : vers A_confirmer)
    Propose --> A_confirmer : rapport partiel, pas encore revu
    Propose --> A_revoir : ancré, borné en sévérité

    A_revoir --> Kept : second avis valid, confiance high
    A_revoir --> A_confirmer : second avis uncertain
    A_revoir --> Rejete : second avis invalid (cible V1 : grave et vérificateur faible, vers A_confirmer)
    A_revoir --> A_confirmer : échéance, Not reviewed
    A_revoir --> Kept : pas de second avis (None, verify_max atteint, --no-verify)

    Kept --> Variante : graine si confiance high
    Variante --> Propose : copie localisée, revérifiée

    Kept --> [*] : findings.json, findings
    A_confirmer --> [*] : findings.json, to_confirm
    Rejete --> [*] : findings.json, rejected, avec reject_reason
    Retire --> [*] : compté dans la couverture
```

`Kept_regle`, `Propose`, `A_revoir`, `Variante` et `Retire` sont des étapes de lecture du diagramme. Dans le code, `status` ne prend que trois valeurs : `kept`, `to_confirm` et `rejected`.

## 4. Écart avec la cible « détection seule »

| Élément | Aujourd'hui | Cible |
| --- | --- | --- |
| `Finding.fix` | texte du modèle (`c.get("fix")`) s'il existe, sinon la fiche de la règle | **toujours** la fiche de la règle : texte statique, versionné, écrit à la main |
| `Finding.patch*` | remplis par `add_fixes` et `proof` | toujours vides ; à retirer du modèle quand le code sera aligné |
| `_patched_text`, `_patched_range` | attributs ajoutés à l'exécution par `proof.attach_diff` | absents |
| `meta.patches` | `{proven, proposed}` | absent |
