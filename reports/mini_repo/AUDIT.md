# Audit — mini_repo

> Généré par auditor le 02/12/2026 à 10:12 · durée 4 min
> Modèle : gemini-3.6-flash (gemini) · 15 appels LLM

## Synthèse

| Axe | Critique | Majeure | Mineure | Total |
|---|---|---|---|---|
| Accessibilité | 3 | 4 | 1 | 8 |
| Sécurité | 7 | 8 | 3 | 18 |
| Green IT | 1 | 3 | 4 | 8 |

## Corrections prioritaires

1. [CRITIQUE] SEC-SQL-INJECTION — Requête SQL construite par concaténation — `api/orders.php:3`
2. [CRITIQUE] GREEN-REQUEST-IN-LOOP — Requête réseau répétée dans une boucle — `app.js:4`
3. [CRITIQUE] A11Y-KEYBOARD — Élément cliquable inaccessible au clavier — `index.html:18`
4. [CRITIQUE] SEC-SQL-INJECTION — Requête SQL construite par concaténation — `server.js:11`
5. [CRITIQUE] A11Y-CONTRAST — Contraste de texte insuffisant (1.3:1) — `styles.css:2`
6. [CRITIQUE] A11Y-IMG-ALT — Image sans texte alternatif — `templates/cart.php:3`
7. [CRITIQUE] SEC-ENV-COMMITTED — Fichier d'environnement versionné (.env) — `.env`
8. [CRITIQUE] SEC-SECRET — Secret en clair : valeur de « DB_PASSWORD » — `.env:2`
9. [CRITIQUE] SEC-SECRET — Secret en clair : valeur de « API_TOKEN » — `.env:3`
10. [CRITIQUE] SEC-XSS — Injection de HTML non échappé (XSS) — `templates/cart.php:4`

## Accessibilité

### [CRITIQUE] A11Y-KEYBOARD — Élément cliquable inaccessible au clavier

- **Emplacement** : `index.html:18`
- **Preuve** :

```html
<div onclick="openCart()">
```

- **Correction** : Remplacer l'élément <div> par un élément <button type="button" onclick="openCart()">Panier</button>.
- **Source** : LLM + statique · confiance 0.98 · `A11Y-37a050d6`

### [CRITIQUE] A11Y-CONTRAST — Contraste de texte insuffisant (1.3:1)

- **Emplacement** : `styles.css:2`
- **Preuve** :

```css
body { color: #777777; … }
```

- **Correction** : Augmenter le contraste entre la couleur du texte (#777777) et la couleur de fond (#888888) pour atteindre un ratio minimal de 4.5:1.
- **Source** : LLM + statique · confiance 0.98 · `A11Y-3c28276e`

### [CRITIQUE] A11Y-IMG-ALT — Image sans texte alternatif

- **Emplacement** : `templates/cart.php:3`
- **Preuve** :

```php
<img src="cart.png">
```

- **Correction** : Ajouter un attribut alt à l'image (ex. alt="Panier" ou alt="" si l'image est purement décorative).
- **Source** : LLM + statique · confiance 0.98 · `A11Y-c297f462`

### [MAJEURE] A11Y-LANG — Langue de la page non déclarée

- **Emplacement** : `index.html:2`
- **Preuve** :

```html
<html>
```

- **Correction** : Ajouter l'attribut lang à la balise html, par exemple <html lang="fr">.
- **Source** : LLM + statique · confiance 0.98 · `A11Y-837e0234`

### [MAJEURE] A11Y-IMG-ALT — Image sans texte alternatif

- **Emplacement** : `index.html:13`
- **Preuve** :

```html
<img src="assets/hero.png">
```

- **Correction** : Ajouter un attribut alt décrivant l'image (ex: alt="Bannière des promotions") ou alt="" si l'image est purement décorative.
- **Source** : LLM + statique · confiance 0.98 · `A11Y-9ee8db9f`

### [MAJEURE] A11Y-FORM-LABEL — Champ de formulaire sans étiquette

- **Emplacement** : `index.html:15`
- **Preuve** :

```html
<input type="text" name="q">
```

- **Correction** : Associer un élément <label> avec un attribut for, ou ajouter un attribut aria-label="Recherche" à l'élément input.
- **Source** : LLM + statique · confiance 0.98 · `A11Y-45069ace`

