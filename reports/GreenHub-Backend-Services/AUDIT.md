# Audit — GreenHub-Backend-Services

> Généré par auditor le 03/12/2026 à 14:22 · commit cible `3cdc728` · durée 1 min
> Modèle : mistral-small (mammouth, proxy) · 12 appels LLM
> ⚠ Rapport partiel : interruption (Ctrl+C), 156 morceaux de code non analysés par le LLM (voir Couverture)

## Synthèse

| Axe | Critique | Majeure | Mineure | Total |
|---|---|---|---|---|
| Accessibilité | 0 | 0 | 0 | 0 |
| Sécurité | 15 | 0 | 0 | 15 |
| Green IT | 0 | 0 | 0 | 0 |

## Corrections prioritaires

1. [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « access_token » (8 occurrences) — `backend/tests/unit/test_auth_session_router.py` lignes 39, 99, 117, 118, 215, 237, 252, 269
2. [CRITIQUE] SEC-SECRET — Secret en clair : valeur de « POSTGRES_PASSWORD » — `.github/workflows/backend-tests.yml:31`
3. [CRITIQUE] SEC-SECRET — Secret en clair : mot de passe dans une URL de connexion — `.github/workflows/backend-tests.yml:45`
4. [CRITIQUE] SEC-SECRET — Secret en clair : valeur de « POSTGRES_PASSWORD » — `.github/workflows/ci-cd.yml:35`
5. [CRITIQUE] SEC-SECRET — Secret en clair : mot de passe dans une URL de connexion — `.github/workflows/ci-cd.yml:47`
6. [CRITIQUE] SEC-SECRET — Secret en clair : mot de passe dans une URL de connexion — `backend/alembic.ini:4`
7. [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password_hash » — `backend/tests/integration/test_user_repository.py:25`
8. [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password_hash » — `backend/tests/unit/test_auth_profile_router.py:39`
9. [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « new_password » — `backend/tests/unit/test_auth_profile_router.py:184`
10. [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password_hash » — `backend/tests/unit/test_auth_router.py:46`

## Accessibilité

Aucun problème détecté sur les 62 fichiers analysés.

## Sécurité

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur de « POSTGRES_PASSWORD »

- **Emplacement** : `.github/workflows/backend-tests.yml:31`
- **Preuve** :

```yaml
POSTGRES_PASSWORD: ****
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.90 · `SEC-e7f72096`

### [CRITIQUE] SEC-SECRET — Secret en clair : mot de passe dans une URL de connexion

- **Emplacement** : `.github/workflows/backend-tests.yml:45`
- **Preuve** :

```yaml
postgresql+psycopg2://****:****@localhost:5432/****_test
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.90 · `SEC-7bfbe1de`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur de « POSTGRES_PASSWORD »

- **Emplacement** : `.github/workflows/ci-cd.yml:35`
- **Preuve** :

```yaml
POSTGRES_PASSWORD: ****
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.90 · `SEC-263c7359`

### [CRITIQUE] SEC-SECRET — Secret en clair : mot de passe dans une URL de connexion

- **Emplacement** : `.github/workflows/ci-cd.yml:47`
- **Preuve** :

```yaml
postgresql+psycopg2://****:****@localhost:5432/****_test
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.90 · `SEC-b64e66bd`

### [CRITIQUE] SEC-SECRET — Secret en clair : mot de passe dans une URL de connexion

- **Emplacement** : `backend/alembic.ini:4`
- **Preuve** :

```
sqlalchemy.url = driver://user:****@localhost/dbname
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.90 · `SEC-1ebf3c39`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password_hash »

- **Emplacement** : `backend/tests/integration/test_user_repository.py:25`
- **Preuve** :

```python
"password_hash": "pbkd****",
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.80 · `SEC-d04b1f58`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password_hash »

- **Emplacement** : `backend/tests/unit/test_auth_profile_router.py:39`
- **Preuve** :

```python
password_hash="pbkd****",
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.80 · `SEC-b18b5aa3`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « new_password »

- **Emplacement** : `backend/tests/unit/test_auth_profile_router.py:184`
- **Preuve** :

```python
json={"new_password": "Nouv****"},
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.80 · `SEC-fabd7faa`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password_hash »

- **Emplacement** : `backend/tests/unit/test_auth_router.py:46`
- **Preuve** :

```python
password_hash="pbkd****",
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.80 · `SEC-aa7f09c3`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « refresh_token »

- **Emplacement** : `backend/tests/unit/test_auth_schema.py:69`
- **Preuve** :

```python
RefreshSessionRequest(****_token="****")
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.60 · `SEC-b3ed99a9`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password_hash »

- **Emplacement** : `backend/tests/unit/test_auth_service.py:200`
- **Preuve** :

```python
password_****="****",
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.60 · `SEC-9fb6e5b1`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « new_password »

- **Emplacement** : `backend/tests/unit/test_auth_service.py:238`
- **Preuve** :

```python
PasswordChange(new_password="Nouv****"),
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.80 · `SEC-23293956`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « access_token » (8 occurrences)

- **Emplacement** : `backend/tests/unit/test_auth_session_router.py` lignes 39, 99, 117, 118, 215, 237, 252, 269
- **Preuve** :

```python
****s_token="****", refresh_token="rafr****", expires_in=900
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.80 · `SEC-8dbb2a7b`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password_hash »

- **Emplacement** : `backend/tests/unit/test_base_repository.py:53`
- **Preuve** :

```python
password_hash="pbkd****",
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.80 · `SEC-edb21b74`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password_hash »

- **Emplacement** : `backend/tests/unit/test_user_schema.py:170`
- **Preuve** :

```python
password_hash = "pbkd****"
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.80 · `SEC-5c2ab5c4`


## Green IT

Aucun problème détecté sur les 62 fichiers analysés.

## Couverture et méthodologie

- Fichiers inventoriés : 62, analysés statiquement : 62.
- Analyse statique : règles déterministes par axe (exécution multiprocessus).
- LLM Accessibilité : 0 morceaux analysés, 0 non analysés.
- LLM Sécurité : 6 morceaux analysés, 97 non analysés.
- LLM Green IT : 6 morceaux analysés, 59 non analysés.

Morceaux non analysés par le LLM :

- backend/migrations/versions/20261009_base.py:1-18 (green_it) : interruption (Ctrl+C)
- backend/models/session_model.py:1-47 (security) : interruption (Ctrl+C)
- backend/repositories/base.py:1-34 (green_it) : interruption (Ctrl+C)
- backend/repositories/session_repository.py:1-42 (security) : interruption (Ctrl+C)
- backend/models/session_model.py:1-47 (green_it) : interruption (Ctrl+C)
- backend/repositories/user_repository.py:1-19 (security) : interruption (Ctrl+C)
- backend/schemas/auth_schema.py:1-31 (green_it) : interruption (Ctrl+C)
- backend/repositories/session_repository.py:1-42 (green_it) : interruption (Ctrl+C)
- backend/schemas/user_schema.py:1-119 (green_it) : interruption (Ctrl+C)
- backend/models/user_model.py:1-31 (security) : interruption (Ctrl+C)
- backend/models/user_model.py:1-31 (green_it) : interruption (Ctrl+C)
- .env.example:1-15 (security) : interruption (Ctrl+C)
- backend/repositories/user_repository.py:1-19 (green_it) : interruption (Ctrl+C)
- database/utils/normalize_nutrition.py:107-224 (green_it) : interruption (Ctrl+C)
- backend/routers/dependencies.py:1-34 (security) : interruption (Ctrl+C)
- database/seed_nutrition.sql:1-56 (security) : interruption (Ctrl+C)
- backend/schemas/user_schema.py:1-119 (security) : interruption (Ctrl+C)
- backend/schemas/user_schema.py:110-163 (security) : interruption (Ctrl+C)
- backend/schemas/user_schema.py:110-163 (green_it) : interruption (Ctrl+C)
- backend/routers/auth_router.py:1-120 (green_it) : interruption (Ctrl+C)
- backend/routers/auth_router.py:111-126 (green_it) : interruption (Ctrl+C)
- backend/routers/health.py:1-26 (security) : interruption (Ctrl+C)
- backend/repositories/base.py:1-34 (security) : interruption (Ctrl+C)
- database/nutrition.json:2201-2320 (security) : interruption (Ctrl+C)
- .github/workflows/ci-cd.yml:1-120 (security) : interruption (Ctrl+C)
- backend/routers/health.py:1-26 (green_it) : interruption (Ctrl+C)
- backend/schemas/auth_schema.py:1-31 (security) : interruption (Ctrl+C)
- database/utils/normalize_nutrition.py:215-331 (security) : interruption (Ctrl+C)
- database/utils/normalize_nutrition.py:322-440 (green_it) : interruption (Ctrl+C)
- database/utils/normalize_nutrition.py:539-627 (green_it) : interruption (Ctrl+C)
- backend/routers/dependencies.py:1-34 (green_it) : interruption (Ctrl+C)
- database/seed_nutrition.sql:1-56 (green_it) : interruption (Ctrl+C)
- database/init/01-postgis.sql:1-120 (green_it) : interruption (Ctrl+C)
- database/init/01-postgis.sql:217-333 (green_it) : interruption (Ctrl+C)
- database/nutrition.json:111-230 (security) : interruption (Ctrl+C)
- database/nutrition.json:551-670 (security) : interruption (Ctrl+C)
- database/nutrition.json:991-1110 (security) : interruption (Ctrl+C)
- database/nutrition.json:1431-1550 (security) : interruption (Ctrl+C)
- backend/routers/auth_router.py:1-120 (security) : interruption (Ctrl+C)
- database/nutrition.json:2311-2430 (security) : interruption (Ctrl+C)
- backend/routers/auth_router.py:111-126 (security) : interruption (Ctrl+C)
- database/nutrition.json:2641-2760 (security) : interruption (Ctrl+C)
- backend/services/auth_service.py:1-118 (security) : interruption (Ctrl+C)
- backend/services/auth_service.py:1-118 (green_it) : interruption (Ctrl+C)
- backend/services/auth_service.py:109-172 (security) : interruption (Ctrl+C)
- backend/services/auth_service.py:109-172 (green_it) : interruption (Ctrl+C)
- backend/tests/conftest.py:1-61 (security) : interruption (Ctrl+C)
- backend/tests/conftest.py:1-61 (green_it) : interruption (Ctrl+C)
- backend/tests/integration/test_auth_login.py:1-118 (security) : interruption (Ctrl+C)
- backend/tests/integration/test_auth_login.py:1-118 (green_it) : interruption (Ctrl+C)
- … et 106 autres

## Limites

- Les règles statiques sont des heuristiques : elles peuvent manquer des cas ou en signaler à tort.
- Les constats issus du LLM sont vérifiés (la preuve citée doit exister dans le code) mais restent à relire.
- La table de dépendances vulnérables embarquée n'est pas exhaustive : compléter avec npm audit / pip-audit.
- Le contraste n'est vérifié que lorsque les deux couleurs sont déclarées dans la même règle CSS.

Erreurs rencontrées pendant l'analyse (2) :

- provider gemini indisponible : trop de requêtes (HTTP 429)
- provider ollama indisponible : connexion impossible (ConnectError)
