# Audit — audit-00-echauffement-main

> Généré par auditor le 04/12/2026 à 09:37 · durée 1 min
> Modèle : mistral-small (mammouth, proxy) · 11 appels LLM

## Synthèse

| Axe | Critique | Majeure | Mineure | Total |
|---|---|---|---|---|
| Accessibilité | 1 | 4 | 1 | 6 |
| Sécurité | 2 | 1 | 0 | 3 |
| Green IT | 1 | 6 | 7 | 14 |

## Corrections prioritaires

1. [CRITIQUE] SEC-XSS — Injection de HTML non échappé (XSS) — `script.js` lignes 13, 14
2. [CRITIQUE] A11Y-KEYBOARD — Élément cliquable inaccessible au clavier — `index.html:40`
3. [CRITIQUE] SEC-SECRET — Secret en clair : clé API Google — `script.js:1`
4. [CRITIQUE] GREEN-REQUEST-IN-LOOP — Polling réseau inutile — `script.js:59`
5. [MAJEURE] GREEN-THIRD-PARTY — Police chargée depuis un service tiers (fonts.googleapis.com) — `index.html` lignes 7, 9
6. [MAJEURE] A11Y-IMG-ALT — Image sans texte alternatif — `index.html:13`
7. [MAJEURE] A11Y-FORM-LABEL — Champ de formulaire sans étiquette — `index.html:49`
8. [MAJEURE] GREEN-HEAVY-ASSET — Image lourde (3920 Ko) — `img/devanture.png`
9. [MAJEURE] A11Y-LANG — Langue de la page non déclarée — `index.html:2`
10. [MAJEURE] A11Y-FOCUS — Indicateur de focus supprimé — `style.css:64`

## Accessibilité

### [CRITIQUE] A11Y-KEYBOARD — Élément cliquable inaccessible au clavier

- **Emplacement** : `index.html:40`
- **Preuve** :

```html
<div class="bouton" onclick="ouvrirCommande()">
```

- **Correction** : Remplacer la div par un élément natif cliquable (button) ou ajouter un attribut tabindex="0" et gérer les événements clavier (Enter/Space).
- **Source** : LLM + statique · confiance 0.98 · `A11Y-8d0268eb`

### [MAJEURE] A11Y-LANG — Langue de la page non déclarée

- **Emplacement** : `index.html:2`
- **Preuve** :

```html
<html>
```

- **Correction** : Ajouter l'attribut lang sur <html>, par exemple <html lang="fr"> (RGAA 8.3).
- **Source** : statique · confiance 0.90 · `A11Y-837e0234`

### [MAJEURE] A11Y-IMG-ALT — Image sans texte alternatif

- **Emplacement** : `index.html:13`
- **Preuve** :

```html
<img src="img/logo.png" class="logo">
```

- **Correction** : Ajouter un attribut alt vide si l'image est décorative, ou un texte descriptif pertinent sinon : alt="Logo de la boulangerie Au Fournil des Lilas".
- **Source** : LLM + statique · confiance 0.98 · `A11Y-9ee8db9f`

### [MAJEURE] A11Y-FORM-LABEL — Champ de formulaire sans étiquette

- **Emplacement** : `index.html:49`
- **Preuve** :

```html
<input type="email" name="email" placeholder="Votre e-mail">
```

- **Correction** : Ajouter un élément label avec un attribut for ou utiliser aria-label/aria-labelledby pour associer le label au champ.
- **Source** : LLM + statique · confiance 0.98 · `A11Y-ed945c6e`

### [MAJEURE] A11Y-FOCUS — Indicateur de focus supprimé

- **Emplacement** : `style.css:64`
- **Preuve** :

```css
outline: none;
```

- **Correction** : Ne pas supprimer outline sans le remplacer par un style :focus-visible bien visible (RGAA 10.7, WCAG 2.4.7).
- **Source** : statique · confiance 0.75 · `A11Y-a318b32b`

### [MINEURE] A11Y-HEADINGS — Saut de niveau de titre : h1 suivi de h4

- **Emplacement** : `index.html:24`
- **Preuve** :

```html
<h4>
```

- **Correction** : Structurer les titres sans sauter de niveau (h1 puis h2 puis h3) avec un seul h1 par page (RGAA 9.1).
- **Source** : statique · confiance 0.85 · `A11Y-ac83c5b1`


