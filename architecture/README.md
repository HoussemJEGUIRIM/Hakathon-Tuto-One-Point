# Architecture de Prisme

Prisme audite un dépôt sur trois axes : accessibilité, sécurité et écoconception (green IT). L'audit enchaîne neuf étapes. Cinq sont déterministes : configuration, inventaire, règles et outils, recherche de variantes, rapport. Trois sont des agents IA : l'explorateur, les auditeurs et le second avis du vérificateur. Le vérificateur commence aussi par des contrôles déterministes, et la fusion reste déterministe.

Ce dossier décrit chaque étape : ses entrées, ses sorties, son diagramme de séquence, son diagramme de classes et les scénarios d'échec qu'elle doit gérer. Les lots de [`PLAN.md`](../PLAN.md) sont rattachés à l'étape qu'ils modifient ([lots-du-plan.md](lots-du-plan.md)).

Référence du code : `main` au commit `3d3f46f`. Les numéros de ligne cités renvoient à ce commit.

---

## Principe : les agents détectent, ils ne corrigent pas

> **Un agent de Prisme ne produit que des constats. Il ne propose jamais de correction.**

| Ce qu'un agent produit | Ce qu'un agent ne produit pas |
| --- | --- |
| axe, identifiant de règle, titre | code corrigé (`fixed_code`) |
| fichier, ligne, extrait cité tel qu'il est dans le code | diff, patch, `patches/*.diff` |
| sévérité, confiance | consigne de correction rédigée par le modèle (champ `fix`) |
| références (RGAA, WCAG, CWE, OWASP, RGESN) | preuve qu'un correctif marche (`proven`) |
| justification (`detail`), verdict d'un second avis | |

**Pourquoi.**
- **Un correctif engage plus qu'un constat.** Sur audit-finale, 4 correctifs « prouvés » cassaient l'application (point 1 de « Déjà fait » dans `PLAN.md`) : la connexion devenait impossible, le filtre était refusé, `.env` restait versionné.
- **Le jury évalue la détection** : rappel et faux positifs, mesurés par le banc (`bench/`).
- **Un constat se vérifie** : il s'ancre à une ligne et un extrait. La justesse d'un correctif, elle, ne se vérifie pas automatiquement.

