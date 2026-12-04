# Audit — T-AIA-901-PAR-9-1-crashlearn-1

> Généré par auditor le 03/12/2026 à 16:01 · durée 20 min
> Modèle : mistral-small (mammouth, proxy) · 400 appels LLM

## Synthèse

| Axe | Critique | Majeure | Mineure | Total |
|---|---|---|---|---|
| Accessibilité | 5 | 3 | 13 | 21 |
| Sécurité | 1 | 16 | 4 | 21 |
| Green IT | 3 | 18 | 19 | 40 |

## Corrections prioritaires

1. [CRITIQUE] GREEN-COSTLY-LOOP — Boucles imbriquées sur la même collection (range) (5 occurrences) — `env_simulation.py` lignes 594, 602, 610, 631, 1102
2. [CRITIQUE] A11Y-IMG-ALT — Élément SVG sans texte alternatif (4 occurrences) — `Houssem_Lauda-Ferrari/docs/_build/html/_modules/index.html` lignes 104, 108, 217, 231
3. [CRITIQUE] A11Y-IMG-ALT — Élément SVG sans description accessible (4 occurrences) — `Houssem_Lauda-Ferrari/docs/_build/html/_modules/main.html` lignes 107, 124, 133, 217
4. [CRITIQUE] GREEN-COSTLY-LOOP — Boucles imbriquées sur la même collection (enumerate) — `maps/rename.py:23`
5. [CRITIQUE] SEC-ENV-COMMITTED — Fichier d'environnement versionné (.env) — `Houssem_Lauda-Ferrari/.env`
6. [CRITIQUE] A11Y-LANG — Élément HTML sans attribut lang — `Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/reward.html:355`
7. [CRITIQUE] A11Y-IMG-ALT — Image SVG sans texte alternatif — `Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/settings.html:159`
8. [CRITIQUE] A11Y-LINK-TEXT — Lien sans texte accessible — `Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/settings.html:412`
9. [CRITIQUE] GREEN-NO-CACHE — Calcul répété sans mise en cache — `gym/f110_gym/unittest/scan_sim.py:287`
10. [MAJEURE] GREEN-COSTLY-LOOP — Boucles imbriquées sur des données d'index de recherche (5 occurrences) — `Houssem_Lauda-Ferrari/docs/_build/html/_static/searchtools.js` lignes 365, 389, 543, 582, 588

## Accessibilité

### [CRITIQUE] A11Y-IMG-ALT — Élément SVG sans texte alternatif (4 occurrences)

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/_modules/index.html` lignes 104, 108, 217, 231
- **Preuve** :

```html
<circle cx="14.5" cy="9.55" r="3.6"/>
```

- **Correction** : Ajouter un attribut aria-hidden="true" si l'élément est décoratif, ou ajouter un attribut aria-label avec une description appropriée.
- **Source** : LLM · confiance 0.60 · `A11Y-d94debbb`

### [CRITIQUE] A11Y-IMG-ALT — Élément SVG sans description accessible (4 occurrences)

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/_modules/main.html` lignes 107, 124, 133, 217
- **Preuve** :

```html
<symbol id="svg-moon-with-sun" viewBox="0 0 24 24">
```

- **Correction** : Ajouter un attribut aria-label ou role='img' avec une description textuelle à l'élément <symbol> ou au <svg> parent.
- **Source** : LLM · confiance 0.60 · `A11Y-cd5f7517`

### [CRITIQUE] A11Y-LANG — Élément HTML sans attribut lang

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/reward.html:355`
- **Preuve** :

```html
</html>
```

- **Correction** : Ajouter l'attribut lang à la balise <html> avec la langue appropriée, par exemple <html lang="fr">
- **Source** : LLM · confiance 0.60 · `A11Y-72caa641`

### [CRITIQUE] A11Y-IMG-ALT — Image SVG sans texte alternatif

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/settings.html:159`
- **Preuve** :

```html
<span class="icon"><svg><use href="#svg-menu"></use></svg></span>
```

- **Correction** : Ajouter un attribut aria-label ou aria-hidden à l'icône SVG, par exemple : <svg aria-label="Menu"><use href="#svg-menu"></use></svg> ou <svg aria-hidden="true"><use href="#svg-menu"></use></svg> si l'icône est purement décorative.
- **Source** : LLM · confiance 0.60 · `A11Y-e525521a`

### [CRITIQUE] A11Y-LINK-TEXT — Lien sans texte accessible

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/settings.html:412`
- **Preuve** :

```html
<a class="viewcode-back" href="../../api.html#src.settings.load_settings">[docs]</a>
```

- **Correction** : Ajouter un attribut aria-label ou aria-labelledby avec un texte descriptif, ou ajouter du texte visible entre les balises <a>. Exemple : <a class="viewcode-back" href="../../api.html#src.settings.load_settings" aria-label="Documentation de la fonction load_settings">Documentation</a>
- **Source** : LLM · confiance 0.60 · `A11Y-43edc50b`

### [MAJEURE] A11Y-LINK-TEXT — Lien sans texte accessible pour les lecteurs d'écran

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/_modules/index.html:215`
- **Preuve** :

```html
<a href="#" class="back-to-top muted-link">
```

- **Correction** : Ajouter un attribut `aria-label` ou `aria-hidden="true"` si le lien est purement iconique, ou inclure un texte visible pour les lecteurs d'écran (le texte 'Back to top' est déjà présent dans un `<span>`, mais le SVG doit avoir une alternative).
- **Source** : LLM · confiance 0.60 · `A11Y-d5a89700`

