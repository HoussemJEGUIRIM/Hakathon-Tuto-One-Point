# Audit — audit-04-spa-react-main

> Généré par auditor le 04/12/2026 à 09:54 · durée 3 min
> Modèle : mistral-small (mammouth, proxy) · 47 appels LLM

## Synthèse

| Axe | Critique | Majeure | Mineure | Total |
|---|---|---|---|---|
| Accessibilité | 5 | 5 | 2 | 12 |
| Sécurité | 2 | 7 | 4 | 13 |
| Green IT | 1 | 10 | 10 | 21 |

## Corrections prioritaires

1. [CRITIQUE] A11Y-KEYBOARD — Élément cliquable inaccessible au clavier — `src/App.jsx` lignes 28, 29, 31
2. [CRITIQUE] GREEN-HEAVY-DEP — Importation d'une bibliothèque lourde (jQuery) pour une fonctionnalité simple — `src/App.jsx` lignes 2, 3
3. [CRITIQUE] A11Y-LANG — Langue de la page non déclarée — `index.html:2`
4. [CRITIQUE] SEC-SECRET — Secret en clair : jeton JWT — `src/config.js:4`
5. [CRITIQUE] SEC-XSS — Injection de HTML non échappé (XSS) — `src/components/ListeEvenements.jsx:34`
6. [CRITIQUE] A11Y-IMG-ALT — Image sans texte alternatif — `src/App.jsx:26`
7. [CRITIQUE] A11Y-IMG-ALT — Image sans texte alternatif — `src/components/Bandeau.jsx:20`
8. [CRITIQUE] A11Y-IMG-ALT — Image sans texte alternatif — `src/components/ListeEvenements.jsx:29`
9. [MAJEURE] GREEN-THIRD-PARTY — Police chargée depuis un service tiers (fonts.googleapis.com) — `index.html` lignes 7, 8, 9, 10
10. [MAJEURE] A11Y-KEYBOARD — Élément cliquable inaccessible au clavier — `src/components/FiltreCategorie.jsx` lignes 19, 21

## Accessibilité

### [CRITIQUE] A11Y-LANG — Langue de la page non déclarée

- **Emplacement** : `index.html:2`
- **Preuve** :

```html
<html>
```

- **Correction** : Ajouter l'attribut lang avec la valeur appropriée, par exemple : <html lang="fr"> pour un contenu en français.
- **Source** : LLM + statique · confiance 0.98 · `A11Y-837e0234`

### [CRITIQUE] A11Y-IMG-ALT — Image sans texte alternatif

- **Emplacement** : `src/App.jsx:26`
- **Preuve** :

```jsx
<img src="/img/logo.svg" className="logo" />
```

- **Correction** : Ajouter un attribut alt à l'image, par exemple alt="Logo de la Maison des associations"
- **Source** : LLM + statique · confiance 0.75 · `A11Y-b735b450`

### [CRITIQUE] A11Y-KEYBOARD — Élément cliquable inaccessible au clavier

- **Emplacement** : `src/App.jsx` lignes 28, 29, 31
- **Preuve** :

```jsx
<div className={vue === "agenda" ? "onglet actif" : "onglet"} onClick={() =>
```

- **Correction** : Remplacer la div par un élément natif comme <button> ou ajouter des gestionnaires d'événements clavier (onKeyDown) et s'assurer que l'élément est focusable avec tabindex="0"
- **Source** : LLM + statique · confiance 0.98 · `A11Y-f89d7458`

### [CRITIQUE] A11Y-IMG-ALT — Image sans texte alternatif

- **Emplacement** : `src/components/Bandeau.jsx:20`
- **Preuve** :

```jsx
<img key={image.src} src={image.src} className={i === courant ? "visible" : "cachee"} />
```

- **Correction** : Ajouter un attribut alt décrivant le contenu de l'image, par exemple : alt={image.texte} ou alt="Bannière pour {image.texte}"
- **Source** : LLM + statique · confiance 0.75 · `A11Y-0b01687f`

### [CRITIQUE] A11Y-IMG-ALT — Image sans texte alternatif

- **Emplacement** : `src/components/ListeEvenements.jsx:29`
- **Preuve** :

```jsx
<img src={evenement.affiche} className="affiche" />
```