### [MAJEURE] A11Y-FOCUS — Indicateur de focus supprimé

- **Emplacement** : `styles.css:7`
- **Preuve** :

```css
outline: none;
```

- **Correction** : Ne pas supprimer outline sans le remplacer par un style :focus-visible bien visible (RGAA 10.7, WCAG 2.4.7).
- **Source** : statique · confiance 0.75 · `A11Y-92fa4446`

### [MINEURE] A11Y-HEADINGS — Saut de niveau de titre : h1 suivi de h3

- **Emplacement** : `index.html:12`
- **Preuve** :

```html
<h3>
```

- **Correction** : Remplacer <h3> par <h2> pour maintenir une hiérarchie de titres logique (passer de h1 à h2).
- **Source** : LLM + statique · confiance 0.98 · `A11Y-8e3d5fd7`


## Sécurité

### [CRITIQUE] SEC-ENV-COMMITTED — Fichier d'environnement versionné (.env)

- **Emplacement** : `.env`
- **Preuve** :

```
.env présent dans le dépôt
```

- **Correction** : Retirer le fichier du dépôt et de l'historique, l'ajouter au .gitignore, révoquer les secrets qu'il contient et fournir un .env.example sans valeurs.
- **Source** : statique · confiance 0.95 · `SEC-1fb1ce62`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur de « DB_PASSWORD »

- **Emplacement** : `.env:2`
- **Preuve** :

```
DB_PASSWORD=fake****
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.90 · `SEC-d5a533d0`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur de « API_TOKEN »

- **Emplacement** : `.env:3`
- **Preuve** :

```
API_TOKEN=fake****
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.90 · `SEC-fa29a2f6`

### [CRITIQUE] SEC-SQL-INJECTION — Requête SQL construite par concaténation

- **Emplacement** : `api/orders.php:3`
- **Preuve** :

```php
$result = mysqli_query($conn, "SELECT * FROM orders WHERE id = " . $id);
```

- **Correction** : Utiliser des requêtes préparées (prepared statements) avec mysqli_prepare et bind_param au lieu de concaténer directement la variable dans la requête SQL.
- **Source** : LLM + statique · confiance 0.98 · `SEC-274568b4`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur affectée à « password »

- **Emplacement** : `server.js:8`
- **Preuve** :