### [MAJEURE] A11Y-CONTRAST — Contraste de texte insuffisant (3.2:1)

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/_static/pygments.css:100`
- **Preuve** :

```css
body[data-theme="dark"] .highlight .cs { body[data-theme="dark"] .highlight .cs { color: #E50808; font-weight: bold; background-color: #520000 } … }
```

- **Correction** : Assurer un contraste d'au moins 4,5:1 entre le texte et son fond (3:1 pour le texte large) (RGAA 3.2, WCAG 1.4.3).
- **Source** : statique · confiance 0.85 · `A11Y-442c1f64`

### [MAJEURE] A11Y-CONTRAST — Contraste de texte insuffisant (3.2:1)

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/_static/pygments.css:186`
- **Preuve** :

```css
body:not([data-theme="light"]) .highlight .cs { body:not([data-theme="light"]) .highlight .cs { color: #E50808; font-weight: bold; background-color: #520000 } … }
```

- **Correction** : Assurer un contraste d'au moins 4,5:1 entre le texte et son fond (3:1 pour le texte large) (RGAA 3.2, WCAG 1.4.3).
- **Source** : statique · confiance 0.85 · `A11Y-19dd81bf`

### [MINEURE] A11Y-HEADINGS — Niveau de titre incorrect ou manquant

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/_modules/index.html:200`
- **Preuve** :

```html
<p class="caption" role="heading"><span class="caption-text">Référence</span></p>
```

- **Correction** : Remplacer l'élément `<p>` par un élément de titre sémantique comme `<h2>` ou `<h3>` selon la hiérarchie de la page.
- **Source** : LLM · confiance 0.60 · `A11Y-4b81f711`

### [MINEURE] A11Y-HEADINGS — Élément de titre sans niveau de titre explicite

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/_modules/main.html:192`
- **Preuve** :

```html
<p class="caption" role="heading"><span class="caption-text">Guide</span></p>
```

- **Correction** : Remplacer par un élément de titre approprié (<h2>, <h3>, etc.) au lieu d'utiliser role='heading' sans niveau.
- **Source** : LLM · confiance 0.60 · `A11Y-af2eaf20`

### [MINEURE] A11Y-HEADINGS — Titre utilisé comme en-tête sans élément de titre sémantique

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/_modules/main.html:200`
- **Preuve** :

```html
<p class="caption" role="heading"><span class="caption-text">Référence</span></p>
```

- **Correction** : Remplacer <p role="heading"> par <h2> ou un autre élément de titre approprié (<h1>-<h6>).
- **Source** : LLM · confiance 0.60 · `A11Y-14607ea0`

### [MINEURE] A11Y-HEADINGS — Titre utilisé uniquement pour le style

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/reward.html:200`
- **Preuve** :

```html
<p class="caption" role="heading"><span class="caption-text">Référence</span></p>
```

- **Correction** : Remplacer la balise <p> par une balise de titre appropriée (<h2>, <h3>, etc.) en fonction de la hiérarchie du document.
- **Source** : LLM · confiance 0.60 · `A11Y-74d1f0d4`

### [MINEURE] A11Y-LINK-TEXT — Lien sans texte accessible

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/safety.html:215`
- **Preuve** :

```html
<a href="#" class="back-to-top muted-link">
```

- **Correction** : Ajouter du texte descriptif dans l'attribut href ou ajouter un élément de texte visible à l'intérieur de la balise a, par exemple : <a href="#" class="back-to-top muted-link">Remonter en haut</a>
- **Source** : LLM · confiance 0.60 · `A11Y-626a0fac`

### [MINEURE] A11Y-HEADINGS — Élément de titre non conforme

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/trainer.html:200`
- **Preuve** :

```html
<p class="caption" role="heading"><span class="caption-text">Référence</span></p>
```

- **Correction** : Remplacer la balise <p> par une balise de titre appropriée (h2, h3, etc.) en fonction de la hiérarchie du document. Par exemple : <h2 class="caption">Référence</h2>
- **Source** : LLM · confiance 0.60 · `A11Y-47c52b69`

### [MINEURE] A11Y-HEADINGS — Titre utilisé comme paragraphe avec rôle heading

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/guide/entrainement.html:201`
- **Preuve** :

```html
<p class="caption" role="heading"><span class="caption-text">Référence</span></p>
```

- **Correction** : Remplacer la balise <p> par une balise de titre sémantique appropriée (par exemple <h2>Référence</h2>) et supprimer l'attribut role="heading".
- **Source** : LLM · confiance 0.60 · `A11Y-3e41a5e1`

### [MINEURE] A11Y-HEADINGS — Hiérarchie des titres incorrecte

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/guide/entrainement.html:404`
- **Preuve** :

```html
<span id="historique"></span><h2>Historique des corrections<a class="headerlink" href="#historique-des-corrections" title="Lien vers cette rubrique">¶</a></h2>
```

- **Correction** : Placer le titre de niveau h2 avant le titre de niveau h3 ou réorganiser la structure pour respecter la hiérarchie séquentielle des titres.
- **Source** : LLM · confiance 0.60 · `A11Y-16b456c2`

### [MINEURE] A11Y-HEADINGS — Titre utilisé comme paragraphe avec rôle heading

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/index.html:201`
- **Preuve** :

```html
<p class="caption" role="heading"><span class="caption-text">Référence</span></p>
```

- **Correction** : Remplacer la balise <p> par une balise de titre appropriée (<h2>, <h3>, etc.) selon la hiérarchie des titres.
- **Source** : LLM · confiance 0.60 · `A11Y-2322435b`

### [MINEURE] A11Y-HEADINGS — Titre utilisé comme paragraphe avec rôle heading

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/index.html:249`
- **Preuve** :

```html
<p class="caption" role="heading"><span class="caption-text">Guide</span></p>
```

- **Correction** : Remplacer la balise <p> par une balise de titre appropriée (<h2>, <h3>, etc.) selon la hiérarchie des titres.
- **Source** : LLM · confiance 0.60 · `A11Y-5b52367c`

### [MINEURE] A11Y-HEADINGS — Titre utilisé comme paragraphe avec rôle heading

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/index.html:286`
- **Preuve** :

```html
<p class="caption" role="heading"><span class="caption-text">Référence</span></p>
```

- **Correction** : Remplacer la balise <p> par une balise de titre appropriée (<h2>, <h3>, etc.) selon la hiérarchie des titres.
- **Source** : LLM · confiance 0.60 · `A11Y-4d58104d`

### [MINEURE] A11Y-HEADINGS — Page sans titre h1

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/search.html`
- **Correction** : Structurer les titres sans sauter de niveau (h1 puis h2 puis h3) avec un seul h1 par page (RGAA 9.1).
- **Source** : statique · confiance 0.80 · `A11Y-ed2d9513`

### [MINEURE] A11Y-HEADINGS — Niveau de titre manquant ou incorrect

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/search.html:201`
- **Preuve** :

```html
<p class="caption" role="heading"><span class="caption-text">Référence</span></p>
```

- **Correction** : Remplacer la balise <p> par un élément de titre approprié (par exemple, <h2>Référence</h2>) et supprimer l'attribut role="heading".
- **Source** : LLM · confiance 0.60 · `A11Y-2fc857e3`


## Sécurité

### [CRITIQUE] SEC-ENV-COMMITTED — Fichier d'environnement versionné (.env)

- **Emplacement** : `Houssem_Lauda-Ferrari/.env`
- **Preuve** :

```
Houssem_Lauda-Ferrari/.env présent dans le dépôt
```

- **Correction** : Retirer le fichier du dépôt et de l'historique, l'ajouter au .gitignore, révoquer les secrets qu'il contient et fournir un .env.example sans valeurs.
- **Source** : statique · confiance 0.95 · `SEC-fbc636bb`

### [MAJEURE] SEC-XSS — Injection de HTML non échappé (XSS)

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/_static/doctools.js:60`
- **Preuve** :

```javascript
Documentation.PLURAL_EXPR = new Function(
```

- **Correction** : Insérer du texte avec textContent, échapper les sorties (htmlspecialchars en PHP) ou assainir le HTML (DOMPurify) ; éviter eval (OWASP A03).
- **Source** : statique · confiance 0.60 · `SEC-19b75949`

### [MAJEURE] SEC-XSS — Injection de HTML non échappé (XSS)

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/_static/searchtools.js:103`
- **Preuve** :

```javascript
linkEl.innerHTML = _escapeHTML(title);
```

- **Correction** : Insérer du texte avec textContent, échapper les sorties (htmlspecialchars en PHP) ou assainir le HTML (DOMPurify) ; éviter eval (OWASP A03).
- **Source** : statique · confiance 0.80 · `SEC-67c357d8`

### [MAJEURE] SEC-XSS — Injection de HTML non échappé (XSS)

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/_static/searchtools.js:105`
- **Preuve** :

```javascript
listItem.appendChild(document.createElement("span")).innerHTML =
```

- **Correction** : Insérer du texte avec textContent, échapper les sorties (htmlspecialchars en PHP) ou assainir le HTML (DOMPurify) ; éviter eval (OWASP A03).
- **Source** : statique · confiance 0.80 · `SEC-824a6074`

### [MAJEURE] SEC-VULN-DEP — Dépendance vulnérable : pillow >=10.0 (CVE-2023-4863)

- **Emplacement** : `Houssem_Lauda-Ferrari/pyproject.toml:17`
- **Preuve** :

```
pillow >=10.0 — dépassement de tampon (libwebp)
```

- **Correction** : Mettre à jour pillow en version 10.0.1 ou supérieure et figer la version avec un lockfile.
- **Source** : statique · confiance 0.50 · `SEC-a6a5a813`

### [MAJEURE] SEC-INPUT-VALIDATION — Entrée utilisateur non validée dans le chemin de soumission

- **Emplacement** : `agent_loader.py:145`
- **Preuve** :

```python
root = Path(submissions_path).resolve()
```

- **Correction** : Valider et normaliser le chemin d'entrée pour éviter les attaques par traversée de répertoire. Utiliser os.path.abspath() et vérifier que le chemin résolu est bien dans le répertoire attendu.
- **Source** : LLM · confiance 0.60 · `SEC-2a18bea7`

### [MAJEURE] SEC-INPUT-VALIDATION — Utilisation non validée d'une entrée utilisateur (4 occurrences)

- **Emplacement** : `env_simulation.py` lignes 797, 1060, 1064, 1072
- **Preuve** :

```python
def get_obs(self, agent_id: int) -> dict:
```

- **Correction** : Ajouter une validation de l'agent_id pour s'assurer qu'il est dans la plage valide des agents avant de l'utiliser dans les accès aux tableaux (self._sim.agents, self._progress, etc.)
- **Source** : LLM · confiance 0.60 · `SEC-2e4c29b3`

### [MAJEURE] SEC-INPUT-VALIDATION — Utilisation non validée de chemins de fichiers

- **Emplacement** : `gym/f110_gym/envs/laser_models.py` lignes 398, 399
- **Preuve** :

```python
map_img_path = os.path.splitext(map_path)[0] + map_ext
```

- **Correction** : Valider et nettoyer les paramètres map_path et map_ext avant utilisation, en utilisant des fonctions comme os.path.abspath() et en vérifiant les chemins absolus pour éviter les attaques par traversée de répertoire.
- **Source** : LLM · confiance 0.60 · `SEC-f1d2c6c3`

### [MAJEURE] SEC-INPUT-VALIDATION — Ouverture de fichier YAML avec chemin non validé

- **Emplacement** : `gym/f110_gym/envs/laser_models.py:410`
- **Preuve** :

```python
with open(map_path, 'r') as yaml_stream:
```

- **Correction** : Valider le chemin map_path avant de l'utiliser pour lire un fichier YAML, en appliquant des restrictions sur les caractères autorisés et en vérifiant que le chemin est dans un répertoire dédié.
- **Source** : LLM · confiance 0.60 · `SEC-a86c8974`

### [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des chemins d'accès fournis en entrée

- **Emplacement** : `gym/f110_gym/unittest/pyglet_test.py:105`
- **Preuve** :

```python
with open(args.map_path + '.yaml', 'r') as yaml_stream:
```

- **Correction** : Valider et normaliser les chemins d'accès en utilisant des bibliothèques comme os.path pour éviter les attaques par traversée de répertoire. Exemple : utiliser os.path.abspath() et vérifier que le chemin final est bien dans le répertoire attendu.
- **Source** : LLM · confiance 0.60 · `SEC-ba237cad`

### [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des chemins d'accès fournis en entrée

- **Emplacement** : `gym/f110_gym/unittest/pyglet_test.py:116`
- **Preuve** :

```python
map_img = np.array(Image.open(args.map_path + args.map_ext).transpose(Image.FLIP_TOP_BOTTOM)).astype(np.float64)
```

- **Correction** : Valider et normaliser les chemins d'accès en utilisant des bibliothèques comme os.path pour éviter les attaques par traversée de répertoire. Exemple : utiliser os.path.abspath() et vérifier que le chemin final est bien dans le répertoire attendu.
- **Source** : LLM · confiance 0.60 · `SEC-dff72883`

### [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des chemins d'accès

- **Emplacement** : `gym/f110_gym/unittest/scan_sim.py` lignes 241, 242
- **Preuve** :

```python
map_img_path = os.path.splitext(map_path)[0] + map_ext
```

- **Correction** : Valider et normaliser les paramètres map_path et map_ext avant utilisation. Utiliser os.path.abspath() et vérifier les extensions autorisées.
- **Source** : LLM · confiance 0.60 · `SEC-5bebc57f`

### [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des chemins d'accès

- **Emplacement** : `gym/f110_gym/unittest/scan_sim.py:253`
- **Preuve** :

```python
with open(map_path, 'r') as yaml_stream:
```

- **Correction** : Valider et normaliser le paramètre map_path avant utilisation. Utiliser os.path.abspath() et vérifier l'extension .yaml.
- **Source** : LLM · confiance 0.60 · `SEC-1ac6b5cc`

### [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des entrées utilisateur

- **Emplacement** : `maps/convert.py:49`
- **Preuve** :

```python
all_files = glob.glob(args.pattern)
```

- **Correction** : Valider et nettoyer le motif de fichier fourni par l'utilisateur avant de l'utiliser avec glob.glob(). Par exemple, vérifier que le motif ne contient que des caractères autorisés et ne permet pas de traversée de répertoire.
- **Source** : LLM · confiance 0.60 · `SEC-de6ca8cc`

### [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des chemins d'accès aux fichiers

- **Emplacement** : `viz_replay.py:54`
- **Preuve** :

```python
existing = sorted(glob.glob(os.path.join(RECORD_DIR, "episode_*.npz")))
```

- **Correction** : Valider le chemin RECORD_DIR et vérifier que les fichiers correspondent bien au répertoire attendu avant utilisation. Utiliser os.path.abspath() et os.path.realpath() pour normaliser les chemins.
- **Source** : LLM · confiance 0.60 · `SEC-8c85240a`

### [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation du chemin du fichier NPZ

- **Emplacement** : `viz_replay.py:79`
- **Preuve** :

```python
ep = np.load(args.npz)
```

- **Correction** : Valider le chemin du fichier NPZ avant de le charger. Vérifier l'extension, le chemin absolu et s'assurer qu'il se trouve dans un répertoire autorisé.
- **Source** : LLM · confiance 0.60 · `SEC-5880d787`

### [MAJEURE] SEC-INPUT-VALIDATION — Absence de validation des entrées utilisateur pour map_name

- **Emplacement** : `viz_replay.py:118`
- **Preuve** :

```python
auto = os.path.join(_maps_dir, f"{str(ep['map_name']).strip()}.yaml")
```

- **Correction** : Valider et assainir la valeur de 'map_name' avant de l'utiliser dans la construction de chemin. Utiliser une liste blanche de caractères autorisés ou une expression régulière pour s'assurer que le nom du fichier ne contient que des caractères sûrs.
- **Source** : LLM · confiance 0.60 · `SEC-0ee44b58`

### [MINEURE] SEC-INPUT-VALIDATION — Absence de validation des entrées utilisateur pour les cartes

- **Emplacement** : `Houssem_Lauda-Ferrari/scripts/evaluate.py:56`
- **Preuve** :

```python
wanted = args.maps.split(",")
```

- **Correction** : Valider les valeurs de args.maps avant de les utiliser, par exemple en vérifiant qu'elles correspondent à une liste prédéfinie de cartes valides ou en utilisant une expression régulière pour autoriser uniquement les caractères alphanumériques et les tirets.
- **Source** : LLM · confiance 0.60 · `SEC-b80ddb30`

### [MINEURE] SEC-AUTH — Bloc d'exception générique

- **Emplacement** : `gym/f110_gym/unittest/random_trackgen.py:231`
- **Preuve** :

```python
except:
```

- **Correction** : Remplacer 'except:' par une liste de exceptions spécifiques (ex: except Exception as e:) pour éviter l'affichage d'informations sensibles et permettre un traitement plus précis des erreurs.
- **Source** : LLM · confiance 0.60 · `SEC-b672ac2b`

### [MINEURE] SEC-INSECURE-HTTP — Communication non chiffrée (http://)

- **Emplacement** : `maps/examples/waypoint_follow.py:56`
- **Preuve** :

```python
http://codereview.stackexchange.com/questions/86421/line-segment-to-circle-collision-algorithm
```

- **Correction** : Utiliser https:// pour toute ressource ou API distante (OWASP A02).
- **Source** : statique · confiance 0.60 · `SEC-51d7454f`

### [MINEURE] SEC-INPUT-VALIDATION — Utilisation de données d'entrée non validées

- **Emplacement** : `sim_recorder.py:128`
- **Preuve** :

```python
sub_path = args.submissions.strip()
```

- **Correction** : Valider le chemin du fichier avant utilisation avec des vérifications comme os.path.isdir() ou os.path.exists() et rejeter les chemins suspects (contenant des caractères spéciaux ou des séquences comme '../' ou '..\\').
- **Source** : LLM · confiance 0.60 · `SEC-2e42812b`


## Green IT

### [CRITIQUE] GREEN-COSTLY-LOOP — Boucles imbriquées sur la même collection (range) (5 occurrences)

- **Emplacement** : `env_simulation.py` lignes 594, 602, 610, 631, 1102
- **Preuve** :

```python
for i in range(n):
```

- **Correction** : Fusionner les opérations de snapshot des agents en une seule boucle vectorisée ou utiliser des opérations numpy pour traiter tous les agents simultanément afin d'éviter les itérations répétées sur les mêmes données.
- **Source** : LLM + statique · confiance 0.98 · `GREEN-2ba4b116`

### [CRITIQUE] GREEN-NO-CACHE — Calcul répété sans mise en cache

- **Emplacement** : `gym/f110_gym/unittest/scan_sim.py:287`
- **Preuve** :

```python
scan = get_scan(pose, self.theta_dis, self.fov, self.num_beams, self.theta_index_increment, self.sines, self.cosines, self.eps, self.orig_x, self.orig_y, self.orig_c, self.orig_s, self.map_height, sel…
```

- **Correction** : Mettre en cache les résultats de get_scan() pour les mêmes paramètres (sauf pose) afin d'éviter les calculs redondants dans la boucle.
- **Source** : LLM · confiance 0.60 · `GREEN-19f98eba`

### [CRITIQUE] GREEN-COSTLY-LOOP — Boucles imbriquées sur la même collection (enumerate)

- **Emplacement** : `maps/rename.py:23`
- **Preuve** :

```python
for count2, filename2 in enumerate(os.listdir(directory2)):
```

- **Correction** : Éviter la boucle imbriquée en utilisant une seule itération sur les fichiers ou en préchargeant la liste des fichiers avant la boucle principale.
- **Source** : LLM + statique · confiance 0.98 · `GREEN-9205f1b2`

### [MAJEURE] GREEN-NO-CACHE — Données récupérées sans mise en cache

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/_static/searchtools.js:114`
- **Preuve** :

```javascript
fetch(requestUrl)
```

- **Correction** : Mettre en cache les résultats de la requête fetch pour éviter de recharger les mêmes données à chaque itération.
- **Source** : LLM · confiance 0.60 · `GREEN-9c58ba75`

### [MAJEURE] GREEN-COSTLY-LOOP — Boucles imbriquées sur des données d'index de recherche (5 occurrences)

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/_static/searchtools.js` lignes 365, 389, 543, 582, 588
- **Preuve** :

```javascript
for (const [title, foundTitles] of Object.entries(allTitles)) {
```

- **Correction** : Pré-calculer ou optimiser les structures de données pour éviter les boucles imbriquées sur les résultats de recherche. Utiliser des index inversés ou des structures de données plus efficaces pour réduire la complexité.
- **Source** : LLM · confiance 0.60 · `GREEN-2a3e9e0a`

### [MAJEURE] GREEN-HEAVY-DEP — Importation d'une bibliothèque lourde pour une utilisation minimale

- **Emplacement** : `Houssem_Lauda-Ferrari/src/export.py:7`
- **Preuve** :

```python
import torch
```

- **Correction** : Évaluer si PyTorch est strictement nécessaire pour cette tâche d'export ONNX. Si possible, utiliser une bibliothèque plus légère comme ONNX Runtime directement ou un outil dédié à l'export ONNX sans charger l'ensemble de PyTorch. Sinon, documenter clairement pourquoi PyTorch est indispensable malgré son empreinte lourde.
- **Source** : LLM · confiance 0.60 · `GREEN-e48d5be0`

### [MAJEURE] GREEN-NO-CACHE — Récupération répétée de l'état de la simulation sans mise en cache

- **Emplacement** : `demo.py` lignes 85, 86
- **Preuve** :

```python
obs = get_obs(0)
```

- **Correction** : Mettre en cache les valeurs de `info` et `obs` au début de chaque itération de boucle pour éviter de les recalculer ou récupérer à chaque étape.
- **Source** : LLM · confiance 0.60 · `GREEN-a047a020`

### [MAJEURE] GREEN-NO-CACHE — Calcul répété des classements sans mise en cache

- **Emplacement** : `env_simulation.py:824`
- **Preuve** :

```python
ranks = self._compute_ranks()
```

- **Correction** : Mettre en cache le résultat de _compute_ranks() dans une variable d'instance mise à jour uniquement lorsque les données changent (par exemple, après chaque simulation_step), plutôt que de le recalculer à chaque appel de get_obs().
- **Source** : LLM · confiance 0.60 · `GREEN-9e6df9d7`

### [MAJEURE] GREEN-COSTLY-LOOP — Boucle coûteuse sur les adversaires

- **Emplacement** : `gym/f110_gym/envs/base_classes.py:221`
- **Preuve** :

```python
for opp_pose in self.opp_poses:
```

- **Correction** : Vérifier si ray_cast est une opération coûteuse et envisager une optimisation (caching, vectorisation ou parallélisation) ou limiter le nombre d'adversaires traités.
- **Source** : LLM · confiance 0.60 · `GREEN-bb578c57`

### [MAJEURE] GREEN-COSTLY-LOOP — Boucles imbriquées sur la même collection (range)

- **Emplacement** : `gym/f110_gym/envs/collision_models.py:200`
- **Preuve** :

```python
for j in range(i+1, vertices.shape[0]):
```

- **Correction** : Utiliser une structure de données spatiale (comme un octree ou un BVH) pour réduire le nombre de paires à tester, ou pré-calculer les paires candidates
- **Source** : LLM + statique · confiance 0.98 · `GREEN-cd596b70`

### [MAJEURE] GREEN-NO-CACHE — Calculs répétés sans mise en cache

- **Emplacement** : `gym/f110_gym/envs/collision_models.py:329`
- **Preuve** :

```python
for _ in range(1000):
```

- **Correction** : Précalculer les données ou utiliser une structure de cache pour éviter de recalculer les mêmes opérations 1000 fois. Par exemple, pré-générer les perturbations aléatoires ou utiliser un générateur de nombres aléatoires avec une graine fixe pour la reproductibilité.
- **Source** : LLM · confiance 0.60 · `GREEN-0ddc68a6`

### [MAJEURE] GREEN-NO-CACHE — Calcul répété sans mise en cache

- **Emplacement** : `gym/f110_gym/envs/dynamic_models.py:272`
- **Preuve** :

```python
for i in range(10000):
```

- **Correction** : Mettre en cache le résultat de l'appel à vehicle_dynamics_st car les paramètres ne changent pas dans la boucle, ou utiliser une approche vectorisée pour traiter toutes les itérations en une seule fois.
- **Source** : LLM · confiance 0.60 · `GREEN-d9a688b9`

### [MAJEURE] GREEN-DOM-IN-LOOP — Mise à jour du DOM élément par élément dans une boucle

- **Emplacement** : `gym/f110_gym/unittest/pyglet_test.py:163`
- **Preuve** :

```python
for i in range(map_points.shape[0]):
```

- **Correction** : Utiliser une seule opération de rendu pour tous les points (par exemple, en utilisant glDrawArrays ou glDrawElements) au lieu d'ajouter chaque point individuellement dans la boucle.
- **Source** : LLM · confiance 0.60 · `GREEN-bdf52253`

### [MAJEURE] GREEN-HEAVY-DEP — Importation d'une bibliothèque lourde inutilement

- **Emplacement** : `gym/f110_gym/unittest/random_trackgen.py:30`
- **Preuve** :

```python
import cv2
```

- **Correction** : Déplacer l'importation de cv2 uniquement dans les fonctions où il est utilisé, ou supprimer si non nécessaire pour la génération de pistes aléatoires
- **Source** : LLM · confiance 0.60 · `GREEN-9165c97b`

### [MAJEURE] GREEN-HEAVY-DEP — Importation d'une bibliothèque lourde inutilement

- **Emplacement** : `gym/f110_gym/unittest/random_trackgen.py` lignes 33, 34, 35, 36, 37
- **Preuve** :

```python
import numpy as np
```

- **Correction** : Déplacer l'importation de numpy uniquement dans les fonctions où il est utilisé, ou supprimer si non nécessaire pour la génération de pistes aléatoires
- **Source** : LLM · confiance 0.60 · `GREEN-aa3fbffe`

### [MAJEURE] GREEN-HEAVY-DEP — Importation d'une bibliothèque lourde (matplotlib) pour une tâche simple

- **Emplacement** : `gym/f110_gym/unittest/random_trackgen.py:178`
- **Preuve** :

```python
fig, ax = plt.subplots()
```

- **Correction** : Utiliser une bibliothèque plus légère comme PIL/Pillow ou dessiner directement avec des outils plus simples si possible. Si matplotlib est indispensable, s'assurer que le backend utilisé est le plus léger possible.
- **Source** : LLM · confiance 0.60 · `GREEN-3bc1ac4c`

### [MAJEURE] GREEN-HEAVY-DEP — Bibliothèque lourde importée pour une opération simple

- **Emplacement** : `maps/convert.py` lignes 32, 33
- **Preuve** :

```python
import numpy as np
```

- **Correction** : Utiliser des fonctions Python standard (math) au lieu de numpy pour les opérations trigonométriques simples.
- **Source** : LLM · confiance 0.60 · `GREEN-1a7428f4`

### [MAJEURE] GREEN-NO-CACHE — Fichier relu sans mise en cache

- **Emplacement** : `maps/convert.py:65`
- **Preuve** :

```python
headers = list(csv.reader(open(file)))[0:3]
```

- **Correction** : Lire le fichier une seule fois et extraire les en-têtes lors de la première lecture avec pandas.
- **Source** : LLM · confiance 0.60 · `GREEN-2d0a2b4d`

### [MAJEURE] GREEN-NO-CACHE — Appel répété de simulation_step() dans une boucle

- **Emplacement** : `test_integration.py` lignes 53, 54
- **Preuve** :

```python
simulation_step()
```

- **Correction** : Stocker les résultats intermédiaires ou utiliser un cache pour éviter les calculs répétés.
- **Source** : LLM · confiance 0.60 · `GREEN-2ca3c2f6`

### [MAJEURE] GREEN-NO-CACHE — Appel répété de simulation_step() dans une boucle

- **Emplacement** : `test_integration.py:105`
- **Preuve** :

```python
simulation_step()
```

- **Correction** : Stocker les résultats intermédiaires ou utiliser un cache pour éviter les calculs répétés.
- **Source** : LLM · confiance 0.60 · `GREEN-d9f65615`

### [MAJEURE] GREEN-NO-CACHE — Appel répété de simulation_step() dans une boucle

- **Emplacement** : `test_integration.py` lignes 115, 116
- **Preuve** :

```python
simulation_step()
```

- **Correction** : Stocker les résultats intermédiaires ou utiliser un cache pour éviter les calculs répétés.
- **Source** : LLM · confiance 0.60 · `GREEN-1f0476a9`

### [MINEURE] GREEN-DOM-IN-LOOP — Mise à jour du DOM élément par élément dans une boucle (4 occurrences)

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/_static/doctools.js` lignes 83, 86, 91, 94
- **Preuve** :

```javascript
toggledRows.forEach((el) => (el.style.display = "none"));
```

- **Correction** : Regrouper les mises à jour du DOM ou utiliser des méthodes plus efficaces comme classList.toggle() pour éviter les mises à jour répétées.
- **Source** : LLM · confiance 0.60 · `GREEN-8abc06c8`

### [MINEURE] GREEN-NO-CACHE — Sélecteur DOM répété sans mise en cache

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/_static/doctools.js:118`
- **Preuve** :

```javascript
const prevLink = document.querySelector('link[rel="prev"]');
```

- **Correction** : Stocker le résultat du sélecteur dans une variable en dehors de l'écouteur d'événement pour éviter de requêter le DOM à chaque pression de touche.
- **Source** : LLM · confiance 0.60 · `GREEN-27fe2f99`

### [MINEURE] GREEN-NO-CACHE — Sélecteur DOM répété sans mise en cache

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/_static/doctools.js:127`
- **Preuve** :

```javascript
const nextLink = document.querySelector('link[rel="next"]');
```

- **Correction** : Stocker le résultat du sélecteur dans une variable en dehors de l'écouteur d'événement pour éviter de requêter le DOM à chaque pression de touche.
- **Source** : LLM · confiance 0.60 · `GREEN-dcc9ab3d`

### [MINEURE] GREEN-THIRD-PARTY — Ressource chargée depuis un domaine tiers (cdn.jsdelivr.net)

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/guide/architecture.html:421`
- **Preuve** :

```html
<script defer="defer" src="https://cdn.jsdelivr.net/npm/mathjax@4/tex-mml-chtml.js">
```

- **Correction** : Limiter les ressources tierces : héberger les polices localement (WOFF2, sous-ensemble), supprimer les trackers non indispensables (CNUMR n°4, RGESN 6.x).
- **Source** : statique · confiance 0.85 · `GREEN-2080cfa2`

### [MINEURE] GREEN-THIRD-PARTY — Ressource chargée depuis un domaine tiers (cdn.jsdelivr.net)

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/guide/entrainement.html:512`
- **Preuve** :

```html
<script defer="defer" src="https://cdn.jsdelivr.net/npm/mathjax@4/tex-mml-chtml.js">
```

- **Correction** : Limiter les ressources tierces : héberger les polices localement (WOFF2, sous-ensemble), supprimer les trackers non indispensables (CNUMR n°4, RGESN 6.x).
- **Source** : statique · confiance 0.85 · `GREEN-92b8dbc1`

### [MINEURE] GREEN-IMG-LAZY — Image chargée sans lazy loading

- **Emplacement** : `Houssem_Lauda-Ferrari/docs/_build/html/py-modindex.html:259`
- **Preuve** :

```html
<img src="_static/minus.png" class="toggler"
              id="toggle-1" style="display: none" alt="-" />
```

- **Correction** : Ajouter loading="lazy" aux images hors du premier écran et préciser width/height pour éviter les recalculs de mise en page (CNUMR, bonne pratique n°34).
- **Source** : statique · confiance 0.60 · `GREEN-baee4230`

### [MINEURE] GREEN-NO-CACHE — Calcul répété de la moyenne du log_prob sans mise en cache

- **Emplacement** : `Houssem_Lauda-Ferrari/src/learner.py` lignes 203, 204
- **Preuve** :

```python
"entropy": float(-log_prob.detach().mean().cpu()),
```

- **Correction** : Stocker la valeur de log_prob.mean() dans une variable en début de fonction et réutiliser cette variable dans les calculs ultérieurs.
- **Source** : LLM · confiance 0.60 · `GREEN-66766a0e`

### [MINEURE] GREEN-NO-CACHE — Calcul répété de la moyenne de la cible sans mise en cache

- **Emplacement** : `Houssem_Lauda-Ferrari/src/learner.py:210`
- **Preuve** :

```python
"target_q_mean": float(backup.mean().cpu()),
```

- **Correction** : Stocker la valeur de backup.mean() dans une variable en début de fonction et réutiliser cette variable dans les calculs ultérieurs.
- **Source** : LLM · confiance 0.60 · `GREEN-4fb751b9`

### [MINEURE] GREEN-DOM-IN-LOOP — Boucle de mise à jour des données

- **Emplacement** : `env_simulation.py:430`
- **Preuve** :

```python
for i in range(num_cars):
```

- **Correction** : Utiliser une méthode vectorisée ou numpy pour mettre à jour les tableaux en une seule opération plutôt que dans une boucle Python.
- **Source** : LLM · confiance 0.60 · `GREEN-570a4c8b`

### [MINEURE] GREEN-NO-CACHE — Calcul répété sans cache

- **Emplacement** : `env_simulation.py:433`
- **Preuve** :

```python
p0 = self._compute_progress(x, y)
```

- **Correction** : Si la fonction _compute_progress est appelée plusieurs fois avec les mêmes arguments, implémenter un cache (mémoire ou LRU) pour éviter de recalculer le résultat.
- **Source** : LLM · confiance 0.60 · `GREEN-713722e6`

### [MINEURE] GREEN-NO-CACHE — Calcul répété de données sans mise en cache

- **Emplacement** : `env_simulation.py:879`
- **Preuve** :

```python
ranks = self._compute_ranks()
```

- **Correction** : Stocker le résultat de self._compute_ranks() dans une variable d'instance lors de la première utilisation (ligne 824) et réutiliser cette valeur dans get_step_info() au lieu de recalculer.
- **Source** : LLM · confiance 0.60 · `GREEN-92dc8942`

### [MINEURE] GREEN-DOM-IN-LOOP — Mise à jour de la carte dans une boucle

- **Emplacement** : `gym/f110_gym/envs/base_classes.py:513`
- **Preuve** :

```python
agent.set_map(map_path, map_ext)
```

- **Correction** : Optimiser en préchargeant la carte une fois et en l'appliquant aux agents via un dictionnaire ou en évitant les appels répétés si possible.
- **Source** : LLM · confiance 0.60 · `GREEN-00a6c48b`

### [MINEURE] GREEN-NO-CACHE — Calcul répété des sommets

- **Emplacement** : `gym/f110_gym/envs/base_classes.py:551`
- **Preuve** :

```python
all_vertices[i, :, :] = get_vertices(np.append(self.agents[i].state[0:2],self.agents[i].state[4]), self.params['length'], self.params['width'])
```

- **Correction** : Pré-calculer les sommets de tous les véhicules en une seule opération avant le traitement de collision.
- **Source** : LLM · confiance 0.60 · `GREEN-dd374a11`

### [MINEURE] GREEN-HEAVY-DEP — Importation d'une bibliothèque lourde dans les tests

- **Emplacement** : `gym/f110_gym/envs/collision_models.py:287`
- **Preuve** :

```python
import matplotlib.pyplot as plt
```

- **Correction** : Éviter d'importer matplotlib dans les tests unitaires ou utiliser une alternative plus légère comme asciichart ou un mock pour les assertions visuelles.
- **Source** : LLM · confiance 0.60 · `GREEN-8e28bf1a`

### [MINEURE] GREEN-THIRD-PARTY — Chargement d'une dépendance tierce lourde dans les tests

- **Emplacement** : `gym/f110_gym/envs/collision_models.py:287`
- **Preuve** :

```python
import matplotlib.pyplot as plt
```

- **Correction** : Remplacer matplotlib par une solution plus légère pour les tests ou externaliser le rendu graphique dans un script séparé.
- **Source** : LLM · confiance 0.60 · `GREEN-10d8fede`

### [MINEURE] GREEN-HEAVY-DEP — Importation répétée d'une bibliothèque lourde

- **Emplacement** : `gym/f110_gym/unittest/dynamics_test.py:321`
- **Preuve** :

```python
from scipy.integrate import odeint
```

- **Correction** : Déplacer l'importation de scipy.integrate.odeint au niveau du module (en haut du fichier) plutôt que dans chaque méthode de test.
- **Source** : LLM · confiance 0.60 · `GREEN-b9bb4f3e`

### [MINEURE] GREEN-HEAVY-DEP — Importation répétée d'une bibliothèque lourde

- **Emplacement** : `gym/f110_gym/unittest/dynamics_test.py:359`
- **Preuve** :

```python
from scipy.integrate import odeint
```

- **Correction** : Déplacer l'importation de scipy.integrate.odeint au niveau du module (en haut du fichier) plutôt que dans chaque méthode de test.
- **Source** : LLM · confiance 0.60 · `GREEN-81e19dd5`

### [MINEURE] GREEN-HEAVY-DEP — Importation d'une bibliothèque lourde (shapely) pour une opération simple

- **Emplacement** : `gym/f110_gym/unittest/random_trackgen.py:167`
- **Preuve** :

```python
track_poly = shp.Polygon(track_xy)
```

- **Correction** : Vérifier si l'opération de polygone peut être réalisée avec des outils plus légers comme numpy ou des calculs manuels.
- **Source** : LLM · confiance 0.60 · `GREEN-fcba2c9b`

### [MINEURE] GREEN-NO-CACHE — Calcul répété des mêmes données sans mise en cache

- **Emplacement** : `maps/examples/waypoint_follow.py:187`
- **Preuve** :

```python
wpts = np.vstack((self.waypoints[:, self.conf.wpt_xind], self.waypoints[:, self.conf.wpt_yind])).T
```

- **Correction** : Stocker le résultat du calcul dans une variable d'instance lors de l'initialisation (dans load_waypoints) et réutiliser cette variable plutôt que de recalculer à chaque appel de _get_current_waypoint.
- **Source** : LLM · confiance 0.60 · `GREEN-5215144c`


## Couverture et méthodologie

- Fichiers inventoriés : 304, analysés statiquement : 304.
- Analyse statique : règles déterministes par axe (exécution multiprocessus).
- LLM Accessibilité : 59 morceaux analysés, 194 non analysés.
- LLM Sécurité : 175 morceaux analysés, 246 non analysés.
- LLM Green IT : 137 morceaux analysés, 258 non analysés.

Morceaux non analysés par le LLM :

- maps/examples/waypoint_follow.py:210-290 (security) : budget d'appels LLM atteint
- maps/examples/waypoint_follow.py:210-290 (green_it) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/networks.html:1-113 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/networks.html:104-209 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/networks.html:200-274 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/networks.html:265-299 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/networks.html:290-331 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/networks.html:322-376 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/networks.html:367-443 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/bootstrap.html:1-113 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/bootstrap.html:104-209 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/bootstrap.html:200-278 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/bootstrap.html:269-350 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/maps.html:1-113 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/maps.html:104-209 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/maps.html:200-278 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/maps.html:269-351 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/actions.html:1-113 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/actions.html:104-209 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/actions.html:200-292 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/actions.html:283-336 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/actions.html:327-380 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/actions.html:371-437 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/learner.html:1-113 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/learner.html:104-209 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/learner.html:200-269 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/learner.html:260-290 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/learner.html:281-317 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/learner.html:308-352 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/learner.html:343-385 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/learner.html:376-419 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/learner.html:410-439 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/learner.html:430-485 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/learner.html:476-494 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/export.html:1-113 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/export.html:104-209 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/export.html:200-261 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/export.html:252-318 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/observation.html:1-113 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/observation.html:104-209 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/observation.html:200-259 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/observation.html:250-284 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/observation.html:275-335 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/observation.html:326-344 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/environment.html:1-113 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/environment.html:104-209 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/environment.html:200-278 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/environment.html:269-338 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/environment.html:329-389 (accessibility) : budget d'appels LLM atteint
- Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/environment.html:380-427 (accessibility) : budget d'appels LLM atteint
- … et 648 autres

## Limites

- Les règles statiques sont des heuristiques : elles peuvent manquer des cas ou en signaler à tort.
- Les constats issus du LLM sont vérifiés (la preuve citée doit exister dans le code) mais restent à relire.
- La table de dépendances vulnérables embarquée n'est pas exhaustive : compléter avec npm audit / pip-audit.
- Le contraste n'est vérifié que lorsque les deux couleurs sont déclarées dans la même règle CSS.

Erreurs rencontrées pendant l'analyse (2) :

- provider gemini indisponible : backend du provider indisponible (HTTP 503)
- provider ollama indisponible : connexion impossible (ConnectError)

## Annexe — À vérifier (confiance faible)

- [CRITIQUE] A11Y-LINK-TEXT — Label de lien sans texte accessible — `Houssem_Lauda-Ferrari/docs/_build/html/_modules/src/reward.html:231` (confiance 0.35)
- [CRITIQUE] GREEN-NO-CACHE — Cache Numba désactivé — `Houssem_Lauda-Ferrari/docs/_build/html/_modules/main.html` lignes 250, 251 (confiance 0.35)
- [CRITIQUE] GREEN-REQUEST-IN-LOOP — Requête réseau en boucle avec polling — `Houssem_Lauda-Ferrari/docs/_build/html/_static/searchtools.js:154` (confiance 0.35)
- [MAJEURE] GREEN-DOM-IN-LOOP — Mise à jour du DOM élément par élément dans une boucle — `Houssem_Lauda-Ferrari/docs/_build/html/_static/searchtools.js:118` (confiance 0.35)
- [MAJEURE] GREEN-DOM-IN-LOOP — Mise à jour du DOM dans une boucle de surlignage — `Houssem_Lauda-Ferrari/docs/_build/html/_static/searchtools.js:124` (confiance 0.35)
- [MAJEURE] GREEN-DOM-IN-LOOP — Écriture séquentielle dans une boucle — `gym/f110_gym/unittest/random_trackgen.py:221` (confiance 0.35)
- [MAJEURE] GREEN-DOM-IN-LOOP — Mise à jour du DOM élément par élément dans une boucle — `maps/examples/waypoint_follow.py:177` (confiance 0.35)
- [MINEURE] GREEN-NO-CACHE — Calcul répété de la moyenne des Q-values sans mise en cache — `Houssem_Lauda-Ferrari/src/learner.py:207` (confiance 0.35)
- [MINEURE] GREEN-NO-CACHE — Génération de données inutiles — `agent_loader.py:18` (confiance 0.35)
- [MINEURE] GREEN-NO-CACHE — Génération de données inutiles — `agent_loader.py:40` (confiance 0.35)
- [MINEURE] GREEN-COSTLY-LOOP — Boucles imbriquées sur la même collection (range) — `gym/f110_gym/envs/laser_models.py:341` (confiance 0.40)
- [MINEURE] GREEN-NO-CACHE — Calcul de statistiques répété — `viz_replay.py:318` (confiance 0.35)
