# Étape 03 : règles et outils déterministes

[← 02 Inventaire](02-inventaire.md) · [Vue d'ensemble](../README.md) · [04 Explorateur →](04-explorateur.md)

## 1. Rôle

Cette étape produit la base du rapport sans appel au modèle :

- elle lance les règles intégrées de chaque axe et les outils externes (gitleaks, osv-scanner, semgrep, html-validate, ESLint/creedengo) ;
- elle fusionne les doublons ;
- elle traite les fichiers de test à part ;
- elle ajuste les sévérités selon un modèle de menace déduit du code.

Elle écrit ensuite un **premier rapport complet** (`stage="tools"`). L'audit a donc toujours une sortie, même si le modèle échoue ensuite.

- **Agent IA :** non. L'étape est déterministe, en lecture seule, et n'exécute aucun code du projet audité.

## 2. Entrées

| Donnée | Type | Source | Obligatoire |
| --- | --- | --- | --- |
| `inv` | `Inventory` | étape 02 | oui |
| `axes` | `list[str]` parmi `accessibility`, `security`, `green` | étape 01 | oui |
| `cfg.tools` | `dict` : `gitleaks`, `osv_scanner`, `osv_offline`, `semgrep`, `html_validate`, `eslint` (booléens) | `config.toml` | non (tout activé par défaut) |
| Exécutables externes | `node_modules/.bin`, `bin/`, `PATH`, `~/go/bin`, `~/.local/bin` | poste | non |
| `audit/data/vulnerable_versions.json` | table hors ligne de versions vulnérables | dépôt Prisme | oui |
| `audit/rules/semgrep.yml` | règles semgrep locales | dépôt Prisme | oui si semgrep est installé |
| Catalogue des règles | `references.R` : id → axe, titre, sévérité, références, remédiation de référence | [`audit/references.py`](../../audit/references.py) | oui |

## 3. Sorties

| Donnée | Type | Consommateur | Fichier écrit |
| --- | --- | --- | --- |
| `found` | `list[Finding]`, statut `kept`, confiance en général `high`, `source` parmi `rule`, `gitleaks`, `osv-scanner`, `semgrep`, `html-validate`, `eslint`, `creedengo`, `ecoindex` | étapes 04 à 08 | aucun |
| `meta.tools` | `dict` : nom → `"N finding(s)"`, `"not installed"`, `"disabled"` ou `"error: …"` | rapport | `run.json` |
| `meta.ecoindex` | `list[dict]` : page, dom, requests, size_kb, score, grade, ghg_g, water_cl | rapport | `run.json` |
| `meta.threat_model` | `dict` : kind, routes, authentication, personal_fields, adjusted, text | étape 08, rapport | `run.json` |
| `zst` | `dict` : findings retirés ou groupés dans les tests, fichiers de test | couverture | aucun |
| `meta.coverage` | `dict` : couverture sans agent | rapport | `run.json` |
| **Rapport `tools`** | voir [étape 09](09-rapport.md) | lecteur | `REPORT.md`, `AUDIT.html`, `findings.json`, `findings.sarif`, `statements/`, `run.json` |

## 4. Code actuel

- Orchestration : [`audit/__main__.py:214-240`](../../audit/__main__.py#L214)
- Règles :
  - `a11y.run` : [`audit/rules/a11y.py:297`](../../audit/rules/a11y.py#L297)
  - `security.run` : [`audit/rules/security.py:255`](../../audit/rules/security.py#L255), qui appelle `known_vulns`, `infra` et `server`
  - `green.run` : [`audit/rules/green.py:418`](../../audit/rules/green.py#L418)
  - `ecoindex.run` : [`audit/rules/ecoindex.py:115`](../../audit/rules/ecoindex.py#L115)
- Fabrique de findings : `mk()` dans [`audit/rules/__init__.py:10`](../../audit/rules/__init__.py#L10), qui s'appuie sur `references.get()`
- Outils externes : `tools_ext.run_all` dans [`audit/tools_ext.py:326`](../../audit/tools_ext.py#L326), et `_run` (timeout) dans [`:63`](../../audit/tools_ext.py#L63)
- Fusion : `dedupe` dans [`audit/findings.py:72`](../../audit/findings.py#L72)
- Fichiers de test : `zones.apply` dans [`audit/zones.py:23`](../../audit/zones.py#L23)
- Modèle de menace :
  - `threat.model` : [`audit/threat.py:34`](../../audit/threat.py#L34)
  - `threat.adjust` : [`audit/threat.py:76`](../../audit/threat.py#L76)
- Couverture : `coverage.compute` dans [`audit/coverage.py:21`](../../audit/coverage.py#L21)

## 5. Diagramme de séquence

```mermaid
sequenceDiagram
    autonumber
    participant M as main()
    participant R as Règles a11y / security / green / ecoindex
    participant MK as mk + references
    participant TX as tools_ext.run_all
    participant EXT as Outil externe
    participant D as dedupe
    participant Z as zones.apply
    participant TH as threat
    participant CV as coverage
    participant W as write stage=tools

    loop pour chaque axe demandé
        M->>R: run(inv)
        R->>MK: mk(rule_id, fichier, ligne, extrait masqué)
        MK-->>R: Finding source=rule
        R-->>M: list~Finding~
    end
    M->>TX: inv, cfg
    loop gitleaks, osv-scanner, semgrep, html-validate, eslint
        alt désactivé dans config.toml
            TX->>TX: status = disabled
        else exécutable introuvable
            TX->>TX: status = not installed
        else
            TX->>EXT: _run(cmd, timeout 600 s ou 900 s)
            alt OSError ou délai dépassé
                EXT-->>TX: None
                TX->>TX: 0 finding
            else exception pendant l'analyse
                TX->>TX: status = error: message
            else succès
                EXT-->>TX: sortie JSON
                TX->>MK: mk(...) par résultat
                TX->>TX: status = N finding(s)
            end
        end
    end
    TX-->>M: findings, status
    M->>D: dedupe(found)
    D-->>M: doublons fusionnés, sources jointes par +
    M->>Z: apply(found)
    Z-->>M: findings des tests retirés ou groupés, zst
    M->>TH: model(inv)
    TH-->>M: tm : kind, routes, auth, données personnelles
    M->>TH: adjust(found, tm)
    TH-->>M: sévérités déplacées d'un niveau au plus
    M->>CV: compute(inv, {}, tools, axes, zst)
    M->>W: found, meta
    W-->>M: premier rapport complet sur disque
```

## 6. Diagramme de classes

```mermaid
classDiagram
    class RuleCatalogue {
        <<module references>>
        +dict R
        +rule(id, axis, title, severity, refs, fix)
        +get(id) dict
        +rules_for_axis(axis) list
        +cheat_sheet(id) tuple
    }
    class mk {
        <<function rules/__init__>>
        +mk(rid, fi, line, detail, snippet, severity, title, source, confidence) Finding
    }
    class RuleModule {
        <<interface>>
        +run(inv) list~Finding~
    }
    class a11y
    class security
    class green
    class ecoindex {
        +run(inv) tuple~pages, findings~
    }
    class known_vulns
    class infra
    class server
    class ToolsExt {
        <<module tools_ext>>
        +which(name) str
        +run_all(inv, cfg) tuple~findings, status~
        +gitleaks(inv, exe)
        +osv(inv, exe, offline)
        +semgrep(inv, exe)
        +html_validate(inv, exe)
        +creedengo(inv, exe)
    }
    class Cascade {
        +str page_bg
        +dict vars
        +list~Node~ nodes
        +resolve()
        +background()
        +behind()
    }
    class Tag {
        +str name
        +dict attrs
        +int line
        +has(attr)
        +get(attr)
    }
    class Zones {
        <<module zones>>
        +is_test(path) bool
        +apply(findings) tuple
    }
    class Threat {
        <<module threat>>
        +model(inv) dict
        +adjust(findings, tm) dict
        +summary(tm, adj) str
    }
    class Finding

    RuleModule <|.. a11y
    RuleModule <|.. security
    RuleModule <|.. green
    RuleModule <|.. ecoindex
    security ..> known_vulns
    security ..> infra
    security ..> server
    green ..> infra
    green ..> server
    a11y ..> Cascade
    a11y ..> Tag
    RuleModule ..> mk
    ToolsExt ..> mk
    mk ..> RuleCatalogue
    mk ..> Finding : crée
    Zones ..> Finding : filtre
    Threat ..> Finding : ajuste severity, severity_note
```

`RuleModule` est un contrat implicite : chaque module expose `run(inv)`. Python ne déclare pas d'interface ici. `Finding` est détaillé dans [modele-de-donnees.md](../transverse/modele-de-donnees.md).

## 7. Scénarios problématiques

| Scénario | Déclencheur | Comportement | Sortie ou trace | Lot qui l'améliore |
| --- | --- | --- | --- | --- |
| Outil absent | gitleaks, osv-scanner ou semgrep introuvable | l'audit continue sans lui | `meta.tools[nom] = "not installed"`, visible dans le rapport et la matrice de couverture | aucun |
| Outil en erreur | exception levée dans le parseur | interceptée : « a failing tool must never block the audit » | `"error: …"` | aucun |
| Outil trop lent | plus de 600 s, ou 900 s pour osv et semgrep | `_run` renvoie `None` : 0 finding pour cet outil | `"0 finding(s)"` : **ambigu**, rien ne distingue un délai dépassé d'un dépôt propre | à ajouter : un statut `timeout` |
| Base osv périmée | base hors ligne de plus de 7 jours | essai en ligne, puis repli hors ligne | variantes essayées dans l'ordre | aucun |
| Pas de lockfile | `package.json` sans `package-lock.json` | osv-scanner reste muet sur les dépendances | `sec.no-lockfile` signalé ; la table hors ligne `known_vulns` prend le relais | **E** (lockfile généré dans une copie temporaire, déjà fait sur une autre branche) |
| **Faux positif : valeur d'exemple** | `.env.example`, `JWT_SECRET=remplacer-par-…` | gitleaks et `sec.secret` signalent un secret critique | faux positif en tête du Top 10 | **P** : filtre des valeurs d'exemple |
| **Faux positif : donnée de test** | `tests/x.test.js`, `motDePasse: "test-uniquement"` | `zones` baisse seulement la sévérité d'un niveau | faux positif majeur | **P** : ignorer les valeurs de test |
| **Faux positif : cascade CSS** | `a { color: var(--bleu) }` puis `.entete a { color: #fff }` | la règle la plus spécifique est ignorée | contraste 1,00:1 inventé | **P** : spécificité CSS |
| **Faux positif : `maxAge`** | `express.static(path.join(...), { maxAge: "7d" })` | la regex s'arrête au premier `)` | « served without HTTP caching » | **P** : parenthèse fermante équilibrée |
| **Faux négatif : SQL sur deux lignes** | `"SELECT … " +` puis `"WHERE … '" + ville + "'"` | la regex `sec.sqli` exige tout sur une ligne | injection critique absente sans modèle | **B9** |
| Faux négatifs Express | CSRF, helmet, dossier statique à la racine, secret par défaut, `Math.random()` | aucune règle | défauts trouvés seulement par un modèle fort | **B1 à B8** |
| Doublons d'outils | gitleaks et `sec.secret` sur la même ligne | `dedupe` fusionne et joint les sources (`rule+gitleaks`) ; une ligne d'écart est tolérée hors accessibilité | un seul finding | aucun |
| Bruit dans les tests | findings a11y, green ou http dans `tests/` | retirés ; les findings de sécurité sont baissés d'un niveau et groupés par règle et fichier | `zst`, puis la couverture | **P** (valeurs de test) |
| Sévérité ajustée à tort | outillage de dev pris pour du code servi | baissée d'un niveau au plus, jamais pour un secret ni pour gitleaks | `severity_note` explique le changement | aucun |
| Écriture du rapport impossible | disque plein, droits | `OSError` remonte et arrête l'audit | trace Python | aucun |

## 8. Lots de PLAN.md concernés

- **P** : précision (valeurs d'exemple, données de test, spécificité CSS, `green.cache`).
- **B** : nouvelles règles Express dans `audit/rules/express.py`, et `sec.sqli` sur plusieurs lignes.
- **C** : accessibilité (liens-boutons, contrastes en CSS seul, sauts de titres entre composants, carrousel).
- **E** : dépendances placées sur `package.json`, runtimes en fin de vie, `.gitignore`.
- **F2** : routes appelées mais absentes du serveur. C'est un constat « à confirmer », donc **dans le périmètre** de la détection.
- **I** : écoconception côté client.

## 9. Écart avec la cible « détection seule »

Aucun agent n'intervient ici. Chaque finding porte la **remédiation de référence** de sa règle (`Finding.fix`, issu de `references.rule(...)`, ou le texte de mise à jour d'osv dans [`audit/tools_ext.py:207-217`](../../audit/tools_ext.py#L207)). C'est un texte statique, versionné et écrit à la main : la cible le conserve.
