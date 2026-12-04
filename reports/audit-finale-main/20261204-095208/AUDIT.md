# Audit — audit-finale-main

> Généré par auditor le 04/12/2026 à 09:58 · durée 2 min
> Modèle : mistral-small (mammouth, proxy) · 29 appels LLM

## Synthèse

| Axe | Critique | Majeure | Mineure | Total |
|---|---|---|---|---|
| Accessibilité | 2 | 6 | 2 | 10 |
| Sécurité | 9 | 9 | 1 | 19 |
| Green IT | 1 | 11 | 13 | 25 |

## Corrections prioritaires

1. [CRITIQUE] SEC-SQL-INJECTION — Injection SQL dans la création de table — `db.js` lignes 6, 8, 10, 11
2. [CRITIQUE] SEC-SECRET — Secret en clair : valeur de « SESSION_SECRET » — `.env` lignes 2, 3
3. [CRITIQUE] SEC-SQL-INJECTION — Requête SQL construite par concaténation — `routes/trajets.js` lignes 17, 18
4. [CRITIQUE] A11Y-LINK-TEXT — Lien sans texte accessible (icône uniquement) — `views/partials/entete.ejs` lignes 16, 17
5. [CRITIQUE] SEC-ENV-COMMITTED — Fichier d'environnement versionné (.env) — `.env`
6. [CRITIQUE] SEC-XSS — Injection de HTML non échappé (XSS) — `routes/trajets.js:23`
7. [CRITIQUE] GREEN-REQUEST-IN-LOOP — Interrogation périodique du serveur (polling) — `public/js/carte.js:7`
8. [CRITIQUE] SEC-AUTH — Route sensible sans vérification d'authentification — `routes/compte.js:11`
9. [CRITIQUE] SEC-AUTH — Route sensible sans vérification d'authentification — `routes/compte.js:21`
10. [CRITIQUE] SEC-SECRET — Clé secrète de session en dur dans le code — `server.js:14`

## Accessibilité

### [CRITIQUE] A11Y-LINK-TEXT — Lien sans texte accessible (icône uniquement)

- **Emplacement** : `views/partials/entete.ejs` lignes 16, 17
- **Preuve** :

```
<a href="/"><i class="fa-solid fa-car"></i></a>
```

- **Correction** : Ajouter un attribut aria-label ou un texte caché visuellement : <a href="/" aria-label="Accueil"><i class="fa-solid fa-car"></i><span class="sr-only">Accueil</span></a> avec CSS .sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0; }
- **Source** : LLM · confiance 0.60 · `A11Y-96879993`

### [CRITIQUE] A11Y-KEYBOARD — Élément cliquable non accessible au clavier

- **Emplacement** : `views/trajet.ejs:14`
- **Preuve** :

```
<a href="#" class="bouton" onclick="reserver(<%= trajet.id %>); return false;">Réserver</a>
```

- **Correction** : Remplacer l'attribut onclick par un gestionnaire d'événements JavaScript standard ou utiliser un élément button natif. Exemple : <button type="button" onclick="reserver(<%= trajet.id %>)">Réserver</button> ou ajouter un écouteur d'événement keydown/keyup.
- **Source** : LLM · confiance 0.60 · `A11Y-97b29f8c`

### [MAJEURE] A11Y-CONTRAST — Contraste de texte insuffisant (2.1:1)

- **Emplacement** : `public/css/style.css:69`
- **Preuve** :

```css
.bouton { color: #fff; … }
```

- **Correction** : Assurer un contraste d'au moins 4,5:1 entre le texte et son fond (3:1 pour le texte large) (RGAA 3.2, WCAG 1.4.3).
- **Source** : statique · confiance 0.85 · `A11Y-c97fe3c9`

### [MAJEURE] A11Y-FOCUS — Indicateur de focus supprimé

- **Emplacement** : `public/css/style.css:76`
- **Preuve** :

```css
outline: 0;
```

- **Correction** : Ne pas supprimer outline sans le remplacer par un style :focus-visible bien visible (RGAA 10.7, WCAG 2.4.7).
- **Source** : statique · confiance 0.75 · `A11Y-8ac87468`

### [MAJEURE] A11Y-FORM-LABEL — Champ de formulaire sans étiquette