**Seul texte de remédiation autorisé :** la fiche statique de chaque règle, `references.rule(id, axe, titre, sévérité, références, fix)` dans [`audit/references.py:20`](../audit/references.py#L20). C'est un texte de référence écrit à la main et versionné, jamais produit par un modèle. Le rapport peut l'afficher comme « Remédiation de référence ».

### Écart entre le code actuel et la cible

Le code de `main` contient encore une chaîne de correction. Ce dossier la marque **hors du périmètre des agents**. Rien n'est supprimé du code pour l'instant.

| Élément de correction | Où | Cible |
| --- | --- | --- |
| Champ `fix` **requis** dans la réponse de l'auditeur | [`audit/prompts.py:141`](../audit/prompts.py#L141) (`audit_schema`) | retiré du schéma : l'auditeur ne rédige pas de correctif |
| `fix` du modèle repris dans le finding | [`audit/agents/auditor.py:125`](../audit/agents/auditor.py#L125), [`:270`](../audit/agents/auditor.py#L270) | toujours la fiche de la règle : `references.get(rule)["fix"]` |
| Agent correcteur `add_fixes` | [`audit/agents/verifier.py:135`](../audit/agents/verifier.py#L135), appelé à [`audit/__main__.py:285`](../audit/__main__.py#L285) | désactivé |
| Prompts `SYSTEM_FIX`, `FIX_SCHEMA`, `fix_user` | [`audit/prompts.py:236-256`](../audit/prompts.py#L236) | non utilisés |
| Preuve des correctifs | [`audit/proof.py`](../audit/proof.py) en entier, appelé à [`audit/__main__.py:286`](../audit/__main__.py#L286) | non utilisée |
| Champs `patch`, `patch_explanation`, `patch_status`, `patch_file`, `patch_diff` | [`audit/findings.py:32-39`](../audit/findings.py#L32) | toujours vides |
| Écriture de `patches/<id>.diff`, blocs « Proven/Suggested patch » | [`audit/report.py:89-93`](../audit/report.py#L89), [`:147-152`](../audit/report.py#L147), [`:292-307`](../audit/report.py#L292), [`audit/html_report.py:100-104`](../audit/html_report.py#L100) | aucune sortie quand les champs sont vides |
| Fichiers OpenCode qui demandent un « suggested fix » | `.opencode/agents/auditor-*.md` | à aligner |

**Comment respecter la cible avec le code actuel :** lancer l'audit avec `--no-fix`, qui met `fix_max = 0` ([`audit/__main__.py:181-182`](../audit/__main__.py#L181)). `add_fixes` ne sélectionne alors aucun finding, `proof.prove` ne trouve aucun patch, et aucun `patches/*.diff` n'est écrit. Le champ `fix` rédigé par le modèle reste le seul écart.

---

## Vue d'ensemble du pipeline

```mermaid
flowchart TD
    CLI([python -m audit cible]) --> E1[01 Cible et configuration]
    E1 --> E2[02 Inventaire]
    E2 --> LLMCHK{Backend LLM disponible ?}
    LLMCHK -- non --> NONE[Backend none : outils seuls]
    LLMCHK -- oui --> E3
    NONE --> E3[03 Règles et outils déterministes]
    E3 --> R1[[Rapport stage=tools]]
    R1 --> AGENTS{Modèle activé ?}
    AGENTS -- non --> E9
    AGENTS -- oui --> E4[04 Explorateur - agent]
    E4 --> E5[05 Auditeurs - agents]
    E5 -. toutes les N minutes .-> RP[[Rapport stage=partial]]
    E5 --> E6[06 Vérificateur - ancrage + second avis]
    E6 --> E7[07 Variantes - déterministe]
    E7 --> E6b[06 Vérificateur sur les variantes]
    E6b --> E8[08 Fusion et priorisation]
    E8 --> E9[09 Rapport final stage=final]
    E5 -. Ctrl+C .-> RI[[Rapport partiel, code 130]]

    classDef agent fill:#fde68a,stroke:#b45309,color:#000;
    classDef det fill:#dbeafe,stroke:#1d4ed8,color:#000;
    classDef out fill:#dcfce7,stroke:#15803d,color:#000;
    class E4,E5,E6 agent;
    class E1,E2,E3,E7,E8,E9,E6b det;
    class R1,RP,RI out;
```

Les étapes en jaune sont des agents IA, qui ne font que détecter. Les étapes en bleu sont déterministes. Les cases vertes sont les rapports écrits en cours de route.

---

## Les étapes, leurs entrées et leurs sorties

| # | Étape | Agent IA | Entrées | Sorties | Fiche |
| --- | --- | --- | --- | --- | --- |
| 01 | Cible et configuration | non | URL ou dossier, options CLI, `config.toml`, `.env` | `cfg`, chemin du dépôt, `out_dir`, `run_dir`, `meta` initial | [01](etapes/01-cible-et-configuration.md) |
| 02 | Inventaire | non | dossier du dépôt, `inventory.ignore` | `Inventory` (liste de `FileInfo` classés) | [02](etapes/02-inventaire.md) |
| 03 | Règles et outils | non | `Inventory`, `cfg.tools`, axes | `Finding[]` (source `rule`, gitleaks, osv…), état des outils, modèle de menace, EcoIndex, rapport `tools` | [03](etapes/03-regles-et-outils.md) |
| 04 | Explorateur | **oui**, détection seule | `Inventory`, backend LLM | résumé, technologies, `priority_files`, `risk_areas` | [04](etapes/04-explorateur.md) |
| 05 | Auditeurs | **oui**, détection seule | tâches `(fichier, axe, a, b)`, checklist routée, contexte multi-fichiers | `Finding[]` `llm:<modèle>`, `COVERAGE`, rapports `partial` | [05](etapes/05-auditeurs.md) |
| 06 | Vérificateur | **oui** pour le second avis, détection seule | `Finding[]` du modèle, `Inventory`, backend | statut `kept`, `to_confirm` ou `rejected`, avec confiance et raison | [06](etapes/06-verificateur.md) |
| 07 | Variantes | non | findings `kept` à confiance haute, `Inventory` | copies du constat à d'autres lignes, revérifiées | [07](etapes/07-variantes.md) |
| 08 | Fusion et priorisation | non | findings des règles et du modèle | liste fusionnée, sévérités ajustées, couverture, drapeau `partial` | [08](etapes/08-fusion-et-priorisation.md) |
| 09 | Rapport | non | findings, `meta` | `findings.json`, `findings.sarif`, `REPORT.md`, `AUDIT.html`, `statements/`, `run.json`, `reports/README.md` | [09](etapes/09-rapport.md) |

Deux documents transverses complètent les fiches :

- [transverse/couche-llm.md](transverse/couche-llm.md) : les backends (Claude CLI, Ollama, OpenAI-compatible), le pool, le disjoncteur, la chaîne de repli, le cache disque, la validation JSON et le journal `prompts.jsonl`.
- [transverse/modele-de-donnees.md](transverse/modele-de-donnees.md) : le diagramme de classes global et le cycle de vie d'un finding.

Les cas d'échec de toutes les étapes sont regroupés dans [scenarios-problematiques.md](scenarios-problematiques.md).

---

## Contenu de chaque fiche d'étape

1. **Rôle**, avec la mention « Agent IA : oui ou non » et, pour un agent, « Détection seule ».
2. **Entrées** : donnée, type, source, obligatoire ou non.
3. **Sorties** : donnée, type, qui la consomme, fichier écrit.
4. **Code actuel** : points d'entrée, avec des liens `fichier:ligne`.
5. **Diagramme de séquence.**
6. **Diagramme de classes.**
7. **Scénarios problématiques** : déclencheur, comportement, trace laissée, lot de `PLAN.md` qui l'améliore.
8. **Lots de PLAN.md concernés.**
9. **Écart avec la cible « détection seule »**, s'il y en a un.

## Garanties transverses

- **Un rapport existe toujours** dès la fin de l'étape 03, même si le modèle échoue ensuite (`write(..., stage="tools")`, [`audit/__main__.py:240`](../audit/__main__.py#L240)).
- **Le modèle ne rejette jamais un constat sans laisser de trace** : un finding rejeté garde sa raison (`reject_reason`) et apparaît dans `findings.json`, sous `rejected`.
- **Tout appel au modèle est journalisé** dans `runs/<nom>/<horodatage>/prompts.jsonl`, ce qui prouve que les agents ont travaillé seuls.
- **Le temps est borné** : `--deadline`, `--budget` et `--max-tasks` arrêtent proprement les agents, et le rapport le signale (`meta.partial`).
- **Aucun code du projet audité n'est exécuté.** Prisme lit les fichiers. Les outils externes analysent les fichiers sans les exécuter. La génération d'un lockfile (`npm --package-lock-only --ignore-scripts`, dans une copie temporaire) existe sur une autre branche, pas encore sur `main`, et ne lance pas non plus les scripts du projet.
