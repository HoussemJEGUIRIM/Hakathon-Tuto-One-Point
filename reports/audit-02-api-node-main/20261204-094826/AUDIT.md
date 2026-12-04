# Audit — audit-02-api-node-main

> Généré par auditor le 04/12/2026 à 09:51 · durée 2 min
> Modèle : mistral-small (mammouth, proxy) · 32 appels LLM

## Synthèse

| Axe | Critique | Majeure | Mineure | Total |
|---|---|---|---|---|
| Accessibilité | 1 | 2 | 1 | 4 |
| Sécurité | 16 | 9 | 2 | 27 |
| Green IT | 3 | 3 | 7 | 13 |

## Corrections prioritaires

1. [CRITIQUE] SEC-SQL-INJECTION — Injection SQL potentielle (5 occurrences) — `src/routes/reservations.js` lignes 12, 26, 37, 42, 53
2. [CRITIQUE] SEC-SECRET — Identifiants SMTP en dur dans le code source — `src/utils/mail.js` lignes 9, 10
3. [CRITIQUE] SEC-INPUT-VALIDATION — Données utilisateur décodées sans validation — `src/utils/preferences.js` lignes 7, 8
4. [CRITIQUE] SEC-SECRET — Secret en clair : valeur de « JWT_SECRET » — `.env:3`
5. [CRITIQUE] SEC-SECRET — Secret en clair : valeur de « SMTP_PASSWORD » — `.env:6`
6. [CRITIQUE] SEC-SQL-INJECTION — Requête SQL construite par concaténation — `src/routes/auth.js:29`
7. [CRITIQUE] SEC-SQL-INJECTION — Requête SQL construite par concaténation — `src/routes/salles.js:14`
8. [CRITIQUE] SEC-SQL-INJECTION — Requête SQL construite par concaténation — `src/routes/salles.js:25`
9. [CRITIQUE] A11Y-IMG-ALT — Image sans texte alternatif — `src/templates/confirmation.html:10`
10. [CRITIQUE] SEC-CMD-INJECTION — Commande système construite à partir de données dynamiques — `src/routes/export.js:24`

## Accessibilité

### [CRITIQUE] A11Y-IMG-ALT — Image sans texte alternatif

- **Emplacement** : `src/templates/confirmation.html:10`
- **Preuve** :

```html
<img src="https://reservsalles.villebrune.example/img/logo-mairie.png" width="180">
```

- **Correction** : Ajouter un attribut alt descriptif ou alt=\"\" si l'image est décorative : <img src=\"...\" width=\"180\" alt=\"Logo de la mairie de Villebrune\">
- **Source** : LLM + statique · confiance 0.98 · `A11Y-9bce862b`

### [MAJEURE] A11Y-LANG — Langue de la page non déclarée

- **Emplacement** : `src/templates/confirmation.html:2`
- **Preuve** :

```html
<html>
```

- **Correction** : Ajouter l'attribut lang sur <html>, par exemple <html lang="fr"> (RGAA 8.3).
- **Source** : statique · confiance 0.90 · `A11Y-c5d2d7d0`

### [MAJEURE] A11Y-LINK-TEXT — Lien sans texte accessible

- **Emplacement** : `src/templates/confirmation.html:21`
- **Preuve** :

```html
<p>Pour suivre ou annuler votre demande, <a href="https://reservsalles.villebrune.example/mes-reservations">cliquez ici</a>.</p>
```

- **Correction** : Remplacer le texte générique par une description significative : <a href=\"...\">suivre ou annuler votre demande</a>
- **Source** : LLM · confiance 0.60 · `A11Y-2ccb5728`

### [MINEURE] A11Y-HEADINGS — Page sans titre h1

- **Emplacement** : `src/templates/confirmation.html`
- **Correction** : Structurer les titres sans sauter de niveau (h1 puis h2 puis h3) avec un seul h1 par page (RGAA 9.1).
- **Source** : statique · confiance 0.80 · `A11Y-3641a6bf`


## Sécurité

### [CRITIQUE] SEC-ENV-COMMITTED — Fichier d'environnement versionné (.env)

- **Emplacement** : `.env`
- **Preuve** :

