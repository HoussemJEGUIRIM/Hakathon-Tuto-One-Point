# Audit — audit-01-vitrine-main

> Généré par auditor le 04/12/2026 à 09:49 · durée 2 min
> Modèle : mistral-small (mammouth, proxy) · 39 appels LLM

## Synthèse

| Axe | Critique | Majeure | Mineure | Total |
|---|---|---|---|---|
| Accessibilité | 4 | 3 | 5 | 12 |
| Sécurité | 4 | 5 | 3 | 12 |
| Green IT | 0 | 8 | 18 | 26 |

## Corrections prioritaires

1. [CRITIQUE] A11Y-IMG-ALT — Image sans texte alternatif — `galerie.html` lignes 28, 29, 30, 31
2. [CRITIQUE] SEC-SECRET — Secret en clair : clé API Google — `js/config.js` lignes 4, 5, 6
3. [CRITIQUE] A11Y-KEYBOARD — Élément cliquable inaccessible au clavier — `index.html` lignes 50, 52
4. [CRITIQUE] A11Y-IMG-ALT — Image sans texte alternatif — `index.html:18`
5. [CRITIQUE] A11Y-KEYBOARD — Élément cliquable inaccessible au clavier — `index.html:19`
6. [CRITIQUE] SEC-XSS — Injection de HTML non échappé (XSS) — `js/main.js:27`
7. [CRITIQUE] SEC-SECRET — Secret en clair : clé API Google — `contact.html:33`
8. [CRITIQUE] SEC-SECRET — Mot de passe codé en dur dans le code JavaScript — `js/admin.js:6`
9. [MAJEURE] A11Y-FORM-LABEL — Champ de formulaire sans étiquette (6 occurrences) — `inscription.html` lignes 33, 34, 35, 47, 48, 49
10. [MAJEURE] GREEN-THIRD-PARTY — Police chargée depuis un service tiers (fonts.googleapis.com) — `contact.html:7`

## Accessibilité

### [CRITIQUE] A11Y-IMG-ALT — Image sans texte alternatif

- **Emplacement** : `galerie.html` lignes 28, 29, 30, 31
- **Preuve** :

```html
<img src="img/galerie-1.png">
```

- **Correction** : Ajouter un attribut alt descriptif à l'image, par exemple : alt="Photo d'un match de la saison du Club Omnisport des Tilleuls".
- **Source** : LLM + statique · confiance 0.98 · `A11Y-db41ac79`

### [CRITIQUE] A11Y-IMG-ALT — Image sans texte alternatif

- **Emplacement** : `index.html:18`
- **Preuve** :

```html
<img src="img/logo.png" class="logo">
```

- **Correction** : Ajouter un attribut alt décrivant l'image, par exemple : alt="Logo du Club Omnisport des Tilleuls"
- **Source** : LLM + statique · confiance 0.98 · `A11Y-7c1347ed`

### [CRITIQUE] A11Y-KEYBOARD — Élément cliquable inaccessible au clavier

- **Emplacement** : `index.html:19`
- **Preuve** :

```html
<div class="burger" onclick="basculerMenu()">
```

- **Correction** : Remplacer par un élément <button> ou ajouter des gestionnaires d'événements clavier (onkeydown) et ARIA (role="button")
- **Source** : LLM + statique · confiance 0.98 · `A11Y-ef3747c1`

### [CRITIQUE] A11Y-KEYBOARD — Élément cliquable inaccessible au clavier

- **Emplacement** : `index.html` lignes 50, 52
- **Preuve** :

```html
<div class="fleche gauche" onclick="carrouselPrecedent()">
```

- **Correction** : Remplacer par un élément <button> ou ajouter des gestionnaires d'événements clavier (onkeydown) et ARIA (role="button")
- **Source** : LLM + statique · confiance 0.98 · `A11Y-fc50d80a`

### [MAJEURE] A11Y-FOCUS — Indicateur de focus supprimé

- **Emplacement** : `css/style.css:15`
- **Preuve** :

```css
outline: none;
```

- **Correction** : Ne pas supprimer outline sans le remplacer par un style :focus-visible bien visible (RGAA 10.7, WCAG 2.4.7).
- **Source** : statique · confiance 0.75 · `A11Y-8888f907`

### [MAJEURE] A11Y-LANG — Langue de la page non déclarée

- **Emplacement** : `index.html:2`
- **Preuve** :

```html
<html>
```

