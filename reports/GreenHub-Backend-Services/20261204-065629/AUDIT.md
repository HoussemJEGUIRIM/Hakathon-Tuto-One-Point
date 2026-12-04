# Audit — GreenHub-Backend-Services

> Généré par auditor le 04/12/2026 à 07:03 · durée 7 min
> Modèle : mistral-small (mammouth, proxy) · 175 appels LLM

## Synthèse

| Axe | Critique | Majeure | Mineure | Total |
|---|---|---|---|---|
| Accessibilité | 0 | 0 | 0 | 0 |
| Sécurité | 16 | 2 | 0 | 18 |
| Green IT | 0 | 1 | 4 | 5 |

## Corrections prioritaires

1. [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « access_token » (8 occurrences) — `backend/tests/unit/test_auth_session_router.py` lignes 39, 99, 117, 118, 215, 237, 252, 269
2. [CRITIQUE] SEC-SECRET — Secret en clair : mot de passe dans une URL de connexion — `backend/alembic.ini:4`
3. [CRITIQUE] SEC-SECRET — Secret en clair : valeur de « POSTGRES_PASSWORD » — `.github/workflows/backend-tests.yml:31`
4. [CRITIQUE] SEC-SECRET — Secret en clair : mot de passe dans une URL de connexion — `.github/workflows/backend-tests.yml:45`
5. [CRITIQUE] SEC-SECRET — Secret en clair : valeur de « POSTGRES_PASSWORD » — `.github/workflows/ci-cd.yml:35`
6. [CRITIQUE] SEC-SECRET — Secret en clair : mot de passe dans une URL de connexion — `.github/workflows/ci-cd.yml:47`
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

- **Correction** : Ne pas stocker les identifiants de base de données en clair dans les fichiers de configuration. Utiliser des variables d'environnement ou un gestionnaire de secrets pour injecter les valeurs au runtime.
- **Source** : LLM + statique · confiance 0.98 · `SEC-1ebf3c39`

### [CRITIQUE] SEC-CMD-INJECTION — Injection de commande via arguments non validés

- **Emplacement** : `backend/run-migrations.sh:4`
- **Preuve** :

```
exec "$@"
```

- **Correction** : Remplacer l'utilisation de exec "$@" par une validation stricte des arguments ou une liste blanche de commandes autorisées. Éviter d'exécuter des arguments utilisateur directement dans une commande shell.
- **Source** : LLM · confiance 0.60 · `SEC-c31a07a9`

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

### [MAJEURE] SEC-PERMISSIVE-CONFIG — Mode de débogage activé dans uvicorn

- **Emplacement** : `backend/Dockerfile.dev:20`
- **Preuve** :

```
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
```

- **Correction** : Supprimer le flag --reload en production et utiliser un serveur WSGI dédié pour le développement.
- **Source** : LLM · confiance 0.60 · `SEC-800cc4f6`

### [MAJEURE] SEC-SQL-INJECTION — Injection SQL dans la création de base de données

- **Emplacement** : `backend/tests/integration/conftest.py:124`
- **Preuve** :

```python
text(f'CREATE DATABASE "{url.database}"')
```

- **Correction** : Utiliser une requête paramétrée ou valider/sanitizer le nom de la base de données avant de l'insérer dans la requête SQL. Éviter l'interpolation de chaînes dans les requêtes SQL.
- **Source** : LLM · confiance 0.60 · `SEC-25254d55`


## Green IT

### [MAJEURE] GREEN-HEAVY-DEP — Importation d'une bibliothèque lourde pour quelques fonctions

- **Emplacement** : `backend/utils/security.py:7`
- **Preuve** :

```python
import jwt
```

- **Correction** : Utiliser une alternative légère comme python-jose ou implémenter manuellement les fonctions JWT nécessaires
- **Source** : LLM · confiance 0.60 · `GREEN-25379156`

### [MINEURE] GREEN-NO-CACHE — Données fréquemment requêtées sans mise en cache

- **Emplacement** : `backend/repositories/base.py:19`
- **Preuve** :

```python
return self.db.query(self.model).all()
```

- **Correction** : Ajouter un mécanisme de cache (ex: Redis) pour éviter de requêter la base de données à chaque appel de get_all().
- **Source** : LLM · confiance 0.60 · `GREEN-3bcbd818`

### [MINEURE] GREEN-NO-CACHE — Données récupérées plusieurs fois sans mise en cache

- **Emplacement** : `backend/tests/integration/test_auth_register.py:113`
- **Preuve** :

```python
assert len(UserRepository(db_session).get_all()) == 2
```

- **Correction** : Stocker le résultat de UserRepository(db_session).get_all() dans une variable avant les assertions pour éviter de requêter plusieurs fois la base de données.
- **Source** : LLM · confiance 0.60 · `GREEN-a1e0889b`

### [MINEURE] GREEN-NO-CACHE — Données récupérées plusieurs fois sans mise en cache

- **Emplacement** : `backend/tests/integration/test_auth_register.py:133`
- **Preuve** :

```python
assert len(UserRepository(db_session).get_all()) == 1
```

- **Correction** : Stocker le résultat de UserRepository(db_session).get_all() dans une variable avant les assertions pour éviter de requêter plusieurs fois la base de données.
- **Source** : LLM · confiance 0.60 · `GREEN-8153a56d`

### [MINEURE] GREEN-NO-CACHE — Données récupérées plusieurs fois sans mise en cache

- **Emplacement** : `backend/tests/integration/test_auth_register.py:146`
- **Preuve** :

```python
assert UserRepository(db_session).get_all() == []
```

- **Correction** : Stocker le résultat de UserRepository(db_session).get_all() dans une variable avant les assertions pour éviter de requêter plusieurs fois la base de données.
- **Source** : LLM · confiance 0.60 · `GREEN-8704a209`


## Couverture et méthodologie

- Fichiers inventoriés : 62, analysés statiquement : 62.
- Analyse statique : règles déterministes par axe (exécution multiprocessus).
- LLM Accessibilité : 0 morceaux analysés, 0 non analysés.
- LLM Sécurité : 104 morceaux analysés, 0 non analysés.
- LLM Green IT : 66 morceaux analysés, 0 non analysés.

## Limites

- Les règles statiques sont des heuristiques : elles peuvent manquer des cas ou en signaler à tort.
- Les constats issus du LLM sont vérifiés (la preuve citée doit exister dans le code) mais restent à relire.
- La table de dépendances vulnérables embarquée n'est pas exhaustive : compléter avec npm audit / pip-audit.
- Le contraste n'est vérifié que lorsque les deux couleurs sont déclarées dans la même règle CSS.

Erreurs rencontrées pendant l'analyse (2) :

- provider gemini indisponible : requête refusée (HTTP 400) : [{   "error": {     "code": 400,     "message": "* GenerateContentRequest.model: unexpected model name format\n",     "status": "INVALID_ARGUMENT"   } } ]
- provider ollama indisponible : connexion impossible (ConnectError)

## Annexe — À vérifier (confiance faible)

- [CRITIQUE] SEC-AUTH — Authentification insuffisante pour le déploiement — `.github/workflows/ci-cd.yml:129` (confiance 0.35)
- [CRITIQUE] SEC-SECRET — Clé secrète codée en dur dans les tests — `backend/tests/conftest.py:22` (confiance 0.35)
- [MINEURE] GREEN-NO-CACHE — Mise en cache inappropriée des paramètres — `backend/config/settings.py:33` (confiance 0.35)