- **Emplacement** : `views/index.ejs:9`
- **Preuve** :

```
<input type="text" name="ville" value="<%= ville %>" placeholder="Ville de départ">
```

- **Correction** : Associer une étiquette au champ : <label for="id">, champ imbriqué dans <label>, ou aria-label / aria-labelledby. Un placeholder ne remplace pas une étiquette (RGAA 11.1).
- **Source** : statique · confiance 0.90 · `A11Y-fe8c592d`

### [MAJEURE] A11Y-FORM-LABEL — Champ de formulaire sans étiquette

- **Emplacement** : `views/index.ejs:10`
- **Preuve** :

```
<select name="filtre">
```

- **Correction** : Associer une étiquette au champ : <label for="id">, champ imbriqué dans <label>, ou aria-label / aria-labelledby. Un placeholder ne remplace pas une étiquette (RGAA 11.1).
- **Source** : statique · confiance 0.90 · `A11Y-da9bfdb6`

### [MAJEURE] A11Y-IMG-ALT — Image sans texte alternatif

- **Emplacement** : `views/index.ejs:25`
- **Preuve** :

```
<img src="/public/img/avatars/<%= t.avatar %>" class="avatar">
```

- **Correction** : Ajouter un attribut alt descriptif ou alt=\"\" si l'image est décorative : <img src="/public/img/avatars/<%= t.avatar %>" alt=\"Photo de profil de <%= t.prenom %>\" class=\"avatar\">
- **Source** : LLM + statique · confiance 0.98 · `A11Y-88235cea`

### [MAJEURE] A11Y-LANG — Langue de la page non déclarée

- **Emplacement** : `views/partials/entete.ejs:2`
- **Preuve** :

```
<html>
```

- **Correction** : Ajouter l'attribut lang avec la langue principale du document : <html lang="fr">
- **Source** : LLM + statique · confiance 0.98 · `A11Y-bda76d5b`

### [MINEURE] A11Y-HEADINGS — Saut de niveau de titre : h1 suivi de h3

- **Emplacement** : `views/index.ejs:27`
- **Preuve** :

```
<h3>
```

- **Correction** : Structurer les titres sans sauter de niveau (h1 puis h2 puis h3) avec un seul h1 par page (RGAA 9.1).
- **Source** : statique · confiance 0.85 · `A11Y-a19f141c`

### [MINEURE] A11Y-HEADINGS — Page sans titre h1

- **Emplacement** : `views/partials/entete.ejs`
- **Correction** : Structurer les titres sans sauter de niveau (h1 puis h2 puis h3) avec un seul h1 par page (RGAA 9.1).
- **Source** : statique · confiance 0.80 · `A11Y-e8a340ed`


## Sécurité

### [CRITIQUE] SEC-ENV-COMMITTED — Fichier d'environnement versionné (.env)

- **Emplacement** : `.env`
- **Preuve** :

```
.env présent dans le dépôt
```

- **Correction** : Retirer le fichier du dépôt et de l'historique, l'ajouter au .gitignore, révoquer les secrets qu'il contient et fournir un .env.example sans valeurs.
- **Source** : statique · confiance 0.95 · `SEC-1fb1ce62`

### [CRITIQUE] SEC-SECRET — Secret en clair : valeur de « SESSION_SECRET »

- **Emplacement** : `.env` lignes 2, 3
- **Preuve** :

```
SESSION_SECRET=covo****
```

- **Correction** : Ne pas commiter les fichiers .env dans le dépôt. Utiliser des variables d'environnement ou un gestionnaire de secrets (comme HashiCorp Vault, AWS Secrets Manager). Pour le secret de session, le générer aléatoirement et le stocker dans un coffre-fort de secrets, puis l'injecter au runtime via des variables d'environnement sécurisées.
- **Source** : LLM + statique · confiance 0.98 · `SEC-d5a533d0`

### [CRITIQUE] SEC-SQL-INJECTION — Injection SQL dans la création de table

- **Emplacement** : `db.js` lignes 6, 8, 10, 11
- **Preuve** :

```javascript
db.run(`CREATE TABLE IF NOT EXISTS reservations (id INTEGER PRIMARY KEY, trajet_id INTEGER, passager_id INTEGER)`);
```