- **Correction** : Ajouter l'attribut lang sur <html>, par exemple <html lang="fr"> (RGAA 8.3).
- **Source** : statique · confiance 0.90 · `A11Y-837e0234`

### [MAJEURE] A11Y-FORM-LABEL — Champ de formulaire sans étiquette (6 occurrences)

- **Emplacement** : `inscription.html` lignes 33, 34, 35, 47, 48, 49
- **Preuve** :

```html
<input type="text" name="nom" placeholder="Nom" class="obligatoire">
```

- **Correction** : Associer une étiquette au champ : <label for="id">, champ imbriqué dans <label>, ou aria-label / aria-labelledby. Un placeholder ne remplace pas une étiquette (RGAA 11.1).
- **Source** : statique · confiance 0.90 · `A11Y-bfc8a5c8`

### [MINEURE] A11Y-HEADINGS — Plusieurs titres h1 dans la page

- **Emplacement** : `index.html:40`
- **Preuve** :

```html
<h1>
```

- **Correction** : Structurer les titres sans sauter de niveau (h1 puis h2 puis h3) avec un seul h1 par page (RGAA 9.1).
- **Source** : statique · confiance 0.80 · `A11Y-c0142e54`

### [MINEURE] A11Y-HEADINGS — Saut de niveau de titre : h1 suivi de h3

- **Emplacement** : `index.html:57`
- **Preuve** :

```html
<h3>
```

- **Correction** : Structurer les titres sans sauter de niveau (h1 puis h2 puis h3) avec un seul h1 par page (RGAA 9.1).
- **Source** : statique · confiance 0.85 · `A11Y-2f23eba3`

### [MINEURE] A11Y-HEADINGS — Saut de niveau de titre : h3 suivi de h5

- **Emplacement** : `index.html:74`
- **Preuve** :

```html
<h5>
```

- **Correction** : Structurer les titres sans sauter de niveau (h1 puis h2 puis h3) avec un seul h1 par page (RGAA 9.1).
- **Source** : statique · confiance 0.85 · `A11Y-e81e7aee`

### [MINEURE] A11Y-IMG-ALT — Texte alternatif présent mais trop long

- **Emplacement** : `inscription.html:15`
- **Preuve** :

```html
<a href="index.html"><img src="img/logo.png" alt="Club Omnisport des Tilleuls, accueil" class="logo"></a>
```

- **Correction** : Rendre le texte alternatif plus concis ou utiliser un titre d'image approprié si l'alt est nécessaire pour la compréhension du contenu.
- **Source** : LLM · confiance 0.60 · `A11Y-28407b04`

### [MINEURE] A11Y-HEADINGS — Niveau de titre unique mais acceptable

- **Emplacement** : `inscription.html:27`
- **Preuve** :

```html
<h1>Inscription saison 2025-2026</h1>
```

- **Correction** : Vérifier si d'autres sections du document nécessitent des sous-titres (h2, h3) pour une structure hiérarchique claire.
- **Source** : LLM · confiance 0.60 · `A11Y-f5eed8d8`


## Sécurité

### [CRITIQUE] SEC-SECRET — Secret en clair : clé API Google

- **Emplacement** : `contact.html:33`
- **Preuve** :

```html
src="https://www.google.com/maps/embed/v1/place?key=AIza****&q=Montreuil"
```