- **Correction** : Ajouter un attribut alt descriptif ou alt="" si l'image est purement décorative. Exemple : <img src={evenement.affiche} className="affiche" alt={evenement.titre} />
- **Source** : LLM + statique · confiance 0.75 · `A11Y-8fe50dbf`

### [MAJEURE] A11Y-FORM-LABEL — Champ de formulaire sans étiquette

- **Emplacement** : `src/components/Connexion.jsx:37`
- **Preuve** :

```jsx
<input
        type="email"
        placeholder="E-mail"
        value={email}
        onChange={(e) =>
```

- **Correction** : Ajouter un attribut 'id' à l'input et un élément 'label' associé avec un attribut 'for' correspondant, ou utiliser 'aria-label'/'aria-labelledby' pour décrire le champ.
- **Source** : LLM + statique · confiance 0.75 · `A11Y-a13d8a06`

### [MAJEURE] A11Y-FORM-LABEL — Champ de formulaire sans étiquette

- **Emplacement** : `src/components/Connexion.jsx:44`
- **Preuve** :

```jsx
<input
        type="password"
        placeholder="Mot de passe"
        value={motDePasse}
        onChange={(e) =>
```

- **Correction** : Ajouter un attribut 'id' à l'input et un élément 'label' associé avec un attribut 'for' correspondant, ou utiliser 'aria-label'/'aria-labelledby' pour décrire le champ.
- **Source** : LLM + statique · confiance 0.75 · `A11Y-d8e78b33`

### [MAJEURE] A11Y-KEYBOARD — Élément cliquable inaccessible au clavier

- **Emplacement** : `src/components/FiltreCategorie.jsx` lignes 19, 21
- **Preuve** :

```jsx
<div className="filtre-option" onClick={() =>
```

- **Correction** : Remplacer le div par un bouton ou ajouter role="button" et tabindex="0".
- **Source** : LLM + statique · confiance 0.98 · `A11Y-9ec38518`

### [MAJEURE] A11Y-FOCUS — Indicateur de focus supprimé

- **Emplacement** : `src/styles/app.css:15`
- **Preuve** :

```css
outline: none !important;
```

- **Correction** : Ne pas supprimer outline sans le remplacer par un style :focus-visible bien visible (RGAA 10.7, WCAG 2.4.7).
- **Source** : statique · confiance 0.75 · `A11Y-da51a70f`

### [MAJEURE] A11Y-CONTRAST — Contraste de texte insuffisant (1.9:1)

- **Emplacement** : `src/styles/app.css:130`
- **Preuve** :

```css
.pied { color: #b0b8c1; … }
```

- **Correction** : Assurer un contraste d'au moins 4,5:1 entre le texte et son fond (3:1 pour le texte large) (RGAA 3.2, WCAG 1.4.3).
- **Source** : statique · confiance 0.85 · `A11Y-ef8428d9`

### [MINEURE] A11Y-HEADINGS — Page sans titre h1

- **Emplacement** : `index.html`
- **Correction** : Structurer les titres sans sauter de niveau (h1 puis h2 puis h3) avec un seul h1 par page (RGAA 9.1).
- **Source** : statique · confiance 0.80 · `A11Y-115edaba`

### [MINEURE] A11Y-KEYBOARD — Élément cliquable non accessible au clavier

- **Emplacement** : `src/components/Administration.jsx:36`
- **Preuve** :

```jsx
<button type="button" className="btn btn-sm btn-danger" onClick={() => supprimer(i.id)}>
```

- **Correction** : Ajouter un attribut aria-label ou du texte visible pour rendre le bouton accessible aux utilisateurs de clavier et lecteurs d'écran.
- **Source** : LLM · confiance 0.60 · `A11Y-a4f580f1`


## Sécurité

### [CRITIQUE] SEC-XSS — Injection de HTML non échappé (XSS)

- **Emplacement** : `src/components/ListeEvenements.jsx:34`
- **Preuve** :

```jsx
<div className="description" dangerouslySetInnerHTML={{ __html: evenement.description }} />
```