## Sécurité

### [CRITIQUE] SEC-SECRET — Secret en clair : clé API Google

- **Emplacement** : `script.js:1`
- **Preuve** :

```javascript
const MAPS_API_KEY = "AIza****";
```

- **Correction** : Stocker la clé API dans une variable d'environnement côté serveur et l'injecter dynamiquement dans le code côté client.
- **Source** : LLM + statique · confiance 0.98 · `SEC-ffd537ab`

### [CRITIQUE] SEC-XSS — Injection de HTML non échappé (XSS)

- **Emplacement** : `script.js` lignes 13, 14
- **Preuve** :

```javascript
document.getElementById("message-accueil").innerHTML =
```

- **Correction** : Utiliser textContent au lieu de innerHTML ou échapper le contenu avec une fonction dédiée comme DOMPurify.
- **Source** : LLM + statique · confiance 0.95 · `SEC-b88548a2`

### [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation du paramètre prenom

- **Emplacement** : `script.js:11`
- **Preuve** :

```javascript
const prenom = params.get("prenom");
```

- **Correction** : Valider et nettoyer les entrées utilisateur avant toute utilisation, par exemple avec une expression régulière pour autoriser uniquement des caractères alphabétiques.
- **Source** : LLM · confiance 0.60 · `SEC-4bb588dd`


## Green IT

### [CRITIQUE] GREEN-REQUEST-IN-LOOP — Polling réseau inutile

- **Emplacement** : `script.js:59`
- **Preuve** :

```javascript
setInterval(rafraichirStatut, 1000);
```

