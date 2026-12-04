# Scénarios problématiques : catalogue consolidé

[← Vue d'ensemble](README.md)

Ce catalogue rassemble les cas d'échec de toutes les étapes. Le détail de chaque cas se trouve dans la fiche de son étape.

Les scénarios sont classés en trois familles :

1. **Robustesse** : l'audit doit aller au bout et produire un rapport.
2. **Qualité de la détection** : un constat faux entre dans le rapport, ou un vrai défaut en sort.
3. **Sécurité de Prisme** : l'outil ne doit pas devenir un risque pour le dépôt audité ni pour le poste qui le lance.

Gravité :

- 🔴 : l'audit ne produit pas de rapport, ou le rapport est trompeur.
- 🟠 : le rapport est dégradé mais le signale.
- 🟢 : le cas est absorbé sans perte.

## Principe de résilience

```mermaid
flowchart LR
    A[Échec d'un appel modèle] --> B{Type d'erreur}
    B -- JSON invalide --> C[2 nouvelles tentatives avec l'erreur]
    C -- toujours invalide --> N[None : l'agent continue sans ce résultat]
    B -- HTTP 429 ou 5xx --> D[Attente puis nouvel essai, Retry-After]
    D -- échecs répétés --> E[Disjoncteur ouvert 60 s]
    B -- quota, auth, connexion --> F{Backend suivant dans la chaîne ?}
    E --> F
    F -- oui --> G[Rejouer l'appel sur le backend suivant, noter le changement]
    F -- non --> N
    N --> H[Repli déterministe : ordre de lecture, constat inchangé ou extrait ignoré]
    H --> I[Le rapport tools existe déjà : jamais de perte totale]
```

## 1. Robustesse

| Gravité | Scénario | Étape | Détection | Réaction | Trace dans le rapport |
| --- | --- | --- | --- | --- | --- |
| 🔴 | Clone git impossible | 01 | code de retour de `git clone` | `sys.exit`, aucun rapport | console |
| 🔴 | Dossier cible absent | 01 | `is_dir()` | `sys.exit` | console |
| 🟢 | Axe inconnu dans `--axes` | 01 | comparé à `AXIS_LABEL` | `ap.error` avant tout travail | console (corrigé) |
| 🔴 | Disque plein ou droits refusés à l'écriture du rapport final | 09 | `OSError` non intercepté | arrêt ; le dernier rapport `tools` ou `partial` reste | trace Python. **À corriger** |
| 🟠 | `--deadline` invalide ou déjà passée | 01 | regex, comparaison avec l'heure | `sys.exit` avant tout travail | console |
| 🟠 | Backend injoignable au démarrage | 02 | `check()` | `Fallback` passe au backend suivant ; à défaut, « outils seuls » | `meta.engine = "tools only"` |
| 🟠 | Changement de backend en cours d'audit | toutes, via la couche LLM | erreur dure, ou 3 erreurs de suite | l'appel est rejoué sur le backend suivant | note en tête du rapport, `source` de chaque constat |
| 🟠 | Tous les fournisseurs saturés | 05 | `available()` faux | attente de 180 s, puis arrêt des auditeurs | `COVERAGE.stopped = "backend unavailable"` |
| 🟠 | Échéance atteinte | 04 à 08 | `deadline_ts` moins la réserve | explorateur sauté, auditeurs arrêtés, constats non revus passés en `to_confirm` | bandeau « Partial report », `meta.partial` |
| 🟠 | Budget de temps ou plafond d'appels atteint | 05 | `budget_minutes`, `max_tasks` | arrêt des auditeurs, fichiers non lus listés | `COVERAGE.stopped`, `files_unread` |
| 🟠 | Ctrl+C | 04 à 08 | `KeyboardInterrupt` | rapport partiel immédiat, code 130 ; une relance repart du cache | `partial = "interrupted with Ctrl+C"` |
| 🟠 | Outil externe absent, en erreur ou trop lent | 03 | `which()`, exception, délai dépassé | l'audit continue sans cet outil | `meta.tools[nom]` ; **un délai dépassé s'affiche comme « 0 finding(s) »** |
| 🟠 | Code trop gros pour la passe d'ensemble | 05 | longueur comparée à la limite | passe sautée pour cet axe | `COVERAGE.wide_angle` |
| 🟠 | Fichier tronqué : plus de 3 extraits | 05 | `max_chunks_per_file` | la fin du fichier n'est pas lue par le modèle | `COVERAGE.truncated_files` |
| 🟢 | JSON invalide | couche LLM | `extract_json`, `validate` | 2 nouvelles tentatives, puis `None` | `prompts.jsonl` |
| 🟢 | Mode JSON refusé par le fournisseur | couche LLM | 400 « response_format » | dégradation `json_schema`, puis `json_object`, puis `none` | — |
| 🟢 | Cache disque corrompu | couche LLM | `JSONDecodeError` | l'appel est refait | — |
| 🟢 | Fichier de plus de 1,5 Mo, illisible ou minifié | 02 | taille, `OSError`, heuristique | ignoré par la lecture | couverture |
| 🟢 | Écriture d'un rapport partiel ou de l'index impossible | 05, 09 | `OSError` | consigné, ou ignoré | console |

## 2. Qualité de la détection

| Gravité | Scénario | Étape | Exemple mesuré le 4 décembre | Réaction actuelle | Lot qui le corrige |
| --- | --- | --- | --- | --- | --- |
| 🟢 | **Faux positif d'une règle sur un site propre** | 03 | « Secret committed », **critique**, sur `.env.example:4` (piscine) | valeur d'exemple ou de test écartée (`dummy_secret`), second avis sur les secrets d'exemple | **P** et **V3**, faits |
| 🟢 | **Vrai défaut rejeté par un petit modèle** | 06 | injection SQL de `trajets.js:17` et IDOR de `compte.js:28` rejetées par qwen | `to_confirm` si le modèle n'est pas dans `[review] trusted_verifiers` | **V1**, fait |
| 🟢 | **Vraie faille rejetée par un mot-clé** | 06 | « Unlimited bookings per swimmer per slot » exclue par « rate limit » | exclusion sur le titre, en mots entiers ; un sujet exclu passe en `to_confirm` | **V2**, fait |
| 🟢 | **Injection SQL invisible sans modèle fort** | 03 | requête concaténée sur deux lignes | lignes jointes avant les regex SQL | **B9**, fait |
| 🟢 | Faux positif de contraste (cascade CSS) | 03 | ratio 1,00:1 inventé sur `style.css:16` | spécificité CSS appliquée | **P**, fait |
| 🟢 | Faux positif de cache (`maxAge` non vu) | 03 | `server.js:29` | appel lu jusqu'à sa parenthèse fermante | **P**, fait |
| 🟢 | Donnée de test prise pour un secret | 03 | `tests/creneaux.test.js:4` | valeur de test écartée | **P**, fait |
| 🟠 | Constat du modèle inventé | 06 | extrait introuvable | rejet déterministe | 🟢 déjà géré |
| 🟠 | Constat du modèle mal placé | 05 | IDOR sur `db.js:10` au lieu de `compte.js:29` | rejeté à raison, défaut perdu | **D1** |
| 🟠 | Mauvais identifiant de règle | 05 | `Math.random()` rangé en `sec.weak-hash` | — | **D3**, **B6** |
| 🟠 | Constat sans référence | 05 | `a11y.llm`, `green.llm` | rapport sans critère RGAA ni RGESN | **D4** |
| 🟢 | Doublon entre une règle et le modèle | 08 | `green.select-star` et « Excess data in SQL query » | fusionnés dans le constat de règle (`merge_model_into_rules`) | **V4**, fait |
| 🟠 | Faux problème caché par le CSS | 06 | carte décorative en `display: none` | `to_confirm` à tort | **D2** |
| 🟢 | Défauts Express classiques absents sans modèle | 03 | CSRF, helmet, dossier statique à la racine, secret par défaut | `audit/rules/express.py` | **B1 à B6, B8**, faits ; B7 à faire |
| 🟠 | Dépendance placée sur le lockfile ou sur `package.json:1` | 03 | 13 constats sur la ligne 1 | non compté par le banc | **E1**, **E2** |
| 🟢 | Route appelée mais absente du serveur | 03 | `fetch("/api/reserver/…")`, `connexion.html` absente | constat `to_confirm` (`audit/rules/endpoints.py`) | **F2**, fait |
| 🟢 | Top 10 déséquilibré | 09 | 10 constats sur 10 en sécurité, dépendances transitives en tête | 2 places par axe, une ligne pour les dépendances (`audit/priorities.py`) | **G1**, fait |
| 🟢 | Second avis absent, sans trace | 06 | `None`, ou `verify_max` dépassé | constat `kept` avec la mention « No second opinion » | fait |
| 🟠 | Zones à risque de l'explorateur ignorées | 04 | `risk_areas` produit mais jamais lu | — | **D5** |
| 🟢 | Ligne approximative du modèle | 06 | à ±3 lignes près | ligne recalée | — |
| 🟢 | Constat en double entre outils | 03, 08 | gitleaks et `sec.secret` | fusion, sources reliées par `+` | — |
| 🟢 | Rapport qui mélange deux modèles | couche LLM | repli silencieux sur qwen | rapports finaux lancés avec `--fallback none` | procédure du plan |

## 3. Sécurité de Prisme

| Gravité | Scénario | Étape | Protection |
| --- | --- | --- | --- |
| 🟢 | Injection de prompt dans le code audité (« ignore previous instructions ») | 04, 05, 06 | `GUARD` dans chaque prompt système ; code entouré de `<<<CODE … CODE>>>` et présenté comme une donnée ; agents sans aucune action d'écriture ; **ils ne produisent aucun correctif** |
| 🟢 | Évasion de chemin par l'explorateur | 04 | `_safe()` : le chemin résolu doit rester sous la racine ; `read_file` ne lit que l'inventaire |
| 🟢 | Fuite d'un secret du dépôt audité vers le modèle ou dans les journaux | 04, 05, 09 | `redact_line` sur chaque ligne envoyée (`numbered`) et sur chaque extrait ; gitleaks lancé avec `--redact`. Un secret d'un format inconnu et sans mot-clé peut encore passer |
| 🟢 | Exécution du code audité | toutes | aucune : Prisme lit les fichiers. L'option `--run-tests` (F3) est hors du périmètre de la détection |
| 🟢 | Liens symboliques vers l'extérieur du dépôt | 02 | ignorés |
| 🟠 | Clone d'une URL non fiable | 01 | `git clone --depth 200` sans exécution de hooks ; le code n'est jamais exécuté |

## Pourquoi la détection seule réduit les risques

Avec un correcteur, il existe des scénarios qui **n'ont plus lieu d'être** en détection seule :

| Scénario | Ce qui s'est passé | En détection seule |
| --- | --- | --- |
| Correctif « prouvé » qui casse l'application | hash qui empêche la connexion, filtre refusé, `.env` toujours versionné (point 1 de « Déjà fait ») | aucun correctif produit |
| Deux correctifs sur les mêmes lignes | `git apply` impossible (point 7) | aucun diff |
| Diff en CRLF refusé par `git apply` | point 10 | aucun diff |
| Explication de correctif tronquée | point 9 | aucune explication rédigée par le modèle |
| Injection de prompt qui pousse un correctif malveillant | risque théorique | aucun code produit par le modèle |