- **Correction** : Utilisez des variables pour les noms de colonnes ou évitez l'interpolation directe dans les requêtes SQL. Préférez une construction sécurisée ou un script d'initialisation séparé.
- **Source** : LLM · confiance 0.60 · `SEC-e57ae25e`

### [CRITIQUE] SEC-AUTH — Route sensible sans vérification d'authentification

- **Emplacement** : `routes/compte.js:11`
- **Preuve** :

```javascript
router.post("/connexion", function (req, res, next) {
```

- **Correction** : S'assurer que la route /connexion est accessible sans authentification (ce qui semble être le cas ici) ou ajouter une vérification explicite.
- **Source** : LLM · confiance 0.60 · `SEC-b17ac8c2`

### [CRITIQUE] SEC-AUTH — Route sensible sans vérification d'authentification

- **Emplacement** : `routes/compte.js:21`
- **Preuve** :

```javascript
router.post("/mot-de-passe-oublie", function (req, res) {
```

- **Correction** : Ajouter une vérification d'authentification ou s'assurer que cette route est accessible sans authentification (ce qui semble être le cas ici).
- **Source** : LLM · confiance 0.60 · `SEC-afb0b8df`

### [CRITIQUE] SEC-SQL-INJECTION — Requête SQL construite par concaténation

- **Emplacement** : `routes/trajets.js` lignes 17, 18
- **Preuve** :

```javascript
const sql = "SELECT t.*, m.prenom, m.telephone, m.email, m.avatar FROM trajets t JOIN membres m ON m.id = t.conducteur_id " +
```

- **Correction** : Utiliser des requêtes paramétrées avec des placeholders (?) et passer les valeurs en tableau séparé.
- **Source** : LLM + statique · confiance 0.98 · `SEC-a5cfae07`

### [CRITIQUE] SEC-XSS — Injection de HTML non échappé (XSS)

- **Emplacement** : `routes/trajets.js:23`
- **Preuve** :

```javascript
liste = lignes.filter(function (trajet) { return eval(req.query.filtre); });
```

- **Correction** : Ne jamais utiliser eval() sur des données non fiables. Utiliser des fonctions de filtrage sûres ou une bibliothèque de validation.
- **Source** : LLM + statique · confiance 0.85 · `SEC-032a81d3`

### [CRITIQUE] SEC-SECRET — Clé secrète de session en dur dans le code

- **Emplacement** : `server.js:14`
- **Preuve** :

```javascript
secret: process.env.SESSION_SECRET || "covoit-beaulieu-2024",
```

- **Correction** : Utiliser uniquement la variable d'environnement SESSION_SECRET et supprimer le fallback en dur. Configurer SESSION_SECRET dans les variables d'environnement du serveur.
- **Source** : LLM · confiance 0.60 · `SEC-aa3a68e3`

### [CRITIQUE] SEC-XSS — Scripting intersite (XSS) via commentaire non échappé

- **Emplacement** : `views/trajet.ejs:22`
- **Preuve** :

```
<p><%- c.texte %></p>
```

- **Correction** : Remplacer `<%- c.texte %>` par `<%= c.texte %>` pour échapper automatiquement le contenu ou utiliser un filtre de nettoyage comme DOMPurify si le contenu doit contenir du HTML légitime.
- **Source** : LLM · confiance 0.60 · `SEC-44894bff`

### [MAJEURE] SEC-VULN-DEP — Dépendance vulnérable : express 4.17.1 (CVE-2024-29041)

- **Emplacement** : `package.json:13`
- **Preuve** :

```json
express 4.17.1 — redirection ouverte
```

- **Correction** : Mettre à jour express en version 4.19.2 ou supérieure.
- **Source** : statique · confiance 0.85 · `SEC-5591d1c9`

### [MAJEURE] SEC-VULN-DEP — Dépendance vulnérable : moment 2.29.3 (CVE-2022-31129)

- **Emplacement** : `package.json:15`
- **Preuve** :

```json
moment 2.29.3 — déni de service (ReDoS) au parsing de dates
```

- **Correction** : Mettre à jour moment en version 2.29.4 ou supérieure.
- **Source** : statique · confiance 0.85 · `SEC-c79d5211`

