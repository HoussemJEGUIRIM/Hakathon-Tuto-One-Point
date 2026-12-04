# Audit — GreenHub-AI

> Généré par auditor le 03/12/2026 à 12:25 · commit cible `ddfe4f9` · durée 4 min
> Modèle : gemini-3.6-flash (mammouth, proxy) · 113 appels LLM

## Synthèse

| Axe | Critique | Majeure | Mineure | Total |
|---|---|---|---|---|
| Accessibilité | 0 | 0 | 0 | 0 |
| Sécurité | 1 | 0 | 1 | 2 |
| Green IT | 0 | 4 | 4 | 8 |

## Corrections prioritaires

1. [CRITIQUE] SEC-SECRET — Secret en clair : valeur de « id-token » — `.github/workflows/ci-cd.yml:62`
2. [MAJEURE] GREEN-REQUEST-IN-LOOP — Requête réseau / DB dans une boucle — `src/indexer.py:66`
3. [MAJEURE] GREEN-NO-CACHE — Appel de vérification et normalisation des collections sans mise en cache — `src/model.py:92`
4. [MAJEURE] GREEN-NO-CACHE — Lecture et parsing de fichier répétés sans mise en cache — `src/regions.py:235`
5. [MAJEURE] GREEN-REQUEST-IN-LOOP — Requête réseau dans une boucle (Vérification d'existence de collection) — `src/viewer.py:84`
6. [MINEURE] GREEN-HEAVY-ASSET — Image lourde (225 Ko) — `tests/data/test2.jpg`
7. [MINEURE] GREEN-IMG-FORMAT — Image dans un format peu efficace (JPEG) — `tests/data/test.jpeg`
8. [MINEURE] GREEN-IMG-FORMAT — Image dans un format peu efficace (JPG) — `tests/data/test2.jpg`
9. [MINEURE] SEC-INSECURE-HTTP — Communication non chiffrée (http://) — `tests/performance/conftest.py:44`
10. [MINEURE] GREEN-REQUEST-IN-LOOP — Requêtes réseau multiples exécutées dans une boucle — `tests/performance/stress_test.py:196`

## Accessibilité

Aucun problème détecté sur les 45 fichiers analysés.

## Sécurité

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur de « id-token »

- **Emplacement** : `.github/workflows/ci-cd.yml:62`
- **Preuve** :

```yaml
id-token: ****
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.90 · `SEC-3a058190`

### [MINEURE] SEC-INSECURE-HTTP — Communication non chiffrée (http://)

- **Emplacement** : `tests/performance/conftest.py:44`
- **Preuve** :

```python
transport=transport, base_url="http://testserver", timeout=30.0
```

- **Correction** : Utiliser https:// pour toute ressource ou API distante (OWASP A02).
- **Source** : statique · confiance 0.60 · `SEC-b6289557`


## Green IT

### [MAJEURE] GREEN-REQUEST-IN-LOOP — Requête réseau / DB dans une boucle

- **Emplacement** : `src/indexer.py:66`
- **Preuve** :

```python
if await self._repository.upsert(collection_name, point):
```

- **Correction** : Regrouper les points insérés et effectuer un appel d'insertion en lot (batch / bulk upsert) en dehors de la boucle pour réduire le nombre d'aller-retours réseau.
- **Source** : LLM · confiance 0.60 · `GREEN-33282c61`

### [MAJEURE] GREEN-NO-CACHE — Appel de vérification et normalisation des collections sans mise en cache

- **Emplacement** : `src/model.py:92`
- **Preuve** :

```python
for collection in response.collections:
```

- **Correction** : Mettre en cache la liste des collections Qdrant ou la résolution de la région (`_resolve_collection`) pour éviter de récupérer la liste des collections à chaque classification.
- **Source** : LLM · confiance 0.60 · `GREEN-f0363bca`

### [MAJEURE] GREEN-NO-CACHE — Lecture et parsing de fichier répétés sans mise en cache

- **Emplacement** : `src/regions.py:235`
- **Preuve** :

```python
raw: Any = json.loads(path.read_text(encoding="utf-8"))
```

- **Correction** : Mettre en cache le contenu du fichier JSON (par exemple avec `functools.lru_cache` ou une structure de données globale) pour éviter des I/O disque et des opérations de décodage synchrone répété à chaque appel de `lookup_by_name`.
- **Source** : LLM · confiance 0.60 · `GREEN-db96db1a`

### [MAJEURE] GREEN-REQUEST-IN-LOOP — Requête réseau dans une boucle (Vérification d'existence de collection)

- **Emplacement** : `src/viewer.py:84`
- **Preuve** :

```python
path for path in region_files if not await client.collection_exists(collection_name=path.stem)
```

- **Correction** : Effectuer un appel groupé pour lister toutes les collections existantes (ex: client.get_collections()) avant la boucle, puis filtrer localement.
- **Source** : LLM · confiance 0.60 · `GREEN-2639bc83`

### [MINEURE] GREEN-IMG-FORMAT — Image dans un format peu efficace (JPEG)

- **Emplacement** : `tests/data/test.jpeg`
- **Preuve** :

```
tests/data/test.jpeg : 140 Ko
```

- **Correction** : Convertir en WebP ou AVIF, généralement 30 à 50 % plus légers.
- **Source** : statique · confiance 0.70 · `GREEN-48054b00`

### [MINEURE] GREEN-HEAVY-ASSET — Image lourde (225 Ko)

- **Emplacement** : `tests/data/test2.jpg`
- **Preuve** :

```
tests/data/test2.jpg : 225 Ko
```

- **Correction** : Redimensionner l'image à sa taille d'affichage et la compresser (viser moins de 200 Ko), proposer srcset pour les écrans.
- **Source** : statique · confiance 0.90 · `GREEN-80b78f00`

### [MINEURE] GREEN-IMG-FORMAT — Image dans un format peu efficace (JPG)

- **Emplacement** : `tests/data/test2.jpg`
- **Preuve** :

```
tests/data/test2.jpg : 225 Ko
```

- **Correction** : Convertir en WebP ou AVIF, généralement 30 à 50 % plus légers.
- **Source** : statique · confiance 0.70 · `GREEN-a9b076b8`

### [MINEURE] GREEN-REQUEST-IN-LOOP — Requêtes réseau multiples exécutées dans une boucle

- **Emplacement** : `tests/performance/stress_test.py:196`
- **Preuve** :

```python
executor.submit(
```

- **Correction** : Regrouper les appels ou privilégier un traitement par lots (batch) plutôt que d'exécuter de multiples requêtes individuelles dans une boucle d'exécution.
- **Source** : LLM · confiance 0.60 · `GREEN-cdd82f1b`


## Couverture et méthodologie

- Fichiers inventoriés : 45, analysés statiquement : 45.
- Analyse statique : règles déterministes par axe (exécution multiprocessus).
- LLM Accessibilité : 0 morceaux analysés, 0 non analysés.
- LLM Sécurité : 64 morceaux analysés, 0 non analysés.
- LLM Green IT : 48 morceaux analysés, 0 non analysés.

## Limites

- Les règles statiques sont des heuristiques : elles peuvent manquer des cas ou en signaler à tort.
- Les constats issus du LLM sont vérifiés (la preuve citée doit exister dans le code) mais restent à relire.
- La table de dépendances vulnérables embarquée n'est pas exhaustive : compléter avec npm audit / pip-audit.
- Le contraste n'est vérifié que lorsque les deux couleurs sont déclarées dans la même règle CSS.

Erreurs rencontrées pendant l'analyse (2) :

- provider mammouth indisponible : trop de requêtes (HTTP 429)
- provider ollama indisponible : connexion impossible (ConnectError)