- **Correction** : Utiliser une bibliothèque de nettoyage comme DOMPurify pour sanitizer le contenu avant de l'afficher : <div className="description" dangerouslySetInnerHTML={{ __html: DOMPurify.sanitize(evenement.description) }} />
- **Source** : LLM + statique · confiance 0.85 · `SEC-482aa155`

### [CRITIQUE] SEC-SECRET — Secret en clair : jeton JWT

- **Emplacement** : `src/config.js:4`
- **Preuve** :

```javascript
export const ADMIN_TOKEN = "eyJh****";
```

- **Correction** : Utiliser des variables d'environnement ou un gestionnaire de secrets pour stocker les tokens sensibles au lieu de les hardcoder dans le code source.
- **Source** : LLM + statique · confiance 0.98 · `SEC-882abbb4`

### [MAJEURE] SEC-CMD-INJECTION — Injection de commande via noms de fichiers

- **Emplacement** : `.github/workflows/deploy.yml` lignes 27, 28
- **Preuve** :

```yaml
for f in $(find dist -type f); do
```

- **Correction** : Utiliser une liste de fichiers pré-validée ou échapper les caractères spéciaux dans les noms de fichiers avant de les passer à la commande shell. Par exemple : `find dist -type f -print0 | while IFS= read -r -d '' f; do ... done`
- **Source** : LLM · confiance 0.60 · `SEC-1f1f79d9`

### [MAJEURE] SEC-PERMISSIVE-CONFIG — Image tag non spécifique

- **Emplacement** : `Dockerfile:1`
- **Preuve** :

```
FROM node:latest
```

- **Correction** : Utilisez une version spécifique de l'image (ex: FROM node:20) pour garantir la reproductibilité et la sécurité.
- **Source** : LLM · confiance 0.60 · `SEC-d0d9703f`

### [MAJEURE] SEC-VULN-DEP — Dépendance vulnérable : axios 0.21.1 (CVE-2021-3749)

- **Emplacement** : `package.json:13`
- **Preuve** :

```json
axios 0.21.1 — déni de service (ReDoS)
```

- **Correction** : Mettre à jour axios en version 0.21.2 ou supérieure.
- **Source** : statique · confiance 0.85 · `SEC-5591d1c9`

### [MAJEURE] SEC-VULN-DEP — Dépendance vulnérable : lodash 4.17.20 (CVE-2021-23337)

- **Emplacement** : `package.json:17`
- **Preuve** :

```json
lodash 4.17.20 — injection de commande via template()
```

- **Correction** : Mettre à jour lodash en version 4.17.21 ou supérieure.
- **Source** : statique · confiance 0.85 · `SEC-e55edd87`

### [MAJEURE] SEC-VULN-DEP — Dépendance vulnérable : moment 2.29.1 (CVE-2022-31129)

- **Emplacement** : `package.json:18`
- **Preuve** :

```json
moment 2.29.1 — déni de service (ReDoS) au parsing de dates
```

- **Correction** : Mettre à jour moment en version 2.29.4 ou supérieure.
- **Source** : statique · confiance 0.85 · `SEC-196e7058`

### [MAJEURE] SEC-INPUT-VALIDATION — Utilisation de données non validées dans une requête API

- **Emplacement** : `src/components/Administration.jsx:12`
- **Preuve** :

```jsx
adminApi.delete("/inscriptions/" + id).then(() => setInscrits(inscrits.filter((i) => i.id !== id)));
```

- **Correction** : Valider et sanitizer l'identifiant 'id' avant de l'utiliser dans la requête API. Par exemple, vérifier que 'id' est un entier positif ou une chaîne alphanumérique valide.
- **Source** : LLM · confiance 0.60 · `SEC-bb9ebb3a`

### [MAJEURE] SEC-INPUT-VALIDATION — Entrée utilisateur non validée dans une requête API

- **Emplacement** : `src/components/Graphique.jsx:14`
- **Preuve** :

```jsx
const charger = () => api.get("/stats/frequentation?periode=" + periode).then((r) => setStats(r.data));
```

- **Correction** : Valider la valeur de `periode` contre une liste blanche des valeurs autorisées ("semaine", "mois", "annee") avant de l'utiliser dans l'URL de l'API.
- **Source** : LLM · confiance 0.60 · `SEC-55ebb23c`

### [MINEURE] SEC-PERMISSIVE-CONFIG — Écoute sur toutes les interfaces