### [MAJEURE] SEC-INPUT-VALIDATION — Utilisation de données non validées dans une requête API

- **Emplacement** : `public/js/carte.js:8`
- **Preuve** :

```javascript
fetch("/api/places/" + zonePlaces.dataset.trajet)
```

- **Correction** : Valider et sanitizer la valeur de zonePlaces.dataset.trajet avant de l'utiliser dans l'URL de l'API. Utiliser encodeURIComponent() si nécessaire.
- **Source** : LLM · confiance 0.60 · `SEC-7f3c3840`

### [MAJEURE] SEC-INPUT-VALIDATION — Utilisation de données non validées dans une requête API

- **Emplacement** : `public/js/carte.js:18`
- **Preuve** :

```javascript
fetch("/api/reserver/" + id, { method: "POST" }).then(function () { location.reload(); });
```

- **Correction** : Valider et sanitizer le paramètre id avant de l'utiliser dans l'URL de l'API. Utiliser encodeURIComponent() si nécessaire.
- **Source** : LLM · confiance 0.60 · `SEC-83e46517`

### [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des entrées utilisateur

- **Emplacement** : `routes/compte.js:12`
- **Preuve** :

```javascript
db.get("SELECT * FROM membres WHERE email = ? AND mot_de_passe = ?", [req.body.email, hacher(req.body.mdp)],
```

- **Correction** : Valider les données d'entrée (email, mot de passe) avant utilisation dans la requête SQL, par exemple avec une expression régulière ou une bibliothèque de validation.
- **Source** : LLM · confiance 0.60 · `SEC-7f15d380`

### [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des entrées utilisateur

- **Emplacement** : `routes/compte.js:23`
- **Preuve** :

```javascript
db.run("UPDATE membres SET jeton_reinit = ? WHERE email = ?", [jeton, req.body.email]);
```

- **Correction** : Valider le format de l'email reçu dans req.body.email avant de l'utiliser dans la requête SQL.
- **Source** : LLM · confiance 0.60 · `SEC-fc4c5135`

### [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des données d'entrée

- **Emplacement** : `routes/trajets.js:16`
- **Preuve** :

```javascript
const ville = req.query.ville || "";
```

- **Correction** : Valider et sanitizer les paramètres de requête avant utilisation (ex: vérifier le format de la ville).
- **Source** : LLM · confiance 0.60 · `SEC-7c8aa913`

### [MAJEURE] SEC-XSS — Affichage non sécurisé de données utilisateur

- **Emplacement** : `routes/trajets.js:29`
- **Preuve** :

```javascript
res.render("index", { trajets: liste, ville });
```

- **Correction** : Encoder les données avant rendu (ex: utiliser des templates avec échappement automatique ou des fonctions comme escapeHTML()).
- **Source** : LLM · confiance 0.60 · `SEC-72c68130`

### [MAJEURE] SEC-PERMISSIVE-CONFIG — Configuration permissive des cookies de session

- **Emplacement** : `server.js:17`
- **Preuve** :

```javascript
cookie: { secure: false, httpOnly: false },
```