- **Correction** : Retirer le secret du dépôt, le révoquer (il reste dans l'historique git) et le charger depuis une variable d'environnement ou un coffre de secrets (OWASP A02/A07).
- **Source** : statique · confiance 0.95 · `SEC-f0c604ce`

### [CRITIQUE] SEC-SECRET — Mot de passe codé en dur dans le code JavaScript

- **Emplacement** : `js/admin.js:6`
- **Preuve** :

```javascript
if (saisie === CONFIG.motDePasseBenevoles) {
```

- **Correction** : Remplacer la vérification côté client par une authentification serveur avec stockage sécurisé des mots de passe (hashage bcrypt/scrypt). Utiliser des sessions ou tokens JWT côté client. Ne jamais stocker de mots de passe en clair ou codés en dur dans le code JavaScript.
- **Source** : LLM · confiance 0.60 · `SEC-bf78b1a0`

### [CRITIQUE] SEC-SECRET — Secret en clair : clé API Google

- **Emplacement** : `js/config.js` lignes 4, 5, 6
- **Preuve** :

```javascript
googleMapsKey: "AIza****",
```

- **Correction** : Utiliser des variables d'environnement ou un système de gestion des secrets pour stocker les clés API au lieu de les hardcoder dans le fichier JavaScript.
- **Source** : LLM + statique · confiance 0.98 · `SEC-0036fc70`

### [CRITIQUE] SEC-XSS — Injection de HTML non échappé (XSS)

- **Emplacement** : `js/main.js:27`
- **Preuve** :

```javascript
document.getElementById("resultat-recherche").innerHTML =
```

- **Correction** : Utiliser textContent au lieu de innerHTML ou appliquer une fonction d'échappement sur la variable q avant insertion.
- **Source** : LLM + statique · confiance 0.95 · `SEC-b883de7e`

### [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des données utilisateur

- **Emplacement** : `js/main.js:21`
- **Preuve** :

```javascript
var q = new URLSearchParams(location.search).get("q");
```

- **Correction** : Valider et sanitizer la variable q avant toute utilisation, notamment avant insertion dans le DOM ou utilisation dans des opérations sensibles.
- **Source** : LLM · confiance 0.60 · `SEC-dd2c96c5`

### [MAJEURE] SEC-PERMISSIVE-CONFIG — Configuration CORS trop permissive

- **Emplacement** : `nginx.conf:12`
- **Preuve** :

```
add_header Access-Control-Allow-Origin *;
```

- **Correction** : Restreindre l'origine autorisée à des domaines spécifiques plutôt que d'utiliser un joker (*) ou configurer des origines dynamiques via des variables comme $http_origin.
- **Source** : LLM · confiance 0.60 · `SEC-6d20de12`

### [MAJEURE] SEC-VULN-DEP — Dépendance vulnérable : jquery 3.4.1 (CVE-2020-11022)

- **Emplacement** : `package.json:10`
- **Preuve** :

```json
jquery 3.4.1 — XSS dans les méthodes de manipulation du DOM
```

- **Correction** : Mettre à jour jquery en version 3.5.0 ou supérieure.
- **Source** : statique · confiance 0.85 · `SEC-931c0cb5`

### [MAJEURE] SEC-VULN-DEP — Dépendance vulnérable : lodash 4.17.15 (CVE-2021-23337)

- **Emplacement** : `package.json:11`
- **Preuve** :

```json
lodash 4.17.15 — injection de commande via template()
```

- **Correction** : Mettre à jour lodash en version 4.17.21 ou supérieure.
- **Source** : statique · confiance 0.85 · `SEC-8c909b99`

### [MAJEURE] SEC-VULN-DEP — Dépendance vulnérable : moment 2.29.1 (CVE-2022-31129)

- **Emplacement** : `package.json:12`
- **Preuve** :

```json
moment 2.29.1 — déni de service (ReDoS) au parsing de dates
```

- **Correction** : Mettre à jour moment en version 2.29.4 ou supérieure.
- **Source** : statique · confiance 0.85 · `SEC-cbab8383`

### [MINEURE] SEC-INSECURE-HTTP — Communication non chiffrée (http://)

- **Emplacement** : `contact.html:37`
- **Preuve** :

```html
<form id="form-contact" action="http://api.club-tilleuls.example/contact" method="post">
```

- **Correction** : Utiliser https:// pour toute ressource ou API distante (OWASP A02).
- **Source** : statique · confiance 0.60 · `SEC-854a683c`

### [MINEURE] SEC-INSECURE-HTTP — Communication non chiffrée (http://)

- **Emplacement** : `js/config.js:3`
- **Preuve** :

```javascript
apiUrl: "http://api.club-tilleuls.example",
```

- **Correction** : Utiliser https:// pour toute ressource ou API distante (OWASP A02).
- **Source** : statique · confiance 0.60 · `SEC-e84385e1`

### [MINEURE] SEC-UNPINNED-DEP — Aucun lockfile versionné à côté du manifeste

- **Emplacement** : `package.json`
- **Preuve** :

```json
package.json sans lockfile (npm)
```

- **Correction** : Générer et commiter le lockfile (package-lock.json, poetry.lock, composer.lock...) pour figer les versions réellement installées.
- **Source** : statique · confiance 0.80 · `SEC-873b24d0`


## Green IT

### [MAJEURE] GREEN-THIRD-PARTY — Police chargée depuis un service tiers (fonts.googleapis.com)

- **Emplacement** : `contact.html:7`
- **Preuve** :

```html
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Montserrat:wght@100..900&family=Open+Sans:wght@300..800&family=Bebas+Neue&family=Pacifico&display=swap">
```

- **Correction** : Préférer des polices système ou héberger les fichiers de polices en local pour réduire les dépendances externes et améliorer la performance.
- **Source** : LLM + statique · confiance 0.98 · `GREEN-8ee09fc4`

### [MAJEURE] GREEN-THIRD-PARTY — Police chargée depuis un service tiers (fonts.googleapis.com)

- **Emplacement** : `galerie.html:7`
- **Preuve** :

```html
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Montserrat:wght@100..900&family=Open+Sans:wght@300..800&family=Bebas+Neue&family=Pacifico&display=swap">
```

- **Correction** : Télécharger les polices et les héberger en local pour éviter la dépendance à un service externe.
- **Source** : LLM + statique · confiance 0.98 · `GREEN-7f78c807`

### [MAJEURE] GREEN-HEAVY-ASSET — Image lourde (2155 Ko)

- **Emplacement** : `img/galerie-1.png`
- **Preuve** :

```
img/galerie-1.png : 2155 Ko
```

- **Correction** : Redimensionner l'image à sa taille d'affichage et la compresser (viser moins de 200 Ko), proposer srcset pour les écrans.
- **Source** : statique · confiance 0.90 · `GREEN-f830effc`

### [MAJEURE] GREEN-HEAVY-ASSET — Image lourde (2846 Ko)

- **Emplacement** : `img/galerie-2.png`
- **Preuve** :

```
img/galerie-2.png : 2846 Ko
```

- **Correction** : Redimensionner l'image à sa taille d'affichage et la compresser (viser moins de 200 Ko), proposer srcset pour les écrans.
- **Source** : statique · confiance 0.90 · `GREEN-ca2cfa85`

### [MAJEURE] GREEN-HEAVY-ASSET — Image lourde (2845 Ko)

- **Emplacement** : `img/galerie-3.png`
- **Preuve** :

```
img/galerie-3.png : 2845 Ko
```

- **Correction** : Redimensionner l'image à sa taille d'affichage et la compresser (viser moins de 200 Ko), proposer srcset pour les écrans.
- **Source** : statique · confiance 0.90 · `GREEN-d449f9aa`

### [MAJEURE] GREEN-HEAVY-ASSET — Image lourde (2484 Ko)

- **Emplacement** : `img/galerie-4.png`
- **Preuve** :

```
img/galerie-4.png : 2484 Ko
```

- **Correction** : Redimensionner l'image à sa taille d'affichage et la compresser (viser moins de 200 Ko), proposer srcset pour les écrans.
- **Source** : statique · confiance 0.90 · `GREEN-c3dd519b`

### [MAJEURE] GREEN-HEAVY-DEP — Utilisation d'une bibliothèque lourde pour une simple opération

- **Emplacement** : `js/inscription.js:31`
- **Preuve** :

```javascript
var naissance = moment(donnees.get("naissance"), "DD/MM/YYYY");
```

- **Correction** : Remplacer moment.js par l'API native Date ou une alternative légère comme date-fns
- **Source** : LLM · confiance 0.60 · `GREEN-334a9824`

### [MAJEURE] GREEN-THIRD-PARTY — Chargement d'une bibliothèque tierce lourde

- **Emplacement** : `js/inscription.js:31`
- **Preuve** :

```javascript
var naissance = moment(donnees.get("naissance"), "DD/MM/YYYY");
```

- **Correction** : Utiliser des fonctions natives du navigateur ou une bibliothèque légère comme date-fns
- **Source** : LLM · confiance 0.60 · `GREEN-9a32591b`

### [MINEURE] GREEN-IMG-LAZY — Image chargée sans lazy loading

- **Emplacement** : `contact.html:12`
- **Preuve** :

```html
<img src="img/logo.png" alt="Club Omnisport des Tilleuls, accueil" class="logo">
```

- **Correction** : Ajouter loading="lazy" aux images hors du premier écran et préciser width/height pour éviter les recalculs de mise en page (CNUMR, bonne pratique n°34).
- **Source** : statique · confiance 0.60 · `GREEN-275c0dc0`

### [MINEURE] GREEN-IMG-LAZY — Image chargée sans lazy loading

- **Emplacement** : `galerie.html:12`
- **Preuve** :

```html
<img src="img/logo.png" alt="Club Omnisport des Tilleuls, accueil" class="logo">
```

- **Correction** : Ajouter l'attribut loading="lazy" à l'élément img pour charger l'image uniquement quand elle est visible à l'écran.
- **Source** : LLM + statique · confiance 0.75 · `GREEN-df0e0b2e`

### [MINEURE] GREEN-IMG-LAZY — Image chargée sans lazy loading

- **Emplacement** : `galerie.html` lignes 28, 29, 30, 31
- **Preuve** :

```html
<img src="img/galerie-1.png">
```

- **Correction** : Ajouter l'attribut loading="lazy" à l'élément img pour charger l'image uniquement quand elle est visible à l'écran.
- **Source** : LLM + statique · confiance 0.75 · `GREEN-f50ab641`

### [MINEURE] GREEN-IMG-LAZY — Image chargée sans lazy loading

- **Emplacement** : `galerie.html:37`
- **Preuve** :

```html
<img src="img/vague.svg" alt="" class="separateur">
```

- **Correction** : Ajouter loading="lazy" aux images hors du premier écran et préciser width/height pour éviter les recalculs de mise en page (CNUMR, bonne pratique n°34).
- **Source** : statique · confiance 0.60 · `GREEN-8eda44b4`

### [MINEURE] GREEN-IMG-FORMAT — Image dans un format peu efficace (PNG)

- **Emplacement** : `img/galerie-1.png`
- **Preuve** :

```
img/galerie-1.png : 2155 Ko
```

- **Correction** : Convertir en WebP ou AVIF, généralement 30 à 50 % plus légers.
- **Source** : statique · confiance 0.70 · `GREEN-2226e6ff`

### [MINEURE] GREEN-IMG-FORMAT — Image dans un format peu efficace (PNG)

- **Emplacement** : `img/galerie-2.png`
- **Preuve** :

```
img/galerie-2.png : 2846 Ko
```

- **Correction** : Convertir en WebP ou AVIF, généralement 30 à 50 % plus légers.
- **Source** : statique · confiance 0.70 · `GREEN-7abe9f94`

### [MINEURE] GREEN-IMG-FORMAT — Image dans un format peu efficace (PNG)

- **Emplacement** : `img/galerie-3.png`
- **Preuve** :

```
img/galerie-3.png : 2845 Ko
```

- **Correction** : Convertir en WebP ou AVIF, généralement 30 à 50 % plus légers.
- **Source** : statique · confiance 0.70 · `GREEN-06f7a437`

### [MINEURE] GREEN-IMG-FORMAT — Image dans un format peu efficace (PNG)

- **Emplacement** : `img/galerie-4.png`
- **Preuve** :

```
img/galerie-4.png : 2484 Ko
```

- **Correction** : Convertir en WebP ou AVIF, généralement 30 à 50 % plus légers.
- **Source** : statique · confiance 0.70 · `GREEN-2e7272d1`

### [MINEURE] GREEN-HEAVY-ASSET — Image lourde (857 Ko)

- **Emplacement** : `img/logo.png`
- **Preuve** :

```
img/logo.png : 857 Ko
```

- **Correction** : Redimensionner l'image à sa taille d'affichage et la compresser (viser moins de 200 Ko), proposer srcset pour les écrans.
- **Source** : statique · confiance 0.90 · `GREEN-b8827532`

### [MINEURE] GREEN-IMG-FORMAT — Image dans un format peu efficace (PNG)

- **Emplacement** : `img/logo.png`
- **Preuve** :

```
img/logo.png : 857 Ko
```

- **Correction** : Convertir en WebP ou AVIF, généralement 30 à 50 % plus légers.
- **Source** : statique · confiance 0.70 · `GREEN-debc1a84`

### [MINEURE] GREEN-THIRD-PARTY — Police chargée depuis un service tiers (fonts.googleapis.com) (7 occurrences)

- **Emplacement** : `index.html` lignes 7, 8, 9, 11, 12, 13, 14
- **Preuve** :

```html
<link rel="preconnect" href="https://fonts.googleapis.com">
```

- **Correction** : Limiter les ressources tierces : héberger les polices localement (WOFF2, sous-ensemble), supprimer les trackers non indispensables (CNUMR n°4, RGESN 6.x).
- **Source** : statique · confiance 0.85 · `GREEN-f51da77c`

### [MINEURE] GREEN-IMG-LAZY — Image chargée sans lazy loading

- **Emplacement** : `index.html:18`
- **Preuve** :

```html
<img src="img/logo.png" class="logo">
```

- **Correction** : Ajouter loading="lazy" aux images hors du premier écran et préciser width/height pour éviter les recalculs de mise en page (CNUMR, bonne pratique n°34).
- **Source** : statique · confiance 0.60 · `GREEN-740acf9c`

### [MINEURE] GREEN-THIRD-PARTY — Police chargée depuis un service tiers (fonts.googleapis.com) (4 occurrences)

- **Emplacement** : `inscription.html` lignes 7, 8, 10, 11
- **Preuve** :

```html
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Montserrat:wght@100..900&family=Open+Sans:wght@300..800&family=Bebas+Neue&family=Pacifico&display=swap">
```

- **Correction** : Limiter les ressources tierces : héberger les polices localement (WOFF2, sous-ensemble), supprimer les trackers non indispensables (CNUMR n°4, RGESN 6.x).
- **Source** : statique · confiance 0.85 · `GREEN-2f723a22`

### [MINEURE] GREEN-IMG-LAZY — Image chargée sans lazy loading

- **Emplacement** : `inscription.html:15`
- **Preuve** :

```html
<img src="img/logo.png" alt="Club Omnisport des Tilleuls, accueil" class="logo">
```

- **Correction** : Ajouter loading="lazy" aux images hors du premier écran et préciser width/height pour éviter les recalculs de mise en page (CNUMR, bonne pratique n°34).
- **Source** : statique · confiance 0.60 · `GREEN-c404e48d`

### [MINEURE] GREEN-REQUEST-IN-LOOP — Écouteur d'événement scroll inutilement actif

- **Emplacement** : `js/main.js:96`
- **Preuve** :

```javascript
window.addEventListener("scroll", function () {
```

- **Correction** : Remplacer l'écouteur sur 'scroll' par IntersectionObserver pour ne calculer que les éléments entrant dans le viewport, ce qui réduit la consommation CPU et évite les recalculs inutiles lors du défilement.
- **Source** : LLM · confiance 0.60 · `GREEN-30c1714f`

### [MINEURE] GREEN-HEAVY-DEP — Dépendance lourde : jquery

- **Emplacement** : `package.json:10`
- **Preuve** :

```json
jquery 3.4.1
```

- **Correction** : Remplacer par une alternative plus légère : API DOM native (querySelector, fetch, classList).
- **Source** : statique · confiance 0.70 · `GREEN-cd272968`

### [MINEURE] GREEN-HEAVY-DEP — Dépendance lourde : lodash

- **Emplacement** : `package.json:11`
- **Preuve** :

```json
lodash 4.17.15
```

- **Correction** : Remplacer par une alternative plus légère : imports ciblés (lodash-es, lodash/debounce) ou méthodes natives (Array, Object).
- **Source** : statique · confiance 0.70 · `GREEN-ccb97f0d`

### [MINEURE] GREEN-HEAVY-DEP — Dépendance lourde : moment

- **Emplacement** : `package.json:12`
- **Preuve** :

```json
moment 2.29.1
```

- **Correction** : Remplacer par une alternative plus légère : dayjs, date-fns ou l'API Intl native (moment pèse environ 300 Ko avec ses locales).
- **Source** : statique · confiance 0.70 · `GREEN-94314c98`


## Couverture et méthodologie

- Fichiers inventoriés : 21, analysés statiquement : 21.
- Analyse statique : règles déterministes par axe (exécution multiprocessus).
- LLM Accessibilité : 8 morceaux analysés, 0 non analysés.
- LLM Sécurité : 11 morceaux analysés, 0 non analysés.
- LLM Green IT : 13 morceaux analysés, 0 non analysés.

## Limites

- Les règles statiques sont des heuristiques : elles peuvent manquer des cas ou en signaler à tort.
- Les constats issus du LLM sont vérifiés (la preuve citée doit exister dans le code) mais restent à relire.
- La table de dépendances vulnérables embarquée n'est pas exhaustive : compléter avec npm audit / pip-audit.
- Le contraste n'est vérifié que lorsque les deux couleurs sont déclarées dans la même règle CSS.

## Annexe — À vérifier (confiance faible)

- [CRITIQUE] SEC-SECRET — Mot de passe des bénévoles en dur dans le code — `js/config.js:9` (confiance 0.35)
- [CRITIQUE] SEC-XSS — Injection de code malveillant via jQuery html() — `js/main.js:67` (confiance 0.35)
- [MAJEURE] GREEN-REQUEST-IN-LOOP — Requête réseau répétée dans une boucle — `js/main.js:34` (confiance 0.45)