- **Emplacement** : `Dockerfile:8`
- **Preuve** :

```
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]
```

- **Correction** : Restreignez l'écoute à l'interface locale (ex: --host 127.0.0.1) sauf si nécessaire.
- **Source** : LLM · confiance 0.60 · `SEC-fe0c289a`

### [MINEURE] SEC-UNPINNED-DEP — Aucun lockfile versionné à côté du manifeste

- **Emplacement** : `package.json`
- **Preuve** :

```json
package.json sans lockfile (npm)
```

- **Correction** : Générer et commiter le lockfile (package-lock.json, poetry.lock, composer.lock...) pour figer les versions réellement installées.
- **Source** : statique · confiance 0.80 · `SEC-873b24d0`

### [MINEURE] SEC-XSS — Injection de données non encodées dans le HTML

- **Emplacement** : `src/components/BoutonIcone.jsx:4`
- **Preuve** :

```jsx
<i className={"fa " + icone}></i>
```

- **Correction** : Utiliser une fonction d'encodage pour les classes CSS ou utiliser un attribut spécifique comme data-icon au lieu de la classe dynamique.
- **Source** : LLM · confiance 0.60 · `SEC-9b4f9eb2`

### [MINEURE] SEC-INSECURE-HTTP — Communication non chiffrée (http://)

- **Emplacement** : `src/config.js:1`
- **Preuve** :

```javascript
export const API_URL = "http://api.maison-assos.example/v1";
```

- **Correction** : Utiliser https:// pour toute ressource ou API distante (OWASP A02).
- **Source** : statique · confiance 0.60 · `SEC-86d0e6f1`


## Green IT

### [CRITIQUE] GREEN-HEAVY-DEP — Importation d'une bibliothèque lourde (jQuery) pour une fonctionnalité simple

- **Emplacement** : `src/App.jsx` lignes 2, 3
- **Preuve** :

```jsx
import $ from "jquery";
```

- **Correction** : Remplacer jQuery par des fonctions natives de React ou des bibliothèques légères comme Axios pour les requêtes HTTP, et utiliser les fonctions de manipulation du DOM de React.
- **Source** : LLM · confiance 0.60 · `GREEN-292b0cc6`

### [MAJEURE] GREEN-THIRD-PARTY — Police chargée depuis un service tiers (fonts.googleapis.com)

- **Emplacement** : `index.html` lignes 7, 8, 9, 10
- **Preuve** :

```html
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Poppins:wght@100;200;300;400;500;600;700;800;900&family=Merriweather:wght@300;400;700;900&family=Caveat&display=swap" />
```

- **Correction** : Préférer des polices système ou héberger les polices en local pour réduire les requêtes externes et l'empreinte carbone.
- **Source** : LLM + statique · confiance 0.98 · `GREEN-f51da77c`

### [MAJEURE] GREEN-HEAVY-ASSET — Image lourde (3191 Ko)

- **Emplacement** : `public/img/bandeau-1.png`
- **Preuve** :

```
public/img/bandeau-1.png : 3191 Ko
```

- **Correction** : Redimensionner l'image à sa taille d'affichage et la compresser (viser moins de 200 Ko), proposer srcset pour les écrans.
- **Source** : statique · confiance 0.90 · `GREEN-68169879`

### [MAJEURE] GREEN-HEAVY-ASSET — Image lourde (3929 Ko)

- **Emplacement** : `public/img/bandeau-2.png`
- **Preuve** :

```
public/img/bandeau-2.png : 3929 Ko
```

- **Correction** : Redimensionner l'image à sa taille d'affichage et la compresser (viser moins de 200 Ko), proposer srcset pour les écrans.
- **Source** : statique · confiance 0.90 · `GREEN-cbf9c10c`

### [MAJEURE] GREEN-HEAVY-ASSET — Image lourde (3897 Ko)

- **Emplacement** : `public/img/bandeau-3.png`
- **Preuve** :

```
public/img/bandeau-3.png : 3897 Ko
```

- **Correction** : Redimensionner l'image à sa taille d'affichage et la compresser (viser moins de 200 Ko), proposer srcset pour les écrans.
- **Source** : statique · confiance 0.90 · `GREEN-2e78a648`