- **Correction** : Configurer les cookies avec secure: true (pour HTTPS uniquement) et httpOnly: true (pour empêcher l'accès JavaScript). Exemple: cookie: { secure: true, httpOnly: true }
- **Source** : LLM · confiance 0.60 · `SEC-40a88d0f`

### [MINEURE] SEC-UNPINNED-DEP — Aucun lockfile versionné à côté du manifeste

- **Emplacement** : `package.json`
- **Preuve** :

```json
package.json sans lockfile (npm)
```

- **Correction** : Générer et commiter le lockfile (package-lock.json, poetry.lock, composer.lock...) pour figer les versions réellement installées.
- **Source** : statique · confiance 0.80 · `SEC-873b24d0`


## Green IT

### [CRITIQUE] GREEN-REQUEST-IN-LOOP — Interrogation périodique du serveur (polling)

- **Emplacement** : `public/js/carte.js:7`
- **Preuve** :

```javascript
setInterval(function () {
```

- **Correction** : Remplacer le polling par un système d'événements côté serveur (WebSocket, Server-Sent Events) ou augmenter significativement l'intervalle de rafraîchissement (par exemple 30 secondes au lieu de 2 secondes).
- **Source** : LLM + statique · confiance 0.80 · `GREEN-08e8c979`

### [MAJEURE] GREEN-HEAVY-ASSET — Image lourde (1079 Ko)

- **Emplacement** : `public/img/avatars/membre-1.png`
- **Preuve** :

```
public/img/avatars/membre-1.png : 1079 Ko
```

- **Correction** : Redimensionner l'image à sa taille d'affichage et la compresser (viser moins de 200 Ko), proposer srcset pour les écrans.
- **Source** : statique · confiance 0.90 · `GREEN-3c0c209d`

### [MAJEURE] GREEN-HEAVY-ASSET — Image lourde (1248 Ko)

- **Emplacement** : `public/img/avatars/membre-2.png`
- **Preuve** :

```
public/img/avatars/membre-2.png : 1248 Ko
```

- **Correction** : Redimensionner l'image à sa taille d'affichage et la compresser (viser moins de 200 Ko), proposer srcset pour les écrans.
- **Source** : statique · confiance 0.90 · `GREEN-9cd24507`

### [MAJEURE] GREEN-HEAVY-ASSET — Image lourde (3328 Ko)

- **Emplacement** : `public/img/campus.png`
- **Preuve** :

```
public/img/campus.png : 3328 Ko
```

- **Correction** : Redimensionner l'image à sa taille d'affichage et la compresser (viser moins de 200 Ko), proposer srcset pour les écrans.
- **Source** : statique · confiance 0.90 · `GREEN-0eef5f75`

### [MAJEURE] GREEN-DOM-IN-LOOP — Mise à jour du DOM élément par élément dans une boucle

- **Emplacement** : `public/js/carte.js:12`
- **Preuve** :

```javascript
points.forEach(function (p, i) { p.className = i < d.places ? "place libre" : "place prise"; });
```

- **Correction** : Regrouper les modifications du DOM en une seule opération en utilisant un DocumentFragment ou en appliquant les changements après avoir collecté toutes les modifications.
- **Source** : LLM · confiance 0.60 · `GREEN-7ee82150`

### [MAJEURE] GREEN-REQUEST-IN-LOOP — Appel réseau dans une boucle

- **Emplacement** : `routes/trajets.js:26`
- **Preuve** :

```javascript
trajet.position = await coordonnees(trajet.depart);
```

- **Correction** : Préchargez les coordonnées en parallèle avec Promise.all() ou cachez-les au niveau de la base de données pour éviter N requêtes API par page.
- **Source** : LLM · confiance 0.60 · `GREEN-63ce7e27`

### [MAJEURE] GREEN-IMG-LAZY — Image chargée sans lazy loading

- **Emplacement** : `views/index.ejs:4`
- **Preuve** :

```
<img src="/public/img/campus.png" alt="Parking du campus de Beaulieu au petit matin">
```

- **Correction** : Ajouter l'attribut loading="lazy" à l'élément img pour charger l'image uniquement lorsque nécessaire.
- **Source** : LLM + statique · confiance 0.75 · `GREEN-ec3556a8`

### [MAJEURE] GREEN-IMG-LAZY — Image chargée sans lazy loading

- **Emplacement** : `views/index.ejs:25`
- **Preuve** :

```
<img src="/public/img/avatars/<%= t.avatar %>" class="avatar">
```

- **Correction** : Ajouter l'attribut loading="lazy" à l'élément img pour charger l'image uniquement lorsque nécessaire.
- **Source** : LLM + statique · confiance 0.75 · `GREEN-9a5ffdb7`

### [MAJEURE] GREEN-HEAVY-DEP — Importation d'une bibliothèque lourde (Leaflet)

- **Emplacement** : `views/partials/entete.ejs:7`
- **Preuve** :

```
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
```

- **Correction** : Utiliser une solution plus légère pour la carte ou charger Leaflet uniquement si nécessaire. Considérer des alternatives comme des cartes statiques ou des tuiles vectorielles simplifiées.
- **Source** : LLM · confiance 0.60 · `GREEN-150e5903`

### [MAJEURE] GREEN-THIRD-PARTY — Ressource chargée depuis un domaine tiers (unpkg.com)

- **Emplacement** : `views/partials/entete.ejs` lignes 7, 8, 10
- **Preuve** :

```
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
```

- **Correction** : Héberger Font Awesome en local ou supprimer les icônes inutilisées. Utiliser des icônes système ou des alternatives plus légères.
- **Source** : LLM + statique · confiance 0.98 · `GREEN-bbd0cd42`

### [MAJEURE] GREEN-HEAVY-DEP — Importation d'une bibliothèque lourde (Leaflet)

- **Emplacement** : `views/partials/entete.ejs:10`
- **Preuve** :

```
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
```

- **Correction** : Utiliser une solution plus légère pour la carte ou charger Leaflet uniquement si nécessaire. Considérer des alternatives comme des cartes statiques ou des tuiles vectorielles simplifiées.
- **Source** : LLM · confiance 0.60 · `GREEN-e4e715a5`

### [MAJEURE] GREEN-NO-CACHE — same data fetched or computed repeatedly without caching

- **Emplacement** : `views/trajet.ejs:19`
- **Preuve** :

```
<% commentaires.forEach(function (c) { %>
```

- **Source** : LLM · confiance 0.60 · `GREEN-9198fade`

### [MINEURE] GREEN-HEAVY-DEP — Dépendance lourde : moment

- **Emplacement** : `package.json:15`
- **Preuve** :

```json
moment 2.29.3
```

- **Correction** : Remplacer par une alternative plus légère : dayjs, date-fns ou l'API Intl native (moment pèse environ 300 Ko avec ses locales).
- **Source** : statique · confiance 0.70 · `GREEN-ef563eaf`

### [MINEURE] GREEN-THIRD-PARTY — Police tierce non locale chargée

- **Emplacement** : `public/css/style.css:3`
- **Preuve** :

```css
font-family: "Helvetica Neue", Arial, sans-serif;
```

- **Correction** : Remplacer "Helvetica Neue" par une police système locale (ex: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto) ou une police open source comme Inter pour réduire les dépendances externes.
- **Source** : LLM · confiance 0.60 · `GREEN-3ccc9a58`

### [MINEURE] GREEN-IMG-FORMAT — Image dans un format peu efficace (PNG)

- **Emplacement** : `public/img/avatars/membre-1.png`
- **Preuve** :

```
public/img/avatars/membre-1.png : 1079 Ko
```

- **Correction** : Convertir en WebP ou AVIF, généralement 30 à 50 % plus légers.
- **Source** : statique · confiance 0.70 · `GREEN-ce367190`

### [MINEURE] GREEN-IMG-FORMAT — Image dans un format peu efficace (PNG)

- **Emplacement** : `public/img/avatars/membre-2.png`
- **Preuve** :

```
public/img/avatars/membre-2.png : 1248 Ko
```

- **Correction** : Convertir en WebP ou AVIF, généralement 30 à 50 % plus légers.
- **Source** : statique · confiance 0.70 · `GREEN-853a283c`

### [MINEURE] GREEN-HEAVY-ASSET — Image lourde (840 Ko)

- **Emplacement** : `public/img/avatars/membre-3.png`
- **Preuve** :

```
public/img/avatars/membre-3.png : 840 Ko
```

- **Correction** : Redimensionner l'image à sa taille d'affichage et la compresser (viser moins de 200 Ko), proposer srcset pour les écrans.
- **Source** : statique · confiance 0.90 · `GREEN-3b66ca51`

### [MINEURE] GREEN-IMG-FORMAT — Image dans un format peu efficace (PNG)

- **Emplacement** : `public/img/avatars/membre-3.png`
- **Preuve** :

```
public/img/avatars/membre-3.png : 840 Ko
```

- **Correction** : Convertir en WebP ou AVIF, généralement 30 à 50 % plus légers.
- **Source** : statique · confiance 0.70 · `GREEN-5df93631`

### [MINEURE] GREEN-IMG-FORMAT — Image dans un format peu efficace (PNG)

- **Emplacement** : `public/img/campus.png`
- **Preuve** :

```
public/img/campus.png : 3328 Ko
```

- **Correction** : Convertir en WebP ou AVIF, généralement 30 à 50 % plus légers.
- **Source** : statique · confiance 0.70 · `GREEN-4586663a`

### [MINEURE] GREEN-HEAVY-DEP — Dépendance lourde inutile

- **Emplacement** : `routes/trajets.js:3`
- **Preuve** :

```javascript
const moment = require("moment");
```

- **Correction** : Remplacez moment.js par une solution plus légère comme date-fns ou util.date, ou utilisez le format natif de la date si possible.
- **Source** : LLM · confiance 0.60 · `GREEN-2288e88e`

### [MINEURE] GREEN-NO-CACHE — Filtrage inefficace et dangereux

- **Emplacement** : `routes/trajets.js:23`
- **Preuve** :

```javascript
liste = lignes.filter(function (trajet) { return eval(req.query.filtre); });
```

- **Correction** : Utilisez une expression de filtre sécurisée (ex: req.query.filtre.split(' AND ').map(...)) au lieu d'eval() pour éviter les injections et améliorer la performance.
- **Source** : LLM · confiance 0.60 · `GREEN-aa16fb7c`

### [MINEURE] GREEN-DOM-IN-LOOP — Calcul répété dans une boucle

- **Emplacement** : `routes/trajets.js:27`
- **Preuve** :

```javascript
trajet.dateLisible = moment(trajet.date).format("dddd D MMMM [à] HH[h]mm");
```

- **Correction** : Générez la date lisible en parallèle avec les coordonnées ou cachez-la pour éviter de recalculer chaque objet du tableau.
- **Source** : LLM · confiance 0.60 · `GREEN-1929d02b`

### [MINEURE] GREEN-THIRD-PARTY — Ressource chargée depuis un domaine tiers (cdnjs.cloudflare.com)

- **Emplacement** : `views/partials/entete.ejs:8`
- **Preuve** :

```
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.css">
```

- **Correction** : Limiter les ressources tierces : héberger les polices localement (WOFF2, sous-ensemble), supprimer les trackers non indispensables (CNUMR n°4, RGESN 6.x).
- **Source** : statique · confiance 0.85 · `GREEN-7eb9abcb`

### [MINEURE] GREEN-IMG-LAZY — Image chargée sans lazy loading

- **Emplacement** : `views/partials/entete.ejs:14`
- **Preuve** :

```
<img src="/public/img/logo.svg" alt="Covoit'Campus, accueil" width="150" height="36">
```

- **Correction** : Ajouter l'attribut loading="lazy" à l'élément img pour charger l'image uniquement lorsque nécessaire.
- **Source** : LLM + statique · confiance 0.75 · `GREEN-f31dbe1d`

### [MINEURE] GREEN-IMG-LAZY — Image chargée sans lazy loading

- **Emplacement** : `views/trajet.ejs:4`
- **Preuve** :

```
<img src="/public/img/avatars/<%= trajet.avatar %>" alt="" class="avatar-grand">
```

- **Correction** : Ajouter loading="lazy" aux images hors du premier écran et préciser width/height pour éviter les recalculs de mise en page (CNUMR, bonne pratique n°34).
- **Source** : LLM + statique · confiance 0.75 · `GREEN-e97d5e04`


## Couverture et méthodologie

- Fichiers inventoriés : 20, analysés statiquement : 20.
- Analyse statique : règles déterministes par axe (exécution multiprocessus).
- LLM Accessibilité : 5 morceaux analysés, 0 non analysés.
- LLM Sécurité : 10 morceaux analysés, 0 non analysés.
- LLM Green IT : 10 morceaux analysés, 0 non analysés.

## Limites

- Les règles statiques sont des heuristiques : elles peuvent manquer des cas ou en signaler à tort.
- Les constats issus du LLM sont vérifiés (la preuve citée doit exister dans le code) mais restent à relire.
- La table de dépendances vulnérables embarquée n'est pas exhaustive : compléter avec npm audit / pip-audit.
- Le contraste n'est vérifié que lorsque les deux couleurs sont déclarées dans la même règle CSS.

## Annexe — À vérifier (confiance faible)

- [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des entrées utilisateur — `routes/compte.js:29` (confiance 0.35)
