# Audit — audit-05-piscine-main

> Généré par auditor le 04/12/2026 à 09:56 · durée 2 min
> Modèle : mistral-small (mammouth, proxy) · 28 appels LLM

## Synthèse

| Axe | Critique | Majeure | Mineure | Total |
|---|---|---|---|---|
| Accessibilité | 0 | 1 | 0 | 1 |
| Sécurité | 3 | 0 | 1 | 4 |
| Green IT | 1 | 1 | 4 | 6 |

## Corrections prioritaires

1. [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « jsonwebtoken » — `package.json:22`
2. [CRITIQUE] GREEN-REQUEST-IN-LOOP — Requête réseau répétée en boucle (polling) — `public/js/app.js:58`
3. [CRITIQUE] SEC-SECRET — Mot de passe en dur dans un commentaire — `scripts/initialiser.js:1`
4. [CRITIQUE] SEC-SECRET — Mot de passe codé en dur dans les tests — `tests/creneaux.test.js:4`
5. [MAJEURE] A11Y-IMG-ALT — Image sans texte alternatif — `public/index.html:68`
6. [MAJEURE] GREEN-DOM-IN-LOOP — Mise à jour du DOM élément par élément dans une boucle — `public/js/app.js:24`
7. [MINEURE] GREEN-THIRD-PARTY — Dépendance externe non critique — `src/routes/auth.js` lignes 1, 2, 3, 4
8. [MINEURE] SEC-UNPINNED-DEP — Aucun lockfile versionné à côté du manifeste — `package.json`
9. [MINEURE] GREEN-IMG-LAZY — Image chargée sans lazy loading — `public/index.html:14`
10. [MINEURE] GREEN-IMG-LAZY — Image chargée sans lazy loading — `public/index.html:43`

## Accessibilité

### [MAJEURE] A11Y-IMG-ALT — Image sans texte alternatif

- **Emplacement** : `public/index.html:68`
- **Preuve** :

```html
<img src="img/plan.svg" width="480" height="300">
```

- **Correction** : Ajouter un attribut alt décrivant l'image, ou alt="" si elle est purement décorative (RGAA 1.1, WCAG 1.1.1).
- **Source** : statique · confiance 0.90 · `A11Y-81d5353f`


## Sécurité

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « jsonwebtoken »

- **Emplacement** : `package.json:22`
- **Preuve** :

```json
"jsonwebtoken": "****"
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.60 · `SEC-2b70def4`

### [CRITIQUE] SEC-SECRET — Mot de passe en dur dans un commentaire

- **Emplacement** : `scripts/initialiser.js:1`
- **Preuve** :

```javascript
// Crée le schéma et un compte de démonstration (mot de passe : demo-piscine, à changer)
```

- **Correction** : Supprimer le mot de passe du commentaire et utiliser une variable d'environnement ou un système de gestion des secrets pour le stocker.
- **Source** : LLM · confiance 0.60 · `SEC-012ba8d2`

### [CRITIQUE] SEC-SECRET — Mot de passe codé en dur dans les tests

- **Emplacement** : `tests/creneaux.test.js:4`
- **Preuve** :

```javascript
const FIXTURE = { email: "nageur@test.example", motDePasse: "test-uniquement" };
```

- **Correction** : Ne pas inclure de mots de passe ou de secrets dans le code source. Utiliser des variables d'environnement ou un gestionnaire de secrets pour les identifiants de test.
- **Source** : LLM · confiance 0.60 · `SEC-1492dc11`

### [MINEURE] SEC-UNPINNED-DEP — Aucun lockfile versionné à côté du manifeste

- **Emplacement** : `package.json`
- **Preuve** :

```json
package.json sans lockfile (npm)
```

- **Correction** : Générer et commiter le lockfile (package-lock.json, poetry.lock, composer.lock...) pour figer les versions réellement installées.
- **Source** : statique · confiance 0.80 · `SEC-873b24d0`


## Green IT

### [CRITIQUE] GREEN-REQUEST-IN-LOOP — Requête réseau répétée en boucle (polling)

- **Emplacement** : `public/js/app.js:58`
- **Preuve** :

```javascript
setInterval(chargerAffluence, 60 * 1000);
```

- **Correction** : Remplacer le polling par un système de notifications push (WebSocket, Server-Sent Events) ou utiliser un mécanisme de rafraîchissement conditionnel basé sur des événements.
- **Source** : LLM · confiance 0.60 · `GREEN-78559554`

### [MAJEURE] GREEN-DOM-IN-LOOP — Mise à jour du DOM élément par élément dans une boucle

- **Emplacement** : `public/js/app.js:24`
- **Preuve** :

```javascript
for (const c of creneaux) {
```

- **Correction** : Construire une chaîne HTML complète en mémoire puis l'injecter en une seule fois avec innerHTML pour réduire les reflows et les opérations DOM coûteuses.
- **Source** : LLM · confiance 0.60 · `GREEN-57adc586`

### [MINEURE] GREEN-IMG-LAZY — Image chargée sans lazy loading

- **Emplacement** : `public/index.html:14`
- **Preuve** :

```html
<img src="img/logo.svg" alt="Piscine des Tilleuls" width="160" height="40">
```

- **Correction** : Ajouter l'attribut loading='lazy' à la balise img pour charger l'image uniquement quand elle entre dans la zone visible.
- **Source** : LLM + statique · confiance 0.75 · `GREEN-d609f110`

### [MINEURE] GREEN-IMG-LAZY — Image chargée sans lazy loading

- **Emplacement** : `public/index.html:43`
- **Preuve** :

```html
<img src="img/vague.svg" alt="" class="separateur">
```

- **Correction** : Ajouter l'attribut loading='lazy' à la balise img pour charger l'image uniquement quand elle entre dans la zone visible.
- **Source** : LLM + statique · confiance 0.75 · `GREEN-1ddb0772`

### [MINEURE] GREEN-IMG-LAZY — Image chargée sans lazy loading

- **Emplacement** : `public/index.html:68`
- **Preuve** :

```html
<img src="img/plan.svg" width="480" height="300">
```

- **Correction** : Ajouter l'attribut loading='lazy' à la balise img pour charger l'image uniquement quand elle entre dans la zone visible.
- **Source** : LLM + statique · confiance 0.75 · `GREEN-f16737de`

### [MINEURE] GREEN-THIRD-PARTY — Dépendance externe non critique

- **Emplacement** : `src/routes/auth.js` lignes 1, 2, 3, 4
- **Preuve** :

```javascript
const bcrypt = require("bcrypt");
```

- **Correction** : Utiliser un framework léger ou vérifier si express est nécessaire pour ce fichier spécifique (ex: utiliser des routes natives de Node.js si possible).
- **Source** : LLM · confiance 0.60 · `GREEN-b882a4a2`


## Couverture et méthodologie

- Fichiers inventoriés : 19, analysés statiquement : 19.
- Analyse statique : règles déterministes par axe (exécution multiprocessus).
- LLM Accessibilité : 3 morceaux analysés, 0 non analysés.
- LLM Sécurité : 11 morceaux analysés, 0 non analysés.
- LLM Green IT : 11 morceaux analysés, 0 non analysés.

## Limites

- Les règles statiques sont des heuristiques : elles peuvent manquer des cas ou en signaler à tort.
- Les constats issus du LLM sont vérifiés (la preuve citée doit exister dans le code) mais restent à relire.
- La table de dépendances vulnérables embarquée n'est pas exhaustive : compléter avec npm audit / pip-audit.
- Le contraste n'est vérifié que lorsque les deux couleurs sont déclarées dans la même règle CSS.

## Annexe — À vérifier (confiance faible)

- [CRITIQUE] SEC-SQL-INJECTION — Injection SQL via paramètre de tri — `src/routes/creneaux.js:14` (confiance 0.35)
- [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation de l'entrée utilisateur pour le tri — `src/routes/creneaux.js:10` (confiance 0.35)