### [MAJEURE] GREEN-HEAVY-DEP — Utilisation d'une bibliothèque d'icônes lourde

- **Emplacement** : `src/components/BoutonIcone.jsx:4`
- **Preuve** :

```jsx
<i className={"fa " + icone}></i>
```

- **Correction** : Utiliser des icônes SVG ou des icônes système natives pour éviter de charger Font Awesome. Ou utiliser une version allégée de Font Awesome avec uniquement les icônes nécessaires.
- **Source** : LLM · confiance 0.60 · `GREEN-6bd57a3a`

### [MAJEURE] GREEN-THIRD-PARTY — Chargement d'une bibliothèque tierce lourde

- **Emplacement** : `src/components/BoutonIcone.jsx:4`
- **Preuve** :

```jsx
<i className={"fa " + icone}></i>
```

- **Correction** : Privilégier des icônes natives ou des fichiers SVG locaux pour éviter le chargement de Font Awesome.
- **Source** : LLM · confiance 0.60 · `GREEN-b9f3e9ae`

### [MAJEURE] GREEN-HEAVY-DEP — Importation d'une bibliothèque lourde (lodash) pour quelques fonctions

- **Emplacement** : `src/components/ListeEvenements.jsx` lignes 2, 3
- **Preuve** :

```jsx
import _ from "lodash";
```

- **Correction** : Remplacer lodash par des fonctions natives ou des alternatives légères comme date-fns pour le tri et le filtrage.
- **Source** : LLM · confiance 0.60 · `GREEN-a96547ec`

### [MAJEURE] GREEN-THIRD-PARTY — Police tierce externe chargée

- **Emplacement** : `src/styles/app.css:7`
- **Preuve** :

```css
font-family: "Poppins", sans-serif;
```

- **Correction** : Privilégier des polices système ou héberger les polices en local pour réduire les requêtes réseau.
- **Source** : LLM · confiance 0.60 · `GREEN-26211353`

### [MAJEURE] GREEN-THIRD-PARTY — Police tierce externe chargée

- **Emplacement** : `src/styles/app.css:11`
- **Preuve** :

```css
font-family: "Merriweather", serif;
```

- **Correction** : Privilégier des polices système ou héberger les polices en local pour réduire les requêtes réseau.
- **Source** : LLM · confiance 0.60 · `GREEN-be378047`

### [MAJEURE] GREEN-THIRD-PARTY — Police tierce externe chargée

- **Emplacement** : `src/styles/app.css:69`
- **Preuve** :

```css
font-family: "Caveat", cursive;
```

- **Correction** : Privilégier des polices système ou héberger les polices en local pour réduire les requêtes réseau.
- **Source** : LLM · confiance 0.60 · `GREEN-fb455584`

### [MINEURE] GREEN-VENDORED — Artefacts de build présents dans le dépôt (dist)

- **Emplacement** : `dist`
- **Preuve** :

```
dist/ : 16 fichiers, 16.8 Mo
```

- **Correction** : Ne pas versionner dist/ : l'ajouter au .gitignore et le régénérer à l'installation ou au build.
- **Source** : statique · confiance 0.90 · `GREEN-831b2842`

### [MINEURE] GREEN-HEAVY-DEP — Dépendance lourde : jquery

- **Emplacement** : `package.json:16`
- **Preuve** :

```json
jquery 3.6.0
```

- **Correction** : Remplacer par une alternative plus légère : API DOM native (querySelector, fetch, classList).
- **Source** : statique · confiance 0.70 · `GREEN-5eb212ac`

### [MINEURE] GREEN-HEAVY-DEP — Dépendance lourde : lodash

- **Emplacement** : `package.json:17`
- **Preuve** :

```json
lodash 4.17.20
```

- **Correction** : Remplacer par une alternative plus légère : imports ciblés (lodash-es, lodash/debounce) ou méthodes natives (Array, Object).
- **Source** : statique · confiance 0.70 · `GREEN-fcf199ce`

### [MINEURE] GREEN-HEAVY-DEP — Dépendance lourde : moment

- **Emplacement** : `package.json:18`
- **Preuve** :

```json
moment 2.29.1
```

