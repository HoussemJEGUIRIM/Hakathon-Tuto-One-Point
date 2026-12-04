# Audit — homepedia_backend

> Généré par auditor le 04/12/2026 à 07:16 · durée 5 min
> Modèle : mistral-small (mammouth, proxy) · 112 appels LLM

## Synthèse

| Axe | Critique | Majeure | Mineure | Total |
|---|---|---|---|---|
| Accessibilité | 0 | 0 | 0 | 0 |
| Sécurité | 3 | 5 | 3 | 11 |
| Green IT | 0 | 3 | 2 | 5 |

## Corrections prioritaires

1. [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « s3_access_key » (4 occurrences) — `tests/test_settings.py` lignes 12, 41, 42, 43
2. [CRITIQUE] SEC-SECRET — Clé secrète ou mot de passe en dur dans le code — `tests/conftest.py` lignes 30, 31, 32, 33
3. [CRITIQUE] SEC-SECRET — Mot de passe ou clé API codé en dur dans les tests — `tests/conftest.py` lignes 120, 122, 123
4. [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des entrées utilisateur dans le filtre de déposant (5 occurrences) — `streamlit_app.py` lignes 191, 195, 217, 221, 223
5. [MAJEURE] SEC-INPUT-VALIDATION — Accès direct à une clé non validée dans un dictionnaire — `src/formats/base.py` lignes 41, 43, 44, 45
6. [MAJEURE] SEC-INPUT-VALIDATION — Accès non sécurisé aux données JSON — `src/formats/stats.py` lignes 72, 73
7. [MAJEURE] SEC-INPUT-VALIDATION — Conversion directe d'un dictionnaire utilisateur sans validation — `src/formats/base.py:48`
8. [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des données JSON en entrée — `src/formats/stats.py:69`
9. [MAJEURE] GREEN-HEAVY-DEP — Importation d'une bibliothèque lourde pour une fonctionnalité spécifique — `src/loaders/tables.py:20`
10. [MAJEURE] GREEN-NO-CACHE — Calculations répétées sans cache — `src/transforms/tables_stats.py:75`

## Accessibilité

Aucun problème détecté sur les 44 fichiers analysés.

## Sécurité

### [CRITIQUE] SEC-SECRET — Clé secrète ou mot de passe en dur dans le code

- **Emplacement** : `tests/conftest.py` lignes 30, 31, 32, 33
- **Preuve** :

```python
"Max": ("password-max", "hp_max_" + "m" * 32),
```

- **Correction** : Utiliser des variables d'environnement ou un gestionnaire de secrets pour les identifiants de test
- **Source** : LLM · confiance 0.60 · `SEC-3b2c6488`

### [CRITIQUE] SEC-SECRET — Mot de passe ou clé API codé en dur dans les tests

- **Emplacement** : `tests/conftest.py` lignes 120, 122, 123
- **Preuve** :

```python
s3_access_key=Secr****"test-access"),
```

- **Correction** : Utiliser des variables d'environnement ou un gestionnaire de secrets pour les identifiants de test. Ne pas commettre de secrets réels dans le dépôt. Remplacer par des valeurs factices ou des mocks dans le code de test.
- **Source** : LLM · confiance 0.60 · `SEC-a0e3c282`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « s3_access_key » (4 occurrences)

- **Emplacement** : `tests/test_settings.py` lignes 12, 41, 42, 43
- **Preuve** :

```python
"s3_****_key": "****",
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.90 · `SEC-857c9125`

### [MAJEURE] SEC-INPUT-VALIDATION — Accès direct à une clé non validée dans un dictionnaire

- **Emplacement** : `src/formats/base.py` lignes 41, 43, 44, 45
- **Preuve** :

```python
published = payload["published_at"]
```

- **Correction** : Valider l'existence de la clé avant accès et vérifier le type des valeurs avant conversion. Utiliser un schéma de validation comme Pydantic ou un dictionnaire de validation explicite.
- **Source** : LLM · confiance 0.60 · `SEC-d16b9aa8`

### [MAJEURE] SEC-INPUT-VALIDATION — Conversion directe d'un dictionnaire utilisateur sans validation

- **Emplacement** : `src/formats/base.py:48`
- **Preuve** :

```python
for key, value in dict(payload["metadata"]).items()  # type: ignore[call-overload]
```

- **Correction** : Valider chaque clé et valeur du dictionnaire metadata avant conversion. Limiter la taille et la profondeur du dictionnaire pour éviter les attaques par déni de service.
- **Source** : LLM · confiance 0.60 · `SEC-fb826439`

### [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des données JSON en entrée

- **Emplacement** : `src/formats/stats.py:69`
- **Preuve** :

```python
payload: dict[str, Any] = json.loads(data)
```

- **Correction** : Ajouter une validation stricte du schéma JSON avant de l'utiliser, par exemple avec une bibliothèque comme Pydantic ou jsonschema pour vérifier la structure et les types attendus.
- **Source** : LLM · confiance 0.60 · `SEC-e25eaa09`

### [MAJEURE] SEC-INPUT-VALIDATION — Accès non sécurisé aux données JSON

- **Emplacement** : `src/formats/stats.py` lignes 72, 73
- **Preuve** :

```python
tables=tuple(_table(table) for table in payload["tables"]),
```

- **Correction** : Vérifier l'existence et le type des clés avant de les utiliser, par exemple avec payload.get("tables") et une validation appropriée.
- **Source** : LLM · confiance 0.60 · `SEC-1e43dd0b`

### [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des entrées utilisateur dans le filtre de déposant (5 occurrences)

- **Emplacement** : `streamlit_app.py` lignes 191, 195, 217, 221, 223
- **Preuve** :

```python
uploader_filter = st.text_input("Filtrer par déposant", max_chars=255,)
```

- **Correction** : Valider les entrées utilisateur côté serveur avant utilisation. Par exemple, utiliser une expression régulière pour autoriser uniquement les caractères alphanumériques et les espaces, ou implémenter une liste blanche de caractères autorisés.
- **Source** : LLM · confiance 0.60 · `SEC-61008d8e`

### [MINEURE] SEC-INSECURE-HTTP — Communication non chiffrée (http://)

- **Emplacement** : `tests/conftest.py:121`
- **Preuve** :

```python
s3_endpoint_url="http://s3.test",
```

- **Correction** : Utiliser https:// pour toute ressource ou API distante (OWASP A02).
- **Source** : statique · confiance 0.60 · `SEC-88634fba`

### [MINEURE] SEC-INSECURE-HTTP — Communication non chiffrée (http://)

- **Emplacement** : `tests/conftest.py:184`
- **Preuve** :

```python
base_url="http://test",
```

- **Correction** : Utiliser https:// pour toute ressource ou API distante (OWASP A02).
- **Source** : statique · confiance 0.60 · `SEC-337a568c`

### [MINEURE] SEC-INSECURE-HTTP — Communication non chiffrée (http://)

- **Emplacement** : `tests/test_settings.py:11`
- **Preuve** :

```python
"s3_endpoint_url": "http://s3.test",
```

- **Correction** : Utiliser https:// pour toute ressource ou API distante (OWASP A02).
- **Source** : statique · confiance 0.60 · `SEC-2a6aab6e`


## Green IT

### [MAJEURE] GREEN-HEAVY-DEP — Importation d'une bibliothèque lourde pour une fonctionnalité spécifique

- **Emplacement** : `src/loaders/tables.py:20`
- **Preuve** :

```python
import openpyxl
```

- **Correction** : Charger dynamiquement openpyxl uniquement lorsqu'un fichier Excel est détecté, ou envisager une alternative plus légère pour la lecture des fichiers XLSX.
- **Source** : LLM · confiance 0.60 · `GREEN-17bf793d`

### [MAJEURE] GREEN-NO-CACHE — Calculations répétées sans cache

- **Emplacement** : `src/transforms/tables_stats.py:75`
- **Preuve** :

```python
if not _is_identifier(column, present) and _is_numeric(parsed):
```

- **Correction** : Utiliser des variables globales ou un cache pour les résultats de `_is_identifier` et `_is_numeric` afin d'éviter le recalcul à chaque itération.
- **Source** : LLM · confiance 0.60 · `GREEN-2026da04`

### [MAJEURE] GREEN-HEAVY-DEP — Import d'une bibliothèque lourde pour une fonctionnalité simple

- **Emplacement** : `streamlit_app.py:11`
- **Preuve** :

```python
import plotly.graph_objects as go
```

- **Correction** : Remplacer Plotly par une bibliothèque plus légère comme Matplotlib ou utiliser uniquement les composants nécessaires de Plotly si le projet utilise déjà Plotly pour d'autres fonctionnalités. Si Plotly est indispensable, envisager de charger dynamiquement les composants utilisés.
- **Source** : LLM · confiance 0.60 · `GREEN-e82514fa`

### [MINEURE] GREEN-NO-CACHE — Fonction appelée trop souvent

- **Emplacement** : `src/transforms/tables_stats.py:98`
- **Preuve** :

```python
def _is_numeric(parsed: np.ndarray) -> bool:
```

- **Correction** : Optimiser la logique de détection numérique pour éviter d'appeler cette fonction à chaque colonne.
- **Source** : LLM · confiance 0.60 · `GREEN-8082e5de`

### [MINEURE] GREEN-NO-CACHE — Données non persistantes entre sessions

- **Emplacement** : `streamlit_app.py:513`
- **Preuve** :

```python
stats = cast(StatsFormat | None, st.session_state.get("stats"))
```

- **Correction** : Assurez-vous que le calcul est effectué une seule fois par session utilisateur et stocké dans st.session_state pour éviter de recalculer les statistiques à chaque rafraîchissement.
- **Source** : LLM · confiance 0.60 · `GREEN-7dbf4b39`


## Couverture et méthodologie

- Fichiers inventoriés : 44, analysés statiquement : 44.
- Analyse statique : règles déterministes par axe (exécution multiprocessus).
- LLM Accessibilité : 0 morceaux analysés, 0 non analysés.
- LLM Sécurité : 52 morceaux analysés, 0 non analysés.
- LLM Green IT : 50 morceaux analysés, 0 non analysés.

## Limites

- Les règles statiques sont des heuristiques : elles peuvent manquer des cas ou en signaler à tort.
- Les constats issus du LLM sont vérifiés (la preuve citée doit exister dans le code) mais restent à relire.
- La table de dépendances vulnérables embarquée n'est pas exhaustive : compléter avec npm audit / pip-audit.
- Le contraste n'est vérifié que lorsque les deux couleurs sont déclarées dans la même règle CSS.

## Annexe — À vérifier (confiance faible)

- [CRITIQUE] SEC-SECRET — Mot de passe ou clé API codé en dur dans les tests — `tests/conftest.py:139` (confiance 0.35)
- [MINEURE] GREEN-NO-CACHE — Calcul répété sans cache — `streamlit_app.py:489` (confiance 0.35)