```
.env présent dans le dépôt
```

- **Correction** : Retirer le fichier du dépôt et de l'historique, l'ajouter au .gitignore, révoquer les secrets qu'il contient et fournir un .env.example sans valeurs.
- **Source** : statique · confiance 0.95 · `SEC-1fb1ce62`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur de « JWT_SECRET »

- **Emplacement** : `.env:3`
- **Preuve** :

```
JWT_SECRET=vB9!****#mZ4wKs8pN3e
```

- **Correction** : Utiliser des variables d'environnement ou un gestionnaire de secrets pour stocker le JWT_SECRET. Ne jamais commiter ce fichier dans un dépôt de code.
- **Source** : LLM + statique · confiance 0.98 · `SEC-fa29a2f6`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur de « SMTP_PASSWORD »

- **Emplacement** : `.env:6`
- **Preuve** :

```
SMTP_PASSWORD=Mair****
```

- **Correction** : Utiliser des variables d'environnement ou un gestionnaire de secrets pour stocker le SMTP_PASSWORD. Ne jamais commiter ce fichier dans un dépôt de code.
- **Source** : LLM + statique · confiance 0.98 · `SEC-f8729b49`

### [CRITIQUE] SEC-SECRET — Secret d'authentification exposé

- **Emplacement** : `.env.example:3`
- **Preuve** :

```
JWT_SECRET=a-re****
```

- **Correction** : Ne jamais exposer les secrets dans le code source. Utilisez un fichier .env réel avec des variables d'environnement sécurisées et ne commettez pas ce fichier dans le dépôt de code.
- **Source** : LLM · confiance 0.60 · `SEC-afd19fe8`

### [CRITIQUE] SEC-PERMISSIVE-CONFIG — Utilisation d'une image Docker avec un tag générique 'latest'

- **Emplacement** : `Dockerfile:1`
- **Preuve** :

```
FROM node:latest
```

- **Correction** : Spécifier une version exacte de l'image Node.js (ex: FROM node:18.17.1) pour éviter les mises à jour non contrôlées et les vulnérabilités inconnues.
- **Source** : LLM · confiance 0.60 · `SEC-d0d9703f`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « jsonwebtoken »

- **Emplacement** : `package.json:16`
- **Preuve** :