- **Correction** : Remplacer par une alternative plus légère : dayjs, date-fns ou l'API Intl native (moment pèse environ 300 Ko avec ses locales).
- **Source** : statique · confiance 0.70 · `GREEN-8d26814e`

### [MINEURE] GREEN-IMG-FORMAT — Image dans un format peu efficace (PNG)

- **Emplacement** : `public/img/bandeau-1.png`
- **Preuve** :

```
public/img/bandeau-1.png : 3191 Ko
```

- **Correction** : Convertir en WebP ou AVIF, généralement 30 à 50 % plus légers.
- **Source** : statique · confiance 0.70 · `GREEN-707326b8`

### [MINEURE] GREEN-IMG-FORMAT — Image dans un format peu efficace (PNG)

- **Emplacement** : `public/img/bandeau-2.png`
- **Preuve** :

```
public/img/bandeau-2.png : 3929 Ko
```

- **Correction** : Convertir en WebP ou AVIF, généralement 30 à 50 % plus légers.
- **Source** : statique · confiance 0.70 · `GREEN-5c6c7c68`

### [MINEURE] GREEN-IMG-FORMAT — Image dans un format peu efficace (PNG)

- **Emplacement** : `public/img/bandeau-3.png`
- **Preuve** :

```
public/img/bandeau-3.png : 3897 Ko
```

- **Correction** : Convertir en WebP ou AVIF, généralement 30 à 50 % plus légers.
- **Source** : statique · confiance 0.70 · `GREEN-92a9039e`

### [MINEURE] GREEN-IMG-LAZY — Image chargée de manière eager sans lazy loading

- **Emplacement** : `src/App.jsx:26`
- **Preuve** :

```jsx
<img src="/img/logo.svg" className="logo" />
```

- **Correction** : Ajouter l'attribut loading="lazy" à la balise img pour charger l'image uniquement lorsque nécessaire : <img src="/img/logo.svg" className="logo" loading="lazy" />
- **Source** : LLM · confiance 0.60 · `GREEN-6fd72fbe`

### [MINEURE] GREEN-IMG-LAZY — Image chargée immédiatement au lieu de charger paresseusement

- **Emplacement** : `src/components/Bandeau.jsx:20`
- **Preuve** :

```jsx
<img key={image.src} src={image.src} className={i === courant ? "visible" : "cachee"} />
```

- **Correction** : Ajouter l'attribut loading='lazy' à la balise img pour charger les images de manière paresseuse.
- **Source** : LLM · confiance 0.60 · `GREEN-e4b59d7d`

### [MINEURE] GREEN-IMG-LAZY — Image chargée de manière eager sans lazy loading

- **Emplacement** : `src/components/ListeEvenements.jsx:29`
- **Preuve** :

```jsx
<img src={evenement.affiche} className="affiche" />
```

- **Correction** : Ajouter l'attribut loading="lazy" à la balise img pour charger l'image de manière paresseuse.
- **Source** : LLM · confiance 0.60 · `GREEN-eee74590`


## Couverture et méthodologie

- Fichiers inventoriés : 24, analysés statiquement : 24.
- Analyse statique : règles déterministes par axe (exécution multiprocessus).
- LLM Accessibilité : 12 morceaux analysés, 0 non analysés.
- LLM Sécurité : 15 morceaux analysés, 0 non analysés.
- LLM Green IT : 14 morceaux analysés, 0 non analysés.
- Dossiers non lus (dépendances, builds) : dist.

## Limites

- Les règles statiques sont des heuristiques : elles peuvent manquer des cas ou en signaler à tort.
- Les constats issus du LLM sont vérifiés (la preuve citée doit exister dans le code) mais restent à relire.
- La table de dépendances vulnérables embarquée n'est pas exhaustive : compléter avec npm audit / pip-audit.
- Le contraste n'est vérifié que lorsque les deux couleurs sont déclarées dans la même règle CSS.

## Annexe — À vérifier (confiance faible)

- [MAJEURE] A11Y-KEYBOARD — Élément cliquable inaccessible au clavier — `src/components/FiltreCategorie.jsx:14` (confiance 0.45)
- [MINEURE] GREEN-THIRD-PARTY — CSS Moment.js global impactant le TTI — `src/main.jsx:6` (confiance 0.35)