- **Correction** : Utilisez un événement de rafraîchissement (ex: changement d'heure) ou une requête asynchrone unique au lieu du polling toutes les secondes.
- **Source** : LLM · confiance 0.60 · `GREEN-ee1f8d51`

### [MAJEURE] GREEN-HEAVY-ASSET — Image lourde (3920 Ko)

- **Emplacement** : `img/devanture.png`
- **Preuve** :

```
img/devanture.png : 3920 Ko
```

- **Correction** : Redimensionner l'image à sa taille d'affichage et la compresser (viser moins de 200 Ko), proposer srcset pour les écrans.
- **Source** : statique · confiance 0.90 · `GREEN-b7ad3fa0`

### [MAJEURE] GREEN-THIRD-PARTY — Police chargée depuis un service tiers (fonts.googleapis.com)

- **Emplacement** : `index.html` lignes 7, 9
- **Preuve** :

```html
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Playfair+Display:wght@100..900&family=Lobster&family=Roboto:wght@100;300;400;500;700;900&display=swap">
```

- **Correction** : Héberger les polices en local ou utiliser des polices système pour éviter les requêtes externes.
- **Source** : LLM + statique · confiance 0.98 · `GREEN-f51da77c`

### [MAJEURE] GREEN-HEAVY-DEP — Importation d'une bibliothèque lourde (jQuery)

- **Emplacement** : `index.html:9`
- **Preuve** :

```html
<script src="https://code.jquery.com/jquery-3.7.1.js"></script>
```

- **Correction** : Remplacer jQuery par du JavaScript natif ou une bibliothèque plus légère, ou n'importer que les fonctions spécifiques nécessaires.
- **Source** : LLM · confiance 0.60 · `GREEN-5429acc3`

### [MAJEURE] GREEN-THIRD-PARTY — Polices tierces externes non optimisées

- **Emplacement** : `style.css:3`
- **Preuve** :

```css
font-family: "Roboto", sans-serif;
```

- **Correction** : Préférer des polices système ou auto-héberger les polices avec des formats modernes (woff2) et utiliser font-display: swap pour réduire l'impact des blocages de rendu.
- **Source** : LLM · confiance 0.60 · `GREEN-ced82a08`

### [MAJEURE] GREEN-THIRD-PARTY — Polices tierces externes non optimisées

- **Emplacement** : `style.css:14`
- **Preuve** :

```css
font-family: "Lobster", cursive;
```

- **Correction** : Préférer des polices système ou auto-héberger les polices avec des formats modernes (woff2) et utiliser font-display: swap pour réduire l'impact des blocages de rendu.
- **Source** : LLM · confiance 0.60 · `GREEN-ebde7294`

### [MAJEURE] GREEN-THIRD-PARTY — Polices tierces externes non optimisées

- **Emplacement** : `style.css:20`
- **Preuve** :

```css
font-family: "Playfair Display", serif;
```

- **Correction** : Préférer des polices système ou auto-héberger les polices avec des formats modernes (woff2) et utiliser font-display: swap pour réduire l'impact des blocages de rendu.
- **Source** : LLM · confiance 0.60 · `GREEN-ea97f246`

### [MINEURE] GREEN-IMG-FORMAT — Image dans un format peu efficace (PNG)

- **Emplacement** : `img/devanture.png`
- **Preuve** :

```
img/devanture.png : 3920 Ko
```

- **Correction** : Convertir en WebP ou AVIF, généralement 30 à 50 % plus légers.
- **Source** : statique · confiance 0.70 · `GREEN-830f920f`

### [MINEURE] GREEN-HEAVY-ASSET — Image lourde (775 Ko)

- **Emplacement** : `img/logo.png`
- **Preuve** :

```
img/logo.png : 775 Ko
```

- **Correction** : Redimensionner l'image à sa taille d'affichage et la compresser (viser moins de 200 Ko), proposer srcset pour les écrans.
- **Source** : statique · confiance 0.90 · `GREEN-b8827532`

### [MINEURE] GREEN-IMG-FORMAT — Image dans un format peu efficace (PNG)

- **Emplacement** : `img/logo.png`
- **Preuve** :

```
img/logo.png : 775 Ko
```

- **Correction** : Convertir en WebP ou AVIF, généralement 30 à 50 % plus légers.
- **Source** : statique · confiance 0.70 · `GREEN-debc1a84`

### [MINEURE] GREEN-IMG-LAZY — Image chargée sans lazy loading

- **Emplacement** : `index.html:13`
- **Preuve** :

```html
<img src="img/logo.png" class="logo">
```

- **Correction** : Ajouter l'attribut loading="lazy" pour charger l'image uniquement quand elle est visible.
- **Source** : LLM + statique · confiance 0.75 · `GREEN-eeb18ca1`

### [MINEURE] GREEN-IMG-LAZY — Image chargée sans lazy loading

- **Emplacement** : `index.html:20`
- **Preuve** :

```html
<img src="img/devanture.png" alt="La devanture de la boulangerie, rue des Lilas">
```

- **Correction** : Ajouter l'attribut loading="lazy" pour optimiser le chargement.
- **Source** : LLM + statique · confiance 0.75 · `GREEN-cf48fab2`

### [MINEURE] GREEN-IMG-LAZY — Image chargée sans lazy loading

- **Emplacement** : `index.html:28`
- **Preuve** :

```html
<img src="img/separateur.svg" alt="" class="separateur">
```

- **Correction** : Ajouter l'attribut loading="lazy" pour ce séparateur SVG.
- **Source** : LLM + statique · confiance 0.75 · `GREEN-b4a84152`

### [MINEURE] GREEN-NO-CACHE — Données non mises en cache

- **Emplacement** : `script.js:28`
- **Preuve** :

```javascript
fetch("horaires.json")
```

- **Correction** : Mettez en cache le résultat de la requête JSON dans une variable globale pour éviter de le recharger inutilement.
- **Source** : LLM · confiance 0.60 · `GREEN-1eadfc58`


## Couverture et méthodologie

- Fichiers inventoriés : 9, analysés statiquement : 9.
- Analyse statique : règles déterministes par axe (exécution multiprocessus).
- LLM Accessibilité : 2 morceaux analysés, 0 non analysés.
- LLM Sécurité : 3 morceaux analysés, 0 non analysés.
- LLM Green IT : 3 morceaux analysés, 0 non analysés.

## Limites

- Les règles statiques sont des heuristiques : elles peuvent manquer des cas ou en signaler à tort.
- Les constats issus du LLM sont vérifiés (la preuve citée doit exister dans le code) mais restent à relire.
- La table de dépendances vulnérables embarquée n'est pas exhaustive : compléter avec npm audit / pip-audit.
- Le contraste n'est vérifié que lorsque les deux couleurs sont déclarées dans la même règle CSS.