```json
"jsonwebtoken": "****",
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.60 · `SEC-70d8e043`

### [CRITIQUE] SEC-AUTH — Authentification JWT incomplète

- **Emplacement** : `src/middleware/authentification.js:8`
- **Preuve** :

```javascript
const charge = jwt.decode(jeton);
```

- **Correction** : Utiliser jwt.verify() avec une clé secrète pour valider le jeton au lieu de jwt.decode(). Exemple : jwt.verify(jeton, process.env.JWT_SECRET)
- **Source** : LLM · confiance 0.60 · `SEC-ba0a37b9`

### [CRITIQUE] SEC-SECRET — Secret JWT en dur en fallback

- **Emplacement** : `src/routes/auth.js:8`
- **Preuve** :

```javascript
const SECRET = process.env.JWT_SECRET || "reservsalles-secret";
```

- **Correction** : Ne jamais utiliser de secret en dur. S'assurer que la variable d'environnement JWT_SECRET est toujours définie dans tous les environnements de déploiement.
- **Source** : LLM · confiance 0.60 · `SEC-ba629c96`

### [CRITIQUE] SEC-SQL-INJECTION — Requête SQL construite par concaténation

- **Emplacement** : `src/routes/auth.js:29`
- **Preuve** :

```javascript
const sql = "SELECT * FROM utilisateurs WHERE email = '" + email + "' AND mot_de_passe = '" + hacher(motDePasse) + "'";
```

- **Correction** : Utiliser des requêtes paramétrées avec des placeholders (?) au lieu de concaténer les valeurs. Exemple : const sql = "SELECT * FROM utilisateurs WHERE email = ? AND mot_de_passe = ?";
- **Source** : LLM + statique · confiance 0.98 · `SEC-d43dfc56`

### [CRITIQUE] SEC-CMD-INJECTION — Commande système construite à partir de données dynamiques

- **Emplacement** : `src/routes/export.js:24`
- **Preuve** :

```javascript
exec("cd " + DOSSIER + " && zip " + nom + ".zip " + nom + ".csv", function (err2) {
```

- **Correction** : Utiliser des modules Node.js natifs pour la compression (comme 'archiver') au lieu d'appeler des commandes shell. Valider et sanitizer le paramètre 'nom' avant toute utilisation.
- **Source** : LLM + statique · confiance 0.95 · `SEC-5c68c744`

### [CRITIQUE] SEC-SQL-INJECTION — Injection SQL potentielle (5 occurrences)

- **Emplacement** : `src/routes/reservations.js` lignes 12, 26, 37, 42, 53
- **Preuve** :

```javascript
db.get("SELECT * FROM reservations WHERE id = ?", [req.params.id], function (err, resa) {
```

- **Correction** : Utiliser des paramètres de requête sécurisés (prepared statements) comme déjà fait ici, mais vérifier que le driver DB ne permet pas d'injection via les placeholders.
- **Source** : LLM · confiance 0.60 · `SEC-da14edef`

### [CRITIQUE] SEC-SQL-INJECTION — Requête SQL construite par concaténation

- **Emplacement** : `src/routes/salles.js:14`
- **Preuve** :

```javascript
db.all("SELECT * FROM reservations WHERE salle_id = " + salle.id, function (err2, resas) {
```

- **Correction** : Utiliser un paramètre nommé ou un placeholder pour éviter la concaténation directe : db.all("SELECT * FROM reservations WHERE salle_id = ?", [salle.id], ...)
- **Source** : LLM + statique · confiance 0.98 · `SEC-1eb3eec1`

### [CRITIQUE] SEC-SQL-INJECTION — Requête SQL construite par concaténation

- **Emplacement** : `src/routes/salles.js:25`
- **Preuve** :

```javascript
db.all("SELECT * FROM salles WHERE nom LIKE '%" + q + "%'", function (err, salles) {
```

- **Correction** : Utiliser un paramètre nommé ou un placeholder pour éviter la concaténation directe : db.all("SELECT * FROM salles WHERE nom LIKE ?", [`%${q}%`], ...)
- **Source** : LLM + statique · confiance 0.98 · `SEC-903d1c33`

### [CRITIQUE] SEC-PERMISSIVE-CONFIG — Configuration trop permissive : CORS ouvert à toutes les origines

- **Emplacement** : `src/server.js:21`
- **Preuve** :

```javascript
app.use(cors({ origin: "*", credentials: true }));
```

- **Correction** : Restreindre l'origine autorisée en spécifiant un domaine précis au lieu de l'astérisque. Exemple : `cors({ origin: 'https://domaine-autorise.com' })`.
- **Source** : LLM + statique · confiance 0.95 · `SEC-c8fe64e6`

### [CRITIQUE] SEC-SECRET — Identifiants SMTP en dur dans le code source

- **Emplacement** : `src/utils/mail.js` lignes 9, 10
- **Preuve** :

```javascript
pass: process.env.SMTP_PASSWORD || "Mairie-Smtp-2023!",
```

- **Correction** : Ne pas utiliser de valeurs par défaut en dur pour les identifiants SMTP. Configurer les variables d'environnement SMTP_USER et SMTP_PASSWORD uniquement via des secrets sécurisés, sans fallback en dur.
- **Source** : LLM · confiance 0.60 · `SEC-7f59b974`

### [CRITIQUE] SEC-INPUT-VALIDATION — Données utilisateur décodées sans validation

- **Emplacement** : `src/utils/preferences.js` lignes 7, 8
- **Preuve** :

```javascript
req.preferences = serialize.unserialize(brut);
```

- **Correction** : Valider et nettoyer les données décodées avant toute utilisation. Vérifier que le contenu est bien formaté et ne contient pas de caractères malveillants.
- **Source** : LLM · confiance 0.60 · `SEC-1a145678`

### [MAJEURE] SEC-VULN-DEP — Dépendance vulnérable : express 4.16.0 (CVE-2024-29041)

- **Emplacement** : `package.json:15`
- **Preuve** :

```json
express 4.16.0 — redirection ouverte
```

- **Correction** : Mettre à jour express en version 4.19.2 ou supérieure.
- **Source** : statique · confiance 0.85 · `SEC-c79d5211`

### [MAJEURE] SEC-VULN-DEP — Dépendance vulnérable : jsonwebtoken 8.5.0 (CVE-2022-23529)

- **Emplacement** : `package.json:16`
- **Preuve** :

```json
jsonwebtoken 8.5.0 — vérification de signature contournable
```

- **Correction** : Mettre à jour jsonwebtoken en version 9.0.0 ou supérieure.
- **Source** : statique · confiance 0.85 · `SEC-0ea03062`

### [MAJEURE] SEC-VULN-DEP — Dépendance vulnérable : lodash 4.17.11 (CVE-2021-23337)

- **Emplacement** : `package.json:17`
- **Preuve** :

```json
lodash 4.17.11 — injection de commande via template()
```

- **Correction** : Mettre à jour lodash en version 4.17.21 ou supérieure.
- **Source** : statique · confiance 0.85 · `SEC-e55edd87`

### [MAJEURE] SEC-VULN-DEP — Dépendance vulnérable : moment 2.24.0 (CVE-2022-31129)

- **Emplacement** : `package.json:18`
- **Preuve** :

```json
moment 2.24.0 — déni de service (ReDoS) au parsing de dates
```

- **Correction** : Mettre à jour moment en version 2.29.4 ou supérieure.
- **Source** : statique · confiance 0.85 · `SEC-196e7058`

### [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des données d'entrée

- **Emplacement** : `src/routes/auth.js:15`
- **Preuve** :

```javascript
const { email, motDePasse, association, telephone } = req.body;
```

- **Correction** : Valider et sanitizer toutes les entrées utilisateur avant traitement. Utiliser des bibliothèques comme Joi ou express-validator pour valider les champs requis et leur format.
- **Source** : LLM · confiance 0.60 · `SEC-9255005f`

### [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des données d'entrée

- **Emplacement** : `src/routes/auth.js:28`
- **Preuve** :

```javascript
const { email, motDePasse } = req.body;
```

- **Correction** : Valider et sanitizer toutes les entrées utilisateur avant traitement. Utiliser des bibliothèques comme Joi ou express-validator pour valider les champs requis et leur format.
- **Source** : LLM · confiance 0.60 · `SEC-6371fcf6`

### [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des données d'entrée

- **Emplacement** : `src/routes/auth.js:45`
- **Preuve** :

```javascript
mail.reinitialisation(req.body.email, jeton);
```

- **Correction** : Valider l'adresse e-mail avant de l'utiliser dans la fonction mail.reinitialisation(). Vérifier le format et rejeter les entrées invalides.
- **Source** : LLM · confiance 0.60 · `SEC-e03881e3`

### [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des entrées utilisateur

- **Emplacement** : `src/routes/export.js:15`
- **Preuve** :

```javascript
const nom = req.query.nom || "reservations";
```

- **Correction** : Valider le paramètre 'nom' pour s'assurer qu'il ne contient que des caractères alphanumériques et des tirets bas. Appliquer la même validation à la ligne 32.
- **Source** : LLM · confiance 0.60 · `SEC-d45444ef`

### [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des entrées utilisateur

- **Emplacement** : `src/routes/export.js:32`
- **Preuve** :

```javascript
const fichier = path.join(DOSSIER, req.query.nom);
```

- **Correction** : Valider le paramètre 'nom' pour s'assurer qu'il ne contient que des caractères alphanumériques et des tirets bas. Vérifier que le chemin résultant est bien dans le répertoire DOSSIER pour éviter les traversées de répertoires.
- **Source** : LLM · confiance 0.60 · `SEC-171596fc`

### [MINEURE] SEC-UNPINNED-DEP — Aucun lockfile versionné à côté du manifeste

- **Emplacement** : `package.json`
- **Preuve** :

```json
package.json sans lockfile (npm)
```

- **Correction** : Générer et commiter le lockfile (package-lock.json, poetry.lock, composer.lock...) pour figer les versions réellement installées.
- **Source** : statique · confiance 0.80 · `SEC-873b24d0`

### [MINEURE] SEC-AUTH — Dépendance Express non sécurisée

- **Emplacement** : `src/routes/reservations.js:1`
- **Preuve** :

```javascript
const express = require("express");
```

- **Correction** : Utiliser une version récente d'Express (>= 4.17) qui inclut les correctifs de sécurité.
- **Source** : LLM · confiance 0.60 · `SEC-cf58e198`


## Green IT

### [CRITIQUE] GREEN-COSTLY-LOOP — Requête N+1 dans une boucle

- **Emplacement** : `src/jobs/rappels.js:10`
- **Preuve** :

```javascript
db.get("SELECT * FROM utilisateurs WHERE id = ?", [resa.utilisateur_id], function (err2, utilisateur) {
```

- **Correction** : Charger tous les utilisateurs en une seule requête avant la boucle, ou utiliser une jointure SQL pour récupérer les données en une seule requête.
- **Source** : LLM · confiance 0.60 · `GREEN-8c6f9092`

### [CRITIQUE] GREEN-COSTLY-LOOP — Requêtes N+1 dans une boucle

- **Emplacement** : `src/routes/salles.js:14`
- **Preuve** :

```javascript
db.all("SELECT * FROM reservations WHERE salle_id = " + salle.id, function (err2, resas) {
```

- **Correction** : Utiliser une jointure SQL (JOIN) ou une requête IN pour récupérer toutes les réservations en une seule requête : 'SELECT * FROM salles LEFT JOIN reservations ON salles.id = reservations.salle_id' puis regrouper les résultats côté serveur.
- **Source** : LLM · confiance 0.60 · `GREEN-e73b5efc`

### [CRITIQUE] GREEN-HEAVY-DEP — Dépendance critique inutile

- **Emplacement** : `src/utils/preferences.js:1`
- **Preuve** :

```javascript
const serialize = require("node-serialize");
```

- **Correction** : Utilisez une bibliothèque sécurisée comme `json-buffer` ou sérialisez directement des objets JSON natifs. Évitez `node-serialize` qui est vulnérable aux attaques par injection.
- **Source** : LLM · confiance 0.60 · `GREEN-dff8d75a`

### [MAJEURE] GREEN-REQUEST-IN-LOOP — Polling fréquent des données

- **Emplacement** : `src/jobs/rappels.js:23`
- **Preuve** :

```javascript
setInterval(verifier, 10 * 1000);
```

- **Correction** : Augmenter l'intervalle de polling (par exemple 1 heure) ou utiliser un mécanisme d'événements (webhooks) si possible pour éviter les requêtes répétées.
- **Source** : LLM · confiance 0.60 · `GREEN-c3d2347f`

### [MAJEURE] GREEN-HEAVY-DEP — Utilisation d'une bibliothèque lourde pour des opérations simples

- **Emplacement** : `src/routes/reservations.js:2`
- **Preuve** :

```javascript
const moment = require("moment");
```

- **Correction** : Remplacer moment.js par les fonctions natives de JavaScript (Date, Intl.DateTimeFormat) ou une alternative légère comme date-fns ou dayjs pour réduire l'empreinte mémoire et CPU.
- **Source** : LLM · confiance 0.60 · `GREEN-2e2f2e04`

### [MAJEURE] GREEN-THIRD-PARTY — Chargement d'une image externe

- **Emplacement** : `src/templates/confirmation.html:10`
- **Preuve** :

```html
<img src="https://reservsalles.villebrune.example/img/logo-mairie.png" width="180">
```

- **Correction** : Télécharger le logo et l'héberger en local pour éviter la requête externe.
- **Source** : LLM · confiance 0.60 · `GREEN-daaeebf7`

### [MINEURE] GREEN-HEAVY-DEP — Dépendance lourde : lodash

- **Emplacement** : `package.json:17`
- **Preuve** :

```json
lodash 4.17.11
```

- **Correction** : Remplacer par une alternative plus légère : imports ciblés (lodash-es, lodash/debounce) ou méthodes natives (Array, Object).
- **Source** : statique · confiance 0.70 · `GREEN-fcf199ce`

### [MINEURE] GREEN-HEAVY-DEP — Dépendance lourde : moment

- **Emplacement** : `package.json:18`
- **Preuve** :

```json
moment 2.24.0
```

- **Correction** : Remplacer par une alternative plus légère : dayjs, date-fns ou l'API Intl native (moment pèse environ 300 Ko avec ses locales).
- **Source** : statique · confiance 0.70 · `GREEN-8d26814e`

### [MINEURE] GREEN-HEAVY-DEP — Dépendance lourde : request

- **Emplacement** : `package.json:23`
- **Preuve** :

```json
request 2.88.0
```

- **Correction** : Remplacer par une alternative plus légère : fetch natif (request est en outre abandonné depuis 2020).
- **Source** : statique · confiance 0.70 · `GREEN-eb2ed811`

### [MINEURE] GREEN-HEAVY-DEP — Bibliothèque lourde importée pour une seule fonction

- **Emplacement** : `src/jobs/rappels.js:1`
- **Preuve** :

```javascript
const moment = require("moment");
```

- **Correction** : Remplacer moment.js par une alternative légère comme date-fns ou utiliser les fonctions natives de JavaScript pour les opérations de date simples.
- **Source** : LLM · confiance 0.60 · `GREEN-d68813e1`

### [MINEURE] GREEN-NO-CACHE — Requête SQL répétée par requête

- **Emplacement** : `src/routes/export.js:24`
- **Preuve** :

```javascript
exec("cd " + DOSSIER + " && zip " + nom + ".zip " + nom + ".csv", function (err2) {
```

- **Correction** : Utilisez une seule requête avec JOIN ou GROUP BY si nécessaire, et cachez le résultat dans la mémoire du serveur pour les requêtes fréquentes.
- **Source** : LLM · confiance 0.60 · `GREEN-ee8462fe`

### [MINEURE] GREEN-HEAVY-DEP — Bibliothèque lourde importée pour une seule fonction

- **Emplacement** : `src/routes/salles.js:2`
- **Preuve** :

```javascript
const _ = require("lodash");
```

- **Correction** : Remplacer lodash par une solution native JavaScript : utiliser Array.prototype.sort() au lieu de _.sortBy(). Exemple : salles.sort((a, b) => a.nom.localeCompare(b.nom))
- **Source** : LLM · confiance 0.60 · `GREEN-7f6c6b7d`

### [MINEURE] GREEN-IMG-LAZY — Image chargée sans lazy loading

- **Emplacement** : `src/templates/confirmation.html:10`
- **Preuve** :

```html
<img src="https://reservsalles.villebrune.example/img/logo-mairie.png" width="180">
```

- **Correction** : Ajouter l'attribut loading="lazy" à l'élément img pour charger l'image de manière différée.
- **Source** : LLM + statique · confiance 0.75 · `GREEN-78f19d56`


## Couverture et méthodologie

- Fichiers inventoriés : 19, analysés statiquement : 19.
- Analyse statique : règles déterministes par axe (exécution multiprocessus).
- LLM Accessibilité : 1 morceaux analysés, 0 non analysés.
- LLM Sécurité : 14 morceaux analysés, 0 non analysés.
- LLM Green IT : 11 morceaux analysés, 0 non analysés.

## Limites

- Les règles statiques sont des heuristiques : elles peuvent manquer des cas ou en signaler à tort.
- Les constats issus du LLM sont vérifiés (la preuve citée doit exister dans le code) mais restent à relire.
- La table de dépendances vulnérables embarquée n'est pas exhaustive : compléter avec npm audit / pip-audit.
- Le contraste n'est vérifié que lorsque les deux couleurs sont déclarées dans la même règle CSS.

## Annexe — À vérifier (confiance faible)

- [CRITIQUE] A11Y-CONTRAST — Texte avec contraste insuffisant — `src/templates/confirmation.html:26` (confiance 0.35)
- [MINEURE] A11Y-HEADINGS — Titre non structuré avec une balise de titre — `src/templates/confirmation.html:15` (confiance 0.35)