```javascript
const db = mysql.createConnection({ host: 'localhost', user: '****', password: '****' });
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.60 · `SEC-87dd6466`

### [CRITIQUE] SEC-SQL-INJECTION — Requête SQL construite par concaténation

- **Emplacement** : `server.js:11`
- **Preuve** :

```javascript
const sql = "SELECT * FROM products WHERE name = '" + req.query.name + "'";
```

- **Correction** : Utiliser des requêtes préparées ou paramétrées, par exemple: db.query('SELECT * FROM products WHERE name = ?', [req.query.name], ...)
- **Source** : LLM + statique · confiance 0.98 · `SEC-234eadec`

### [CRITIQUE] SEC-XSS — Injection de HTML non échappé (XSS)

- **Emplacement** : `templates/cart.php:4`
- **Preuve** :

```php
<p><?php echo $items; ?></p>
```

- **Correction** : Échapper les données avant de les afficher dans le HTML avec htmlspecialchars($items, ENT_QUOTES, 'UTF-8').
- **Source** : LLM + statique · confiance 0.75 · `SEC-a3d2d523`

### [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des entrées utilisateur

- **Emplacement** : `api/orders.php:2`
- **Preuve** :

```php
$id = $_GET['id'];
```

- **Correction** : Valider et assainir les données reçues de $_GET['id'] (par exemple en vérifiant s'il s'agit bien d'un entier avec ctype_digit() ou filter_var()).
- **Source** : LLM · confiance 0.60 · `SEC-67d8d228`

### [MAJEURE] SEC-XSS — Injection de HTML non échappé (XSS)

- **Emplacement** : `app.js:6`
- **Preuve** :

```javascript
results.innerHTML += '<p>' + product.name + '</p>';
```

- **Correction** : Utilisez textContent ou createTextNode au lieu de innerHTML pour insérer le nom du produit en toute sécurité dans le DOM.
- **Source** : LLM + statique · confiance 0.95 · `SEC-829c6177`

### [MAJEURE] SEC-VULN-DEP — Dépendance vulnérable : express ^4.17.1 (CVE-2024-29041)

- **Emplacement** : `package.json:5`
- **Preuve** :

```json
express ^4.17.1 — redirection ouverte
```

- **Correction** : Mettre à jour express en version 4.19.2 ou supérieure et figer la version avec un lockfile.
- **Source** : statique · confiance 0.50 · `SEC-7054f534`

### [MAJEURE] SEC-VULN-DEP — Dépendance vulnérable : moment ^2.29.1 (CVE-2022-31129)

- **Emplacement** : `package.json:7`
- **Preuve** :

```json
moment ^2.29.1 — déni de service (ReDoS) au parsing de dates
```

- **Correction** : Mettre à jour moment en version 2.29.4 ou supérieure et figer la version avec un lockfile.
- **Source** : statique · confiance 0.50 · `SEC-eca430c6`

### [MAJEURE] SEC-VULN-DEP — Dépendance vulnérable : lodash 4.17.15 (CVE-2021-23337)

- **Emplacement** : `package.json:8`
- **Preuve** :

```json
lodash 4.17.15 — injection de commande via template()
```

- **Correction** : Mettre à jour lodash en version 4.17.21 ou supérieure.
- **Source** : statique · confiance 0.85 · `SEC-70681ac3`

### [MAJEURE] SEC-PERMISSIVE-CONFIG — Configuration trop permissive : CORS ouvert à toutes les origines (cors() sans options)

- **Emplacement** : `server.js:6`
- **Preuve** :

```javascript
app.use(cors());
```

- **Correction** : Restreindre l'origine autorisée dans la configuration du middleware CORS au lieu d'autoriser toutes les origines (*).
- **Source** : LLM + statique · confiance 0.95 · `SEC-908f1d0f`

### [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des entrées

- **Emplacement** : `server.js:11`
- **Preuve** :

```javascript
const sql = "SELECT * FROM products WHERE name = '" + req.query.name + "'";
```

- **Correction** : Valider et assainir les paramètres de requête (req.query.name) avant de les utiliser dans la logique de l'application.
- **Source** : LLM · confiance 0.60 · `SEC-2f75ea8e`

### [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des entrées utilisateur

- **Emplacement** : `templates/cart.php:1`
- **Preuve** :

```php
<?php $items = $_GET['items']; ?>
```

- **Correction** : Valider et assainir la paramètre $_GET['items'] avant de l'utiliser.
- **Source** : LLM · confiance 0.60 · `SEC-11aecd1c`

### [MINEURE] SEC-UNPINNED-DEP — Aucun lockfile versionné à côté du manifeste

- **Emplacement** : `package.json`
- **Preuve** :

```json
package.json sans lockfile (npm)
```

- **Correction** : Générer et commiter le lockfile (package-lock.json, poetry.lock, composer.lock...) pour figer les versions réellement installées.
- **Source** : statique · confiance 0.80 · `SEC-873b24d0`

### [MINEURE] SEC-UNPINNED-DEP — Version de dépendance non figée : cors « * »

- **Emplacement** : `package.json:6`
- **Preuve** :

```json
cors *
```

- **Correction** : Figer les versions (version exacte ou plage bornée) et versionner un lockfile pour des installations reproductibles (OWASP A06/A08).
- **Source** : statique · confiance 0.80 · `SEC-37ca443a`

### [MINEURE] SEC-UNPINNED-DEP — Version de dépendance non figée : mysql « latest »

- **Emplacement** : `package.json:9`
- **Preuve** :

```json
mysql latest
```

- **Correction** : Figer les versions (version exacte ou plage bornée) et versionner un lockfile pour des installations reproductibles (OWASP A06/A08).
- **Source** : statique · confiance 0.80 · `SEC-fb69e4f0`


## Green IT

### [CRITIQUE] GREEN-REQUEST-IN-LOOP — Requête réseau répétée dans une boucle

- **Emplacement** : `app.js:4`
- **Preuve** :

```javascript
const response = await fetch('/products?id=' + id);
```

- **Correction** : Regroupez les identifiants pour effectuer une seule requête globale (batch) en dehors de la boucle.
- **Source** : LLM + statique · confiance 0.98 · `GREEN-77d5f2ab`

### [MAJEURE] GREEN-DOM-IN-LOOP — Modification du DOM dans une boucle

- **Emplacement** : `app.js:6`
- **Preuve** :

```javascript
results.innerHTML += '<p>' + product.name + '</p>';
```

- **Correction** : Accumulez le HTML dans une chaîne de caractères ou utilisez un DocumentFragment, puis mettez à jour le DOM une seule fois après la boucle.
- **Source** : LLM · confiance 0.60 · `GREEN-4c3d1b78`

### [MAJEURE] GREEN-REQUEST-IN-LOOP — Interrogation périodique du serveur (polling)

- **Emplacement** : `app.js:10`
- **Preuve** :

```javascript
setInterval(() => fetch('/cart'), 1000);
```

- **Correction** : Évitez le polling à intervalle fixe court. Utilisez des WebSockets, Server-Sent Events (SSE) ou augmentez l'intervalle si le rafraîchissement n'est pas critique.
- **Source** : LLM + statique · confiance 0.80 · `GREEN-84f7906b`

### [MAJEURE] GREEN-THIRD-PARTY — Police chargée depuis un service tiers (fonts.googleapis.com)

- **Emplacement** : `index.html` lignes 6, 8
- **Preuve** :

```html
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Roboto">
```

- **Correction** : Héberger les polices en local ou utiliser des polices système pour éviter des requêtes réseau HTTP/DNS supplémentaires.
- **Source** : LLM + statique · confiance 0.98 · `GREEN-323edadf`

### [MINEURE] GREEN-IMG-LAZY — Image chargée sans lazy loading

- **Emplacement** : `index.html:13`
- **Preuve** :

```html
<img src="assets/hero.png">
```

- **Correction** : Ajouter l'attribut loading="lazy" sur les images non critiques pour éviter le chargement inutile de ressources hors écran.
- **Source** : LLM + statique · confiance 0.75 · `GREEN-eeb18ca1`

### [MINEURE] GREEN-HEAVY-DEP — Dépendance lourde : moment

- **Emplacement** : `package.json:7`
- **Preuve** :

```json
moment ^2.29.1
```

- **Correction** : Remplacer par une alternative plus légère : dayjs, date-fns ou l'API Intl native (moment pèse environ 300 Ko avec ses locales).
- **Source** : statique · confiance 0.70 · `GREEN-a55d7f26`

### [MINEURE] GREEN-HEAVY-DEP — Dépendance lourde : lodash

- **Emplacement** : `package.json:8`
- **Preuve** :

```json
lodash 4.17.15
```

- **Correction** : Remplacer par une alternative plus légère : imports ciblés (lodash-es, lodash/debounce) ou méthodes natives (Array, Object).
- **Source** : statique · confiance 0.70 · `GREEN-41f9befc`

### [MINEURE] GREEN-IMG-LAZY — Image chargée sans lazy loading

- **Emplacement** : `templates/cart.php:3`
- **Preuve** :

```php
<img src="cart.png">
```

- **Correction** : Ajouter l'attribut loading="lazy" à la balise <img> pour éviter de charger l'image tant qu'elle n'est pas visible.
- **Source** : LLM + statique · confiance 0.75 · `GREEN-0f57a2b1`


## Couverture et méthodologie

- Fichiers inventoriés : 9, analysés statiquement : 9.
- Analyse statique : règles déterministes par axe (exécution multiprocessus).
- LLM Accessibilité : 3 morceaux analysés, 0 non analysés.
- LLM Sécurité : 6 morceaux analysés, 0 non analysés.
- LLM Green IT : 6 morceaux analysés, 0 non analysés.

## Limites

- Les règles statiques sont des heuristiques : elles peuvent manquer des cas ou en signaler à tort.
- Les constats issus du LLM sont vérifiés (la preuve citée doit exister dans le code) mais restent à relire.
- La table de dépendances vulnérables embarquée n'est pas exhaustive : compléter avec npm audit / pip-audit.
- Le contraste n'est vérifié que lorsque les deux couleurs sont déclarées dans la même règle CSS.

Erreurs rencontrées pendant l'analyse (1) :

- provider ollama indisponible : connexion impossible (ConnectError)
