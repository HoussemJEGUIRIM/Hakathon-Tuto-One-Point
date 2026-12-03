# Audit — GreenHub-Frontend-Mobile-App

> Généré par auditor le 03/12/2026 à 14:11 · commit cible `5a9ae42` · durée 2 min
> Modèle : gemini-3.6-flash (gemini, mammouth, proxy) · 63 appels LLM

## Synthèse

| Axe | Critique | Majeure | Mineure | Total |
|---|---|---|---|---|
| Accessibilité | 0 | 1 | 1 | 2 |
| Sécurité | 12 | 1 | 0 | 13 |
| Green IT | 0 | 0 | 1 | 1 |

## Corrections prioritaires

1. [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password » (7 occurrences) — `test/features/auth/auth_api_service_test.dart` lignes 20, 24, 27, 28, 133, 202, 235
2. [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password » (4 occurrences) — `test/features/auth/auth_session_test.dart` lignes 49, 54, 99, 117
3. [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « forgotPassword » — `lib/app/router.dart:23`
4. [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « passwordEdit » — `lib/app/router.dart:34`
5. [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « _refreshTokenKey » — `lib/features/auth/data/token_storage.dart:19`
6. [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password » — `test/features/auth/password_composition_widget_test.dart:23`
7. [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password » — `test/features/home/home_screen_test.dart:88`
8. [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password » — `test/features/settings/settings_screen_test.dart:35`
9. [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password » — `test/features/settings/settings_screen_test.dart:266`
10. [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password » — `test/features/settings/settings_screen_test.dart:316`

## Accessibilité

### [MAJEURE] A11Y-LANG — Langue de la page non déclarée

- **Emplacement** : `web/index.html:2`
- **Preuve** :

```html
<html>
```

- **Correction** : Ajoutez l'attribut lang à la balise html, par exemple : <html lang="fr">
- **Source** : LLM + statique · confiance 0.98 · `A11Y-c5d81faf`

### [MINEURE] A11Y-HEADINGS — Page sans titre h1

- **Emplacement** : `web/index.html`
- **Correction** : Structurer les titres sans sauter de niveau (h1 puis h2 puis h3) avec un seul h1 par page (RGAA 9.1).
- **Source** : statique · confiance 0.80 · `A11Y-46985663`


## Sécurité

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « forgotPassword »

- **Emplacement** : `lib/app/router.dart:23`
- **Preuve** :

```
static const String forgotPassword = '/for****';
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.80 · `SEC-c87240ad`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « passwordEdit »

- **Emplacement** : `lib/app/router.dart:34`
- **Preuve** :

```
static const String passwordEdit = '/set****';
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.80 · `SEC-8e2d431e`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « _refreshTokenKey »

- **Emplacement** : `lib/features/auth/data/token_storage.dart:19`
- **Preuve** :

```
static const String _refreshTokenKey = 'auth****';
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.80 · `SEC-1c494e5f`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password » (7 occurrences)

- **Emplacement** : `test/features/auth/auth_api_service_test.dart` lignes 20, 24, 27, 28, 133, 202, 235
- **Preuve** :

```
password: 'Abcd****',
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.80 · `SEC-330e23ba`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password » (4 occurrences)

- **Emplacement** : `test/features/auth/auth_session_test.dart` lignes 49, 54, 99, 117
- **Preuve** :

```
await session.login(email: 'ada@example.com', password: 'MotD****');
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.80 · `SEC-7be031d9`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password »

- **Emplacement** : `test/features/auth/password_composition_widget_test.dart:23`
- **Preuve** :

```
password: 'ABCD****',
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.80 · `SEC-e4ece584`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password »

- **Emplacement** : `test/features/home/home_screen_test.dart:88`
- **Preuve** :

```
await session.login(email: 'ada@example.com', password: 'MotD****');
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.80 · `SEC-28676f7e`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password »

- **Emplacement** : `test/features/settings/settings_screen_test.dart:35`
- **Preuve** :

```
await session.login(email: 'ada@example.com', password: 'MotD****');
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.80 · `SEC-6a7d2a1d`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password »

- **Emplacement** : `test/features/settings/settings_screen_test.dart:266`
- **Preuve** :

```
const String password = 'Nouv****';
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.80 · `SEC-d74d4b2e`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password »

- **Emplacement** : `test/features/settings/settings_screen_test.dart:316`
- **Preuve** :

```
await session.login(email: 'ada@example.com', password: 'MotD****');
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.80 · `SEC-8a6f3cca`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « accessToken »

- **Emplacement** : `test/support/fake_auth.dart:14`
- **Preuve** :

```
accessToken: 'acce****',
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.80 · `SEC-7e43c1c8`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « refreshToken »

- **Emplacement** : `test/support/fake_auth.dart:15`
- **Preuve** :

```
refreshToken: 'refr****',
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.80 · `SEC-5c27790e`

### [MAJEURE] SEC-PERMISSIVE-CONFIG — Utilisation du trafic non chiffré

- **Emplacement** : `android/app/src/debug/AndroidManifest.xml:7`
- **Preuve** :

```
<application android:usesCleartextTraffic="true" />
```

- **Correction** : Définir android:usesCleartextTraffic="false" pour forcer le chiffrement des communications HTTP/HTTPS.
- **Source** : LLM · confiance 0.60 · `SEC-81df5706`


## Green IT

### [MINEURE] GREEN-IMG-FORMAT — Image dans un format peu efficace (PNG)

- **Emplacement** : `macos/Runner/Assets.xcassets/AppIcon.appiconset/app_icon_1024.png`
- **Preuve** :

```
macos/Runner/Assets.xcassets/AppIcon.appiconset/app_icon_1024.png : 100 Ko
```

- **Correction** : Convertir en WebP ou AVIF, généralement 30 à 50 % plus légers.
- **Source** : statique · confiance 0.70 · `GREEN-d491f899`


## Couverture et méthodologie

- Fichiers inventoriés : 238, analysés statiquement : 238.
- Analyse statique : règles déterministes par axe (exécution multiprocessus).
- LLM Accessibilité : 1 morceaux analysés, 0 non analysés.
- LLM Sécurité : 39 morceaux analysés, 0 non analysés.
- LLM Green IT : 23 morceaux analysés, 0 non analysés.

## Limites

- Les règles statiques sont des heuristiques : elles peuvent manquer des cas ou en signaler à tort.
- Les constats issus du LLM sont vérifiés (la preuve citée doit exister dans le code) mais restent à relire.
- La table de dépendances vulnérables embarquée n'est pas exhaustive : compléter avec npm audit / pip-audit.
- Le contraste n'est vérifié que lorsque les deux couleurs sont déclarées dans la même règle CSS.

Erreurs rencontrées pendant l'analyse (2) :

- provider gemini indisponible : trop de requêtes (HTTP 429)
- provider ollama indisponible : connexion impossible (ConnectError)
