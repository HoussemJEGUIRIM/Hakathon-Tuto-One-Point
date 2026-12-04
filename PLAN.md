# Prisme — plan d'amélioration en lots parallèles

4 décembre 2026

10 corrections sont faites (voir « Déjà fait ») ; 11 lots restent (A à I, plus P et V), découpés pour qu'une personne ou une IA prenne chacun le sien sur des fichiers distincts. Pour confier un lot à une IA : lui donner le dépôt, la section « Mode d'emploi » et la section de son lot.

## Objectif jury : ce qui compte avant 17h00

Le jury lit le dépôt GitHub tel qu'il est au **dernier commit avant 17h00**, sans démo ni présentation. Il juge le code des agents et les rapports produits sur deux dépôts : **audit-finale** (lu en premier) et **audit-05-piscine**. Les autres lots servent ensuite ; ceux de cette section passent avant tout le reste.

**Ce qu'on a appris en auditant la piscine sans IA (4 décembre, 13h40).** La piscine est un site presque propre : helmet, rate limit, bcrypt, requêtes préparées, liste blanche pour `ORDER BY`, JWT avec algorithme fixé, lien d'évitement, tableau accessible. C'est un test de **précision** : un rapport qui invente des problèmes y perd sa crédibilité. Or 4 des 15 findings sans IA sont faux :

| Faux positif | Où | Cause |
| --- | --- | --- |
| « Secret committed », **critique** | `.env.example:4`, `JWT_SECRET=remplacer-par-une-valeur-aleatoire-de-32-octets` | gitleaks `generic-api-key` sur une valeur d'exemple |
| « Secret committed », majeure | `tests/creneaux.test.js:4`, `motDePasse: "test-uniquement"` | donnée de test prise pour un secret |
| « Insufficient text contrast », ratio 1.00:1 | `public/css/style.css:16` (`a { color: var(--bleu) }`) | la cascade ignore `.entete a { color: #fff }`, plus spécifique (`style.css:57`) |
| « Static assets served without HTTP caching » | `src/server.js:29`, qui a pourtant `{ maxAge: "7d" }` | la regex de `green.cache` (`audit/rules/green.py:341`) s'arrête au premier `)` de `path.join(...)` |

Vrais défauts de la piscine à retrouver : `img/plan.svg` sans `alt` (`index.html:68`, trouvé) ; redirection vers `connexion.html`, une page qui n'existe pas (`public/js/app.js:42`) ; pas de lockfile alors que le README demande `npm ci` (trouvé) ; même créneau réservable plusieurs fois par la même personne (pas de contrainte unique sur `reservations`) ; JWT valable 30 jours, stocké en `sessionStorage` ; dépendances transitives vulnérables (trouvées).

### Résultats des audits complets (4 décembre, 14h10)

Six audits, sur les deux dépôts évalués, avec Prisme au commit `1bccf77` et `--fallback none`, pour qu'un rapport ne mélange pas deux modèles. Ils sont scorés avec une liste de défauts réels faite à la main, au format de `Hackatlon/tests/expected.json`, avec le même script de correspondance : même axe, même fichier, ligne à ±3. Les listes et le script sont dans `bench/` : `bench/<dépôt>/expected.json`, `bench/<dépôt>/source.txt` (URL et commit), et `bench/score.py`. Pour rescorer : `python bench/score.py bench/audit-finale/expected.json <clone d'audit-finale> reports/<rapport> --list`.

**audit-finale** (48 défauts requis) :

| Moteur | Trouvés | Accessibilité | Sécurité | Écoconception | Faux positifs | Coût |
| --- | --- | --- | --- | --- | --- | --- |
| Sans IA | 29/48 | 11/14 | 12/23 | 6/11 | 0 | 30 s |
| qwen3.5:4b | 32/48 | 11/14 | 13/23 | 8/11 | 0 | 8 min, 89 appels, 12 Wh |
| Opus | **44/48** | 14/14 | 20/23 | 10/11 | 0 | 9 min, 42 appels, 23 Wh |

**audit-05-piscine** (4 défauts requis, 6 pièges à faux positifs) :

| Moteur | Trouvés | Pièges déclenchés | Coût |
| --- | --- | --- | --- |
| Sans IA | 2/4 | 4 | 30 s |
| qwen3.5:4b | 2/4 (+1 en « à confirmer ») | 4 | 11 min, 83 appels, 15 Wh |
| Opus | **3/4** | 5 | 8 min, 50 appels, 24 Wh |

**Nouveaux problèmes révélés par ces audits.**

| #   | Problème                                                                                                                                                                                           | Preuve                                                                                                                                                                                                                                                                                                                                                                                                  | Correctif                                 |
| --- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------- |
| N1  | **Le second avis d'un petit modèle rejette des vrais défauts.** Sur 23 rejets de qwen sur audit-finale, environ 12 étaient vrais, dont 2 critiques                                                 | « SQL injection in query construction » (`routes/trajets.js:17`) rejetée : « the query uses `LIKE '%ville%'`… likely invalid ». « Missing authorization check for profile update » (`routes/compte.js:28`, l'IDOR) rejetée : « if it does not exist or is already handled ». Rejetés aussi : le secret de session par défaut, le message d'erreur non annoncé, l'iframe sans titre, l'avatar sans `alt` | Lot V1                                    |
| N2  | **Les exclusions de `config.toml` rejettent une vraie faille métier.** `exclusions = ["denial of service", "rate limit"]` est cherché comme sous-chaîne dans le titre et le détail                 | Opus a trouvé « Unlimited bookings per swimmer per slot » (piscine, `src/routes/creneaux.js:30`) : rejeté par « topic excluded by configuration (rate limit) »                                                                                                                                                                                                                                          | Lot V2                                    |
| N3  | **Le second avis ne relit jamais les findings des règles et des outils**, alors que le modèle sait reconnaître une valeur d'exemple                                                                | Les 4 pièges des règles restent avec les trois moteurs, dont le « secret » **critique** de `.env.example:4`, premier du Top 10 de la piscine. qwen a pourtant rejeté sa propre version du même finding : « the code represents a template/example »                                                                                                                                                     | Lot P (cause), lot V3 (filet de sécurité) |
| N4  | **Injection SQL critique invisible sans un modèle fort** : `sec.sqli` ne lit pas une requête concaténée sur deux lignes                                                                            | `routes/trajets.js:17-18` : `"SELECT ... " +` puis `"WHERE t.depart LIKE '%" + ville + "%'"`. La regex de `audit/rules/security.py:38` exige `select ... from` et le `" + variable` sur la même ligne                                                                                                                                                                                                   | Lot B9                                    |
| N5  | **Opus rate encore 3 défauts faciles à trouver par une règle**                                                                                                                                     | CSRF (`views/index.ejs:36`), absence de helmet (`server.js`), `.gitignore` qui n'exclut pas `.env`                                                                                                                                                                                                                                                                                                      | Lots B3, B4, E5 (déjà prévus)             |
| N6  | **Top 10 mal choisi** : 10/10 en sécurité, et deux dépendances transitives (`form-data 2.3.3`, `tar 2.2.2`, rangées sur `package.json:1`) passent devant la XSS stockée, l'IDOR et ejs 3.1.6 (RCE) | `reports/audit-finale-opus/REPORT.md`, section Top 10. `report.py:180` limite à 2 findings par règle mais ne réserve aucune place par axe, et ne distingue pas une dépendance directe d'une transitive                                                                                                                                                                                                  | Lot G1 (étendu)                           |
| N7  | **Findings du modèle placés dans le mauvais fichier**                                                                                                                                              | IDOR rangée sur `db.js:10` (le schéma) et « commentaire sans authentification » sur `routes/compte.js:27` : le second avis d'Opus a rejeté ces deux emplacements, à raison. Les failles sont trouvées ailleurs, mais une partie du travail est perdue                                                                                                                                                   | Lot D1 (déjà prévu)                       |
| N8  | **Doublons règle + modèle non fusionnés avec qwen**                                                                                                                                                | `routes/compte.js:12` et `routes/trajets.js:38` : `green.select-star` (règle) et « Excess data in SQL query » (qwen) apparaissent tous les deux                                                                                                                                                                                                                                                         | Lot V4                                    |
|     |                                                                                                                                                                                                    |                                                                                                                                                                                                                                                                                                                                                                                                         |                                           |

**Vrais défauts trouvés par Opus et absents de nos listes**, à ajouter au lot A :
- piscine : un créneau passé reste réservable (`src/routes/creneaux.js:27`) ; la jauge d'affluence est interrogée toutes les minutes alors que rien ne met jamais à jour la table `affluence` (`public/js/app.js:58`, en « à confirmer ») ;
- audit-finale : CDN sans SRI (`entete.ejs:7, 8, 10`), `outline` supprimé (`style.css:76`), second contraste insuffisant (`style.css:69`), `SELECT *` (`compte.js:12`, `trajets.js:38`), image hero en PNG.

**Conséquence pour les rapports finaux.** Ils se font avec Opus, et `--fallback none` : un retour silencieux à qwen ferait perdre 12 défauts sur audit-finale.

**Étapes, dans l'ordre.**

| Heure | Étape | Qui | Détail |
| --- | --- | --- | --- |
| fait | **Livrables commitables** | Ulysse | `reports/` et `runs/` ne sont plus ignorés (`2ccecb5`) ; `main` contient tout le travail (`1bccf77`). Attention : tout dossier de `reports/` et `runs/` part désormais dans le commit. Au commit final, n'ajouter que `reports/audit-finale/`, `reports/audit-05-piscine/` et leurs deux dossiers de `runs/`, pas les essais. |
| 13h45 – 15h30 | **Lot P, précision** (ci-dessous) | 1 personne ou IA | Les 4 faux positifs ci-dessus, avec un test chacun. C'est le gain le plus visible sur la piscine. |
| 14h15 – 15h30 | **Lot V, vérificateur et exclusions** (ci-dessous) | 1 personne ou IA | N1, N2, N3, N8 : plus aucun vrai défaut rejeté par un petit modèle ou par un mot-clé. |
| 13h45 – 15h30 | **Lot B, version courte** | 1 personne ou IA | B9 (`sec.sqli` sur plusieurs lignes, N4) en premier, puis B3 (CSRF) et B4 (helmet), les deux ratés par Opus (N5), puis B1, B2, B6. Ajouter E5 (`.gitignore` sans `.env`) au même lot aujourd'hui. |
| 13h45 – 15h30 | **Lot F2, pages et routes absentes** | 1 personne ou IA | `fetch("/api/reserver/...")` sans route (audit-finale `carte.js:18`) et `connexion.html` absente (piscine `app.js:42`) : une trouvaille par dépôt évalué, qu'aucun outil classique ne fait. |
| 13h45 – 15h30 | **Lot G1 et « Ce qui est bien fait »** | 1 personne ou IA | Top 10 avec au moins 2 findings par axe, dépendances transitives après les failles du code (N6) ; nouvelle section du rapport qui liste les bonnes pratiques détectées (helmet, rate limit, bcrypt, requêtes préparées, lien d'évitement…). Sur la piscine, c'est ce qui montre au jury que l'agent sait distinguer. |
| 15h30 | **Gel du code** | tous | Fusionner dans `main`, `python -m pytest` vert, pyflakes vide. Plus de nouvelle fonction après ce point. |
| 15h40 – 16h00 | **Rapports finaux avec Opus** | 1 personne | `python -m audit https://github.com/RoxaneGall/audit-finale --backend claude --model opus --fallback none --name audit-finale --deadline 16:30` et la même chose pour `https://github.com/RoxaneGall/audit-05-piscine` (`--name audit-05-piscine`), lancés en parallèle : environ 9 min chacun (mesuré à 14h). Puis rescorer avec le banc pour vérifier qu'on fait au moins 44/48 et 3/4, avec 0 piège. |
| 16h20 – 16h45 | **Relecture humaine** | 2 personnes | Lire chaque finding des deux rapports : un faux positif restant se corrige en le retirant à la main avec une note, pas en relançant. Vérifier que `patches/all.diff` passe `git apply --check` sur un clone propre. |
| 16h45 | **Commit final** | 1 personne | Rapports, `runs/.../prompts.jsonl` des deux audits (la preuve que les agents ont travaillé seuls), README à jour. Pousser, puis ouvrir GitHub pour vérifier que les fichiers y sont. |

**Le README est notre seule présentation.** Le jury doit y trouver en 2 minutes : ce que fait Prisme, en quoi c'est un workflow d'agents (explorateur, auditeurs, vérificateur, correcteur), les liens vers les deux rapports évalués, les chiffres mesurés (rappel et faux positifs) et les limites. Remplacer les chiffres non vérifiables (« 80/80 ») par ceux qu'on peut reproduire.

### Lot P — Précision : pas de faux positif sur un site propre

**Fichiers.** `audit/tools_ext.py` (filtre des résultats gitleaks), `audit/rules/security.py` (`sec.secret`), `audit/rules/cascade.py` (spécificité), `audit/rules/green.py` (`green.cache`), `tests/test_rules.py`.

**Approche.**

- **Valeurs d'exemple.** Dans `*.example`, `*.sample`, `*.template`, `*.dist` et `.env.example`, ignorer une valeur qui ressemble à une consigne : elle contient remplacer, replace, changeme, change-me, your-, votre, example, xxx, `<...>`, ou elle est vide. Appliquer le même filtre aux résultats de gitleaks et de `sec.secret`.
- **Données de test.** Dans `tests/`, `test/`, `__tests__` et `*.test.*`, ignorer une valeur qui contient test, fake, dummy, fixture ou example, au lieu de seulement baisser la sévérité d'un niveau.
- **Spécificité CSS.** Quand deux règles s'appliquent au même élément, la couleur retenue est celle du sélecteur le plus spécifique (`.entete a` passe avant `a`), puis la dernière déclarée à égalité. Ajouter un test avec exactement la feuille de la piscine.
- **`green.cache`.** Lire l'appel `express.static(...)` jusqu'à sa parenthèse fermante équilibrée, puis chercher `maxAge`, `setHeaders` ou `immutable`.

**Critères d'acceptation.** Avec `--backend none` sur audit-05-piscine, ces 4 faux positifs ont disparu et `index.html:68` est toujours signalé. Sur audit-finale, aucun finding vrai n'est perdu : comparer les `findings.json` avant et après.

### Lot V — Vérificateur et exclusions : ne plus jeter de vrais défauts

**Pourquoi.** Les audits de 14h montrent que les vrais défauts perdus ne le sont pas toujours faute de détection : ils sont **trouvés puis jetés** par le second avis d'un petit modèle (N1) ou par un filtre de mots-clés (N2). Et le second avis ne relit jamais les findings des règles, même quand le modèle saurait les corriger (N3).

**Fichiers.** `audit/agents/verifier.py` (`excluded`, `second_opinion`), `audit/findings.py` (seulement `same_problem` pour V4), `config.toml`, `tests/test_review.py`.

**Approche.**

- **V1, un petit modèle ne rejette plus un finding grave.**
  - Dans `second_opinion` (`verifier.py:130`), quand le verdict est `invalid` et que le finding est critique ou majeur, le rejeter seulement si le modèle est assez fort. Sinon, le passer en « à confirmer », confiance faible, avec la raison du second avis dans `detail`.
  - Le modèle est assez fort si le backend est `claude`. Tout autre modèle est faible par défaut. Pour changer ce comportement, ajouter une clé `trusted_verifiers = ["claude"]` dans la section `[review]` de `config.toml`.
  - Les findings mineurs restent rejetables par tous les modèles, pour garder le rapport court.
  - Ne pas toucher à l'ancrage (fichier absent, snippet inventé) : ces rejets sont déterministes et justes.
- **V2, les exclusions ne rejettent plus.**
  - `excluded()` (`verifier.py:69`) cherche « rate limit » comme sous-chaîne dans le titre et le détail. Le remplacer par une correspondance sur le **titre seul**, en mots entiers.
  - Un finding exclu passe en « à confirmer » avec la note « topic excluded by configuration (x) », au lieu d'être rejeté. Une personne tranche à la relecture.
  - Dans `config.toml`, garder `"denial of service"`, et remplacer `"rate limit"` par `"missing rate limit"` : c'est le sujet qu'on voulait écarter, pas tout finding qui mentionne une limite.
- **V3, un second avis pour les secrets venus des outils.** Pour les findings `sec.secret` venus de gitleaks ou des règles, et seulement si leur fichier est un exemple (`*.example`, `*.sample`, `*.template`), un test ou un script de démonstration, demander le second avis au modèle, avec la même règle que V1. C'est un filet de sécurité : la vraie correction est déterministe (lot P).
- **V4, fusionner les doublons règle et modèle.** Si un finding du modèle a le même fichier, une ligne à ±2 et la même famille qu'un finding de règle (par exemple `green.llm` « Excess data in SQL query » et `green.select-star`), le fusionner dans le finding de règle comme une occurrence, en gardant le texte du modèle dans `detail`. Étendre `same_problem` à ce cas.

**Critères d'acceptation.**

- Tests hors ligne avec un faux modèle (voir `tests/test_llm.py`) :
  - un verdict `invalid` sur un finding critique, avec un backend ollama, donne « à confirmer » ;
  - le même verdict avec le backend claude donne « rejeté » ;
  - « Unlimited bookings per swimmer per slot » n'est pas exclu ;
  - « Login has no rate limit » l'est, et passe en « à confirmer ».
- Relancer qwen sur audit-finale : l'injection SQL de `trajets.js:17` et l'IDOR de `compte.js:28` sont au moins en « à confirmer ».
- Relancer Opus sur la piscine : la réservation multiple (`creneaux.js:30`) est dans le rapport.

## Mode d'emploi pour une IA

À copier en tête de la demande, avant la section du lot. Prisme audite un dépôt sur trois axes (accessibilité, sécurité, green IT) : des règles déterministes d'abord, puis des agents IA sur des extraits de 150 lignes, un vérificateur, un correcteur et un rapport. Le README du dépôt décrit l'architecture complète.

**Installer et vérifier**

1. Python 3.10 ou plus, Git, Node.js LTS. Dans le dépôt : `npm install` (html-validate, ESLint, creedengo).
2. `python -m pip install -r requirements-dev.txt` (pytest, pyflakes, pillow).
3. Outils optionnels : `bin/gitleaks.exe`, `bin/osv-scanner.exe`, `semgrep` sur le PATH. Sans eux l'audit tourne quand même.
4. Avant et après le travail : `python -m pyflakes audit tests` doit être vide, `python -m pytest` doit passer (69 tests au 4 décembre).

**Dépôt cible de référence** : `git clone https://github.com/RoxaneGall/audit-finale` (application Express + EJS + SQLite truffée de failles volontaires). Audit sans modèle, en quelques secondes : `python -m audit <chemin> --backend none --out <dossier temporaire>`. Le rapport Opus de référence est `reports/audit-finale/` (13 min, 88 appels). Le dossier `reports/` n'est pas versionné : demander ce rapport à Ulysse, ou le régénérer avec `python -m audit <chemin> --backend claude`.

**Sites piégés du banc** : `fixture-repo` (58 défauts) et `boussole` (175 défauts), avec leurs listes `expected.json`. Ils ne sont pas encore dans un dépôt partagé : ils sont sur le poste d'Ulysse (`Desktop/Hackatlon/tests/` et `Desktop/Hackatlon-cible/`). Le lot A les ajoute à `bench/`. D'ici là, les demander à Ulysse.

**Règles communes à tous les lots**

- Bibliothèque standard Python uniquement à l'exécution. Code, commentaires et rapports en anglais.
- Tests sans réseau ni modèle : fixtures écrites dans `tmp_path`, jamais de code d'un dépôt cible dans `tests/` (les sites piégés vont dans `bench/`, voir lot A).
- Une règle = un identifiant déclaré dans `audit/references.py` avec `rule(id, axe, titre, sévérité, références, correctif)`, puis des `Finding` créés avec `mk()` (`audit/rules/__init__.py`).
- Une nouvelle famille de vérifications = une ligne dans la matrice de `audit/coverage.py`.
- Ne modifier que les fichiers listés dans le lot. Un fichier partagé (signalé dans la vue d'ensemble) : ajouts en fin de section, pas de réécriture.
- Une branche par lot, nommée `lot-<lettre>-<sujet>`, partant du commit du lot A. Fins de ligne : laisser Git normaliser (voir lot A).
- Livrer : le diff, les tests ajoutés, et le résultat avant/après sur `audit-finale` quand le lot change des findings.

## Déjà fait (4 décembre)

Les 10 corrections ci-dessous sont sur la branche `feat/patch-checks-and-pages` : code dans `86f9090`, tests dans `cbc1a90`, README dans `7b51036`. Chacune a été vérifiée sur les vraies données d'`audit-finale`, sans appel au modèle.

| # | Problème constaté sur audit-finale | Correction | Fichiers | Vérifié |
| --- | --- | --- | --- | --- |
| 1 | 4 correctifs « proven » cassaient l'app (hash : connexion impossible ; eval : filtre refusé ; .env : fichier toujours versionné) | « Proven » exige aussi : ligne signalée modifiée, aucune autre règle déclenchée, appelants, valeurs de formulaires, URL statiques et valeurs de template compatibles. Le correcteur reçoit ces informations et 10 lignes de contexte au lieu de 4 | `audit/contracts.py` (nouveau), `proof.py`, `agents/verifier.py`, `prompts.py`, `report.py` | Les 15 correctifs rejoués : 4 déclassés avec la bonne raison |
| 2 | Secret de session (`server.js:14`) rejeté : « snippet not found » | L'ancrage accepte la ligne masquée ; `process.env.X` n'est plus masqué | `agents/verifier.py`, `util.py` | Le finding s'ancre ligne 14 |
| 3 | IDOR signalée deux fois ; 2 findings « à confirmer » doublons | Fusion des findings IA voisins de même CWE ; doublons « à confirmer » rejetés avec l'id du confirmé | `findings.py`, `__main__.py` | 54→53 confirmés, 5→3 à confirmer |
| 4 | osv-scanner muet sans lockfile | Lockfile généré par npm dans une copie temporaire (`--package-lock-only --ignore-scripts`) | `tools_ext.py`, `findings.py`, `config.toml` (`npm_lock`) | 2→18 dépendances vulnérables, dont ejs 3.1.6 critique |
| 5 | EcoIndex calculé sur un partial (`entete.ejs`) | Pages EJS, Jinja, Twig, Handlebars, PHP assemblées avec leurs inclusions | `audit/templates.py` (nouveau), `rules/ecoindex.py`, `coverage.py`, `report.py` | 2 vraies pages, `campus.png` (3,3 Mo) pesée |
| 6 | Contraste `.details` (2,38:1) raté | Fond blanc du navigateur par défaut, confiance « medium » | `rules/cascade.py`, `rules/a11y.py` | Détecté ; site vitrine inchangé |
| 7 | Deux correctifs sur les mêmes lignes, impossibles à appliquer ensemble | `patches/proven.diff` et `patches/all.diff` combinés ; chevauchements écartés avec une note | `proof.py`, `report.py` | Les deux passent `git apply --check` |
| 8 | Ligne « express 4.17.1 » regroupant moment et son CVE | Titre générique, identifiants affichés par paquet | `references.py`, `report.py`, `html_report.py` | Ligne « Vulnerable dependency (18) » |
| 9 | Explications du correcteur coupées (« Two other things I noticed. ») | Texte gardé en entier jusqu'à 2 000 caractères ; coupe propre sinon | `util.py`, `agents/verifier.py`, `prompts.py`, `report.py` | Explications complètes affichées |
| 10 | Tous les `.diff` en CRLF sous Windows : `git apply` refusait | Écriture octet par octet ; diff en CRLF si le fichier audité l'est | `report.py`, `proof.py` | Diffs appliqués sur le clone |

Tests ajoutés : `tests/test_patch_checks.py` et `tests/test_pages_and_patches.py` (25 tests). Non vérifié : le comportement du correcteur avec son nouveau contexte, qui demande une relance avec Opus (lot H).

## Vue d'ensemble des lots

Chaque lot se traite seul, par une personne ou une IA, sur sa propre branche. Aujourd'hui, suivre la section « Objectif jury » : lots P, B (version courte), F2 et G1 avant 15h30. Après le hackathon, le lot A passe en premier : il fournit le banc de mesure dont les autres se servent pour prouver leur gain. Les lots B à G et le lot I démarrent ensuite en parallèle, et le lot H vient en dernier.

| Lot | Problème | Priorité | Statut | Fichiers principaux | Dépend de |
| --- | --- | --- | --- | --- | --- |
| P | Faux positifs sur un site propre (piscine) : valeur d'exemple, donnée de test, spécificité CSS, `maxAge` | P0, avant 15h30 | **fait** (`tests/test_precision.py`) | `audit/rules/*`, `audit/tools_ext.py` | rien |
| V | Vrais défauts jetés : second avis d'un petit modèle, exclusions par mot-clé, findings des règles jamais revus, doublons règle et modèle | P0, avant 15h30 | **fait** V1 à V4, sans relance avec un vrai modèle (`tests/test_verifier_trust.py`) | `audit/agents/verifier.py`, `config.toml` | rien |
| A | Aucune mesure du rappel ni de la précision ; fins de ligne mélangées | P2, après le hackathon (sauf `.gitignore` des rapports) | à faire | `.gitattributes`, `audit/bench.py`, `bench/` | rien |
| B | Failles Express évidentes non signalées : dossier statique, CSRF, en-têtes, fixation de session, crash asynchrone | P0 pour B1, B2, B3, B6 ; le reste P1 | **fait** sauf B7 (`tests/test_express_rules.py`) | `audit/rules/express.py` (nouveau) | A |
| C | Accessibilité : liens-boutons, composants React, contrastes déclarés seulement en CSS | P3, pas de React dans les dépôts évalués | à faire | `audit/rules/a11y.py`, `audit/rules/cascade.py`, `audit/components.py` (nouveau) | A |
| D | Findings du modèle mal placés ou mal classés, références manquantes, zones à risque de l'explorateur ignorées | P2 | à faire | `audit/agents/*`, `audit/prompts.py` | A |
| E | Dépendances signalées dans le lockfile, runtimes en fin de vie, `.gitignore` | P1 pour E2 (dépendances sur `package.json:1` dans les deux rapports évalués) ; le reste P2 | E5 **fait** ; E1 à E4 à faire | `audit/tools_ext.py`, `audit/findings.py` | A |
| F | Contrôles des correctifs limités à JS, Express et EJS ; routes appelées mais absentes ; tests du projet jamais lancés | P0 pour F2 ; le reste P2 | F2 **fait** (`tests/test_endpoints.py`) ; F1, F3, F4 hors périmètre (détection seule, voir `architecture/`) | `audit/contracts.py`, `audit/proof.py` | A |
| G | Top 10 tout en sécurité, références sans lien, langue, chiffres de la page de présentation | P0 pour G1 et « Ce qui est bien fait » ; le reste P2 | G1 et « Ce qui est bien fait » **faits** (`tests/test_priorities.py`) ; G2 à faire ; G3 à décider (langue) | `audit/report.py`, `audit/html_report.py` | A ; G4 après H |
| H | Relance complète avec Opus, qwen et sans IA, pour valider l'ensemble | remplacé aujourd'hui par les rapports finaux de 15h40 ; la comparaison complète après | après A, D, F | aucun, un rapport | A, D, F |
| I | Écoconception côté client : instance axios non reconnue, événements sans throttle, scripts tiers, config de build | P3, pas de React dans les dépôts évalués | à faire | `audit/rules/green.py` | A |

**Point de départ mesuré le 4 décembre, sans IA** (`--backend none`, même règle de correspondance que `Hackatlon/tests/evaluate.py` : même axe, même fichier, ligne à ±2) :

| Cible | Accessibilité | Sécurité | Écoconception | Total | Durée |
| --- | --- | --- | --- | --- | --- |
| `Hackatlon/tests/fixture-repo` (58 défauts) | 13/13 | 26/27 | 13/18 | 52/58 | quelques secondes |
| `Hackatlon-cible/boussole` (175 défauts) | 43/54 | 29/77 | 20/44 | 92/175 | 24 s |

Sur boussole, 11 des 48 défauts de sécurité manqués sont des dépendances bien détectées, mais placées dans le lockfile (lot E). Le chiffre réel de détection est donc plus haut que le score affiché.

**Fichiers partagés.** Plusieurs lots touchent les mêmes fichiers. Pour limiter les conflits de fusion :

- `audit/references.py` et `audit/coverage.py` (B, C, E, I) : chaque lot ajoute ses lignes à la fin de la liste concernée, sans réordonner.
- `audit/findings.py` (D, E) : E modifie seulement `key()`, `dependency_name` et `prefer_osv` ; D ajoute seulement un cas à `merge_related`.
- `audit/prompts.py` (D, F) : D modifie les prompts des auditeurs et du contre-avis ; F modifie seulement `SYSTEM_FIX` et `fix_user`.
- `audit/report.py` (E, G) : E modifie seulement l'affichage d'une ligne de dépendance ; G s'occupe du reste.
- `audit/rules/green.py` (I seul) et `audit/rules/a11y.py` (C seul).

Ordre de fusion conseillé aujourd'hui : P, V, B, F, G avant 15h30. Après le hackathon : A, puis C, I, E, D. Relancer `pytest` et le banc après chaque fusion.

## Lot A — Socle : fins de ligne, banc de mesure

**Pourquoi.** Personne ne peut dire aujourd'hui si un changement améliore Prisme ou le dégrade. La page de présentation annonce « 80/80 défauts trouvés sur notre site piégé », mais la liste de ces 80 défauts n'est ni dans le dépôt ni sur le poste d'Ulysse : ce chiffre ne peut pas être revérifié. Sans banc de mesure, chaque lot qui suit affirme son gain sans le prouver.

**Constats.**

- La copie de travail est en CRLF (`core.autocrlf=true`) et l'index en LF. Un fichier édité à la main peut mélanger les deux, comme c'est arrivé à `references.py` et `html_report.py`.
- Deux listes de défauts plantés existent déjà, au même format JSON (`id`, `axe`, `severite`, `fichier`, `motif`, `desc`). `motif` est le texte de la ligne fautive, ou `null` pour un problème qui concerne tout le fichier :
  - `Hackatlon/tests/expected.json` : 58 défauts dans `tests/fixture-repo` (Express, HTML, Python) ;
  - `Hackatlon-cible/expected.json` : 175 défauts dans `boussole/` (React et Express), détaillés dans `CORRIGE.md`.
  - Ces deux dossiers ne sont que sur le poste d'Ulysse, pas dans un dépôt.
- `Hackatlon/tests/evaluate.py` sait déjà relier un finding à un défaut : même axe, même fichier, ligne à ±2.
- `tests/fixtures/site` sert aux tests unitaires, mais sans liste de défauts attendus.

**Étapes.**

1. Copier les deux sites piégés dans `bench/fixture-repo/site/` et `bench/boussole/site/`, sans `node_modules`, avec leurs `expected.json`. Ajouter `bench/` aux exclusions de Prisme, pour qu'il ne s'audite pas lui-même, et à celles de gitleaks, car les secrets plantés sont faux.
2. Ajouter `.gitattributes` : `* text=auto eol=lf`, `*.diff -text`, `*.patch -text`, et `*.png *.jpg *.webp binary`. Normaliser une fois avec `git add --renormalize .`.
3. Créer `bench/` à la racine, avec un dossier par cible : `bench/<cible>/expected.json`, au même format que les listes existantes, et soit le site lui-même dans `site/` (sites piégés de l'étape 1), soit `bench/<cible>/source.txt` avec l'URL du dépôt et le commit (audit-finale, NodeGoat).
4. Les listes d'`audit-finale` (48 défauts requis) et d'`audit-05-piscine` (4 défauts requis, 6 pièges) sont déjà dans `bench/`, avec un prototype de score (`bench/score.py`). Les faire relire par une personne, et y ajouter les vrais défauts trouvés par Opus listés dans « Résultats des audits complets ».
5. Écrire `audit/bench.py` (`python -m audit.bench <cible> [--report reports/<nom>]`). Le script lit `findings.json` et `to_confirm`, applique la règle de correspondance d'`evaluate.py`, et affiche par axe :
   - le rappel : défauts trouvés sur défauts plantés ;
   - la liste des défauts manqués ;
   - les findings hors liste, à classer à la main en vrai problème ou faux positif ;
   - l'écart de sévérité.
6. Ajouter `--json`, qui écrit un résumé dans `bench/results/<cible>-<date>.json`, pour comparer deux versions.
7. Mesurer l'état de départ avec `--backend none` sur les 3 cibles, et le noter dans ce document.

**Fichiers.** `.gitattributes`, `audit/bench.py`, `bench/**`, `tests/test_bench.py`, README (une section « Mesurer »).

**Critères d'acceptation.**

- Après `git add --renormalize .`, aucun fichier ne mélange LF et CRLF, et `pytest` passe sous Windows comme sous Linux.
- Un clone neuf du dépôt suffit pour lancer le banc sur les deux sites piégés.
- `python -m audit.bench boussole --report reports/boussole` affiche le rappel par axe et les défauts manqués.
- Un test vérifie la correspondance : ligne ±2, motif introuvable signalé, problème `null` au niveau du fichier.
- Les chiffres de départ sans IA sont écrits dans la section « Vue d'ensemble ».

**Hors périmètre.** Améliorer les règles : c'est le travail des lots B à F. Retrouver la liste des 80 défauts : à demander à l'équipe ; si elle réapparaît, c'est simplement une 4e cible.

**Dépend de.** Rien. À faire en premier.

## Lot B — Règles Express manquantes

**Pourquoi.** Sur audit-finale, plusieurs failles classiques d'une app Express ne sont trouvées que par le modèle, ou pas du tout. L'explorateur note lui-même « pas de CSRF, pas d'en-têtes de sécurité », mais aucun finding ne suit. Sans IA, ou avec qwen, ces failles disparaissent du rapport. Des règles déterministes les trouveraient en quelques millisecondes et avec une confiance haute.

**Constats sur audit-finale** (clone : `git clone https://github.com/RoxaneGall/audit-finale`).

| # | Faille | Ligne | Trouvée aujourd'hui par |
| --- | --- | --- | --- |
| B1 | `app.use(express.static(__dirname))` sert la racine du projet, donc `.env` et le code serveur | `server.js:12` | le modèle seul |
| B2 | Secret de session avec une valeur par défaut écrite dans le code : `process.env.SESSION_SECRET \|\| "covoit-beaulieu-2024"` | `server.js:14` | le modèle seul (depuis le point 2 du « Déjà fait ») |
| B3 | Formulaires POST sans jeton CSRF (connexion, commentaire, profil), cookie sans `sameSite` | `views/index.ejs:36`, `views/trajet.ejs:26`, `server.js:13-18` | personne |
| B4 | Aucun en-tête de sécurité : pas de `helmet`, ni CSP, ni `X-Content-Type-Options` | `server.js` | personne |
| B5 | Pas de `req.session.regenerate` à la connexion (fixation de session) | `routes/compte.js:16` | personne |
| B6 | Jeton de réinitialisation tiré avec `Math.random()` | `routes/compte.js:22` | le modèle, mais rangé sous `sec.weak-hash`, une règle qui ne correspond pas |
| B7 | Callback `async` passé à `db.all` sans `try/catch` : si le géocodage échoue, la promesse rejetée n'est pas gérée et Node s'arrête | `routes/trajets.js:19-28` | personne (le modèle a exclu « déni de service ») |
| B8 | Pas de limite de tentatives sur `POST /compte/connexion` | `routes/compte.js:11` | personne |
| B9 | Requête SQL concaténée sur deux lignes : `"SELECT ... " +` puis `"WHERE t.depart LIKE '%" + ville + "%'"` | `routes/trajets.js:17-18` | le modèle seul : Opus la trouve ; qwen aussi, mais son second avis la rejette ; sans IA, personne |

Déjà couverts, à ne pas refaire : `sec.cookie` (`httpOnly: false` et `secure: false`), `sec.sqli`, `sec.eval`, `sec.weak-hash` (SHA-1), `sec.xss`.

**Approche.** Créer `audit/rules/express.py`, appelé depuis `security.run` comme `server.run`. Ces règles ne s'appliquent qu'aux projets dont `package.json` déclare `express`. Elles lisent le code avec des regex sur les fichiers JS, sans analyse syntaxique.

- `sec.static-root` (B1) : `express.static(` avec `__dirname`, `"."`, `"./"` ou `process.cwd()` seul. Sévérité critique si un `.env` ou un fichier `*.db`/`*.sqlite` se trouve dans ce dossier.
- `sec.secret-fallback` (B2) : `process.env.X || "littéral"` (ou `??`) quand X ou la clé contient secret, key, token ou password. Le littéral est masqué dans le snippet. Bien vérifier que `anchor()` accepte le snippet masqué.
- `sec.csrf` (B3) : le projet a au moins un formulaire `method="post"` dans les templates ou une route `router.post`, n'utilise ni `csurf`, ni `csrf-csrf`, ni `lusca`, ni `csrfToken`, et ne déclare pas `sameSite: "strict"` ou `"lax"`. Un seul finding, sur le premier formulaire POST, avec la liste des autres dans `detail`.
- `sec.headers` (B4) : `express()` est appelé, mais ni `helmet` ni un `res.setHeader("Content-Security-Policy"` n'apparaissent. Le finding porte sur la ligne `const app = express()`.
- `sec.session-fixation` (B5) : dans une route qui écrit `req.session.<x> =` après une requête contenant `password`, `mdp` ou `mot_de_passe`, aucun `regenerate(` dans la même fonction. Confiance « medium ».
- `sec.weak-random` (B6) : `Math.random()` sur une ligne ou dans une fonction où apparaît token, jeton, reset, otp, code ou secret.
- `sec.async-callback` (B7) : `async function` ou `async (` passé en argument à une fonction à callback (`db.all`, `db.get`, `fs.readFile`, `app.get`/`router.get` en Express 4), dont le corps contient `await` sans `try`. Ranger le finding dans l'axe sécurité, avec un `detail` qui parle de disponibilité.
- `sec.rate-limit` (B8) : une route POST dont le chemin contient login, connexion, signin, auth ou password, sans `express-rate-limit`, `rate-limiter-flexible` ni `slowDown` dans le projet. Confiance « medium ».
- `sec.sqli` sur plusieurs lignes (B9) : avant d'appliquer les regex SQL de `audit/rules/security.py:38-41`, joindre en une seule ligne logique une ligne qui finit par `+` (ou par `"` suivi d'une ligne qui commence par `+`) et la suivante, sur 4 lignes au plus. Le finding garde le numéro de la première ligne de la requête. Garder la vérification de donnée non fiable (`tainted`, `security.py:152`) : ici, `ville` vient de `req.query`. C'est le plus urgent du lot : sans lui, une injection critique disparaît du rapport dès qu'Opus n'est pas là.

Pour chaque règle :

- l'enregistrer dans `audit/references.py` avec la CWE et l'OWASP 2025 ;
- ajouter une ligne dans la matrice de couverture ;
- écrire un test positif sur une mini-app dans `tmp_path` ;
- écrire un test négatif sur la même app corrigée, qui ne doit rien signaler.

**Fichiers.** `audit/rules/express.py` (nouveau), `audit/rules/security.py` (un appel), `audit/references.py`, `audit/coverage.py`, `tests/test_express_rules.py`.

**Critères d'acceptation.**

- Avec `--backend none` sur audit-finale, B1 à B8 apparaissent, chacun à la bonne ligne.
- Sur `tests/fixtures/clean` et sur la version corrigée de chaque mini-app, aucune de ces règles ne se déclenche.
- Le banc (lot A) montre un rappel sécurité en hausse sans IA, et aucun nouveau faux positif sur `boussole`, `fixture-repo` et NodeGoat.
- Les correctifs proposés pour B1 et B2 passent par `contracts.check` : déplacer les fichiers statiques vers `public/` doit faire remonter les URL qui cassent.

**Hors périmètre.** Les autres frameworks : Koa, Fastify et Flask peuvent faire l'objet d'un lot B2 plus tard. L'analyse de flux de données.

**Dépend de.** A, pour le banc.

## Lot C — Accessibilité : liens-boutons, React, contrastes en CSS seul

**Pourquoi.** Les règles d'accessibilité marchent bien sur du HTML et des templates serveur : 13/13 sur `fixture-repo` sans IA. Elles décrochent sur une app React, avec 43/54 sur `boussole`. Elles lisent chaque composant `.jsx` isolément, et le contraste n'est calculé que pour les éléments présents dans une page HTML assemblée. Les composants React n'en font pas partie.

**Constats** (mesurés le 4 décembre avec `--backend none` ; les identifiants viennent de `Hackatlon-cible/CORRIGE.md`).

| # | Défaut manqué | Où | Cause |
| --- | --- | --- | --- |
| C1 | `<a href="#" class="bouton" onclick="reserver(...); return false;">Réserver</a>` : un lien qui agit comme un bouton | audit-finale `views/trajet.ejs:14` | aucune règle « lien sans destination » |
| C2 | Contrastes déclarés seulement en CSS : `--muted #b9b3a9`, `--soft #a8a196`, liens `#8f897f`, pied de page `#5f6a6e` sur `#232b2e`, placeholder `#d4cec4` | boussole `client/src/styles.css:5, 6, 107, 134, 673` (A48, A49, A52, A53, A54) | `a11y.contrast` part des éléments d'une page HTML ; en React, les classes sont dans le JSX et non dans le HTML |
| C3 | Sauts de titres entre composants : h1 dans `Hero`, puis h3 dans `Home` ; h3 → h5 dans `PostCard` ; h6 dans `Footer` | `Home.jsx:36`, `PostCard.jsx:14`, `Footer.jsx:35` (A11, A14, A29) | `a11y.heading-order` ne compare que les titres d'un même fichier |
| C4 | Carrousel qui défile seul (`setInterval` qui change l'index, toutes les 3 s) sans bouton pause | `Gallery.jsx:7` (A20) | `a11y.autoplay` ne vise que les attributs `autoplay` de `<video>` et `<audio>` |
| C5 | Texte translucide sur une image de fond, et erreur signalée par la couleur seule | `styles.css:269`, `Newsletter.jsx:34` (A10, A25) | impossible à trancher par une règle : c'est au modèle de le voir (lot D) |

**Approche.**

- **C1** : nouvelle règle `a11y.link-button`. Elle signale un `<a>` dont le `href` vaut `#`, `#!`, `javascript:...` ou est absent, et qui porte un `onclick` ou `onClick`. La correction : un `<button type="button">`. Attention à ne pas doubler `a11y.keyboard` sur le même élément : une seule règle par élément.
- **C2** : contraste en dernier recours, pour une feuille de style qu'aucune page ne relie à un élément (cas typique : un projet React ou Vue).
  - Pour chaque règle CSS qui déclare `color`, calculer le contraste avec le fond, pris dans cet ordre : le fond déclaré dans la même règle ; sinon celui du sélecteur parent le plus proche dans la même feuille (`.footer .footer-text` → `.footer`) ; sinon le fond de `body` ou `:root` ; sinon du blanc.
  - Pour une variable, signaler la ligne qui la définit (`--muted`) quand elle sert de `color` quelque part. Ne compter qu'un seul finding par variable, avec la liste des usages dans `detail`.
  - Pour `::placeholder`, appliquer le seuil de 4,5:1.
  - Confiance « medium », avec une note qui dit que le fond est déduit.
  - Réutiliser `cascade.py` : sa résolution des `var()` existe déjà.
- **C3** : un arbre de composants, sur le modèle de `templates.py`. Résoudre les `import X from './X'` et les balises `<X ...>` d'un composant, puis dérouler les titres dans l'ordre du rendu, depuis les composants de page (`pages/`, `routes/`, ou ceux référencés dans le routeur). Signaler le saut à la ligne du titre fautif. S'il n'y a pas d'arbre exploitable, garder le comportement actuel, fichier par fichier.
- **C4** : étendre `a11y.autoplay` à un `setInterval` dont le callback appelle un setter d'état (`setIndex`, `setSlide`, `setCurrent`...), dans un fichier qui ne contient ni `pause`, ni `stop`, ni `clearInterval` déclenché par un clic.
- **C5** : ne pas l'écrire en règle. Ajouter une question fermée dans le prompt de l'auditeur accessibilité (voir lot D).

**Fichiers.** `audit/rules/a11y.py`, `audit/rules/cascade.py`, `audit/components.py` (nouveau, pour C3), `audit/references.py`, `audit/coverage.py`, `tests/test_a11y_react.py`.

**Critères d'acceptation.**

- Sur audit-finale, C1 est signalé à `views/trajet.ejs:14`.
- Sur boussole sans IA, A11, A14, A20, A29, A48, A49, A52, A53 et A54 sont trouvés : le rappel accessibilité passe de 43/54 à 52/54 ou plus.
- Sur `tests/fixtures/clean` et sur le site vitrine, aucun nouveau finding.
- Sur un projet Tailwind ou Bootstrap, le contraste de dernier recours ne se déclenche pas quand le fond vient d'une classe de framework : réutiliser `_FRAMEWORK_BG`.

**Hors périmètre.** Vue et Svelte (même principe, à faire plus tard). Le contraste sur une image de fond.

**Dépend de.** A, pour le banc.

## Lot D — Findings du modèle : bien placés, bien classés, guidés par l'explorateur

**Pourquoi.** Sur audit-finale avec Opus, 20 des 54 findings retenus viennent du modèle, et la plupart sont justes. Les erreurs restantes ont des causes précises. Le modèle ne voit que 150 lignes à la fois : il signale une faille là où il voit la donnée, pas là où elle est exécutée. Il choisit librement l'identifiant de règle. Le vérificateur, lui, ne regarde pas le CSS. Enfin, l'explorateur produit une liste de zones à risque que personne ne lit.

**Constats** (`reports/audit-finale/findings.json`).

| # | Constat | Exemple | Cause |
| --- | --- | --- | --- |
| D1 | Faille signalée côté donnée, pas côté exécution, et mal classée | « Raw SQL fragments sent as filter parameter », CWE-89, sur `views/index.ejs:12` (`<option value="trajet.prix <= 3">`). Le vrai problème est l'`eval` de `routes/trajets.js:23` (CWE-95), déjà signalé par `sec.eval` | le morceau EJS ne montre pas où le paramètre `filtre` est lu |
| D1b | Faille rangée dans le mauvais fichier (audits du 4 décembre, 14h) | IDOR sur `db.js:10` (le schéma de la table) au lieu de `routes/compte.js:29` ; « commentaire sans authentification » sur `routes/compte.js:27` au lieu de `routes/trajets.js:44`. Le second avis d'Opus a rejeté ces deux emplacements, à raison | le prompt ne demande pas la ligne où la faille s'exécute ; même correctif que D1 : rattacher le finding à la route qui exécute le code |
| D2 | Faux problème qui part en « à confirmer » | « Decorative background map focusable », `entete.ejs:20`, alors que `.carte-fond { display: none }` (`public/css/style.css:22`) | le vérificateur ne lit que le fichier du finding |
| D3 | Identifiant de règle inadapté | jeton `Math.random()` rangé sous `sec.weak-hash` (`compte.js:22`) | le modèle peut réutiliser n'importe quel identifiant existant |
| D4 | Findings sans référence | « Same page title on every page » (`a11y.llm`) et « Session saved again on each 2-second poll » (`green.llm`) : aucun critère RGAA ni RGESN | `references.py` n'a rien pour les règles génériques `*.llm` |
| D5 | Zones à risque ignorées | `explorer.py:88` produit `risk_areas` ; aucun autre fichier ne le lit | jamais branché |
| D6 | Questions absentes de la checklist | contraste sur image de fond, erreur signalée par la couleur seule (boussole A10, A25, voir lot C) | absentes de `CHECKLISTS` |

**Approche.**

- **D1, l'exécution plutôt que la donnée.**
  - Quand un morceau de template envoie un paramètre (`name=`, `value=`, query string), ajouter au contexte de l'auditeur les lignes serveur qui lisent ce paramètre. `contracts.senders` et `contracts.params` savent déjà relier un formulaire à une route.
  - Dans `merge_related`, rattacher un finding du modèle à un finding de règle quand il mentionne le même paramètre que la ligne de la règle (ici `filtre`). Le finding le plus précis est gardé et l'autre devient une occurrence.
- **D2, le CSS au vérificateur.** Pour un finding d'accessibilité sur un élément qui porte une classe ou un id, passer au contre-avis les déclarations CSS de ce sélecteur, prises dans la cascade de `cascade.py`. Si l'élément est en `display: none` ou `visibility: hidden` sans media query, rejeter le finding avec cette raison, sans appel au modèle.
- **D3, des règles imposées.** Donner au modèle une liste fermée d'identifiants pour l'axe en cours, avec une ligne de description chacun, plus `*.llm` pour « autre ». Dans `auditor.py`, si l'identifiant renvoyé n'est pas dans la liste, le remplacer par `<axe>.llm` et le noter. Le lot B ajoute `sec.weak-random` à cette liste.
- **D4, des références pour « autre ».** Demander au modèle un champ `ref`, choisi dans une liste fermée : critères RGAA et WCAG pour l'accessibilité, CWE pour la sécurité, critères RGESN pour l'écoconception. Garder le champ seulement s'il existe dans `references.py`, sans jamais l'inventer.
- **D5, brancher les zones à risque.** Dans `plan_tasks`, faire passer en premier les morceaux qui contiennent un fichier ou une fonction cités dans `risk_areas`. Ajouter au prompt de l'auditeur une ligne « The explorer flagged: ... », marquée comme donnée et non comme instruction, comme dans `fix_user`.
- **D6, compléter la checklist.** Ajouter deux questions fermées à `CHECKLISTS["accessibility"]`, et une route dans le routeur pour qu'elles ne soient posées que sur du CSS avec `background-image`, ou sur du code de formulaire.

**Fichiers.** `audit/agents/auditor.py`, `audit/agents/verifier.py` (seulement le contre-avis, pas le correcteur), `audit/agents/explorer.py`, `audit/prompts.py` (seulement les prompts des auditeurs et du contre-avis), `audit/findings.py` (le rattachement D1 dans `merge_related`, à coordonner avec le lot E), `tests/test_review.py`.

**Critères d'acceptation.**

- Tests hors ligne avec un faux modèle (voir `tests/test_llm.py`) :
  - un identifiant inconnu devient `<axe>.llm` ;
  - un `ref` inconnu est jeté ;
  - un élément en `display: none` est rejeté sans appel au modèle ;
  - le finding D1 est rattaché à `sec.eval`.
- Le prompt de l'auditeur contient les zones à risque quand l'explorateur en donne.
- Une relance avec Opus sur audit-finale (lot H) : D1 et D2 n'apparaissent plus en « à confirmer », et chaque finding du modèle a au moins une référence ou une note « aucune référence ».

**Hors périmètre.** Changer de modèle ou de fournisseur. Augmenter le nombre de morceaux lus.

**Dépend de.** A. Le lot B fournit des identifiants de règle en plus, mais D peut démarrer sans lui.

## Lot E — Dépendances et fichiers du projet

**Pourquoi.** osv-scanner trouve bien les paquets vulnérables, mais Prisme les signale à un endroit où le développeur ne peut pas agir. Sur boussole, les 11 défauts de dépendances plantés (S16 à S26) sont tous détectés, mais sur une ligne de `package-lock.json` (par exemple `server/package-lock.json:979` pour express 4.16.0) au lieu de la ligne de `package.json` qui déclare le paquet. Le banc les compte donc comme manqués, et le lecteur doit lui-même remonter à la déclaration.

**Constats.**

| # | Constat | Où | Cause |
| --- | --- | --- | --- |
| E1 | Dépendance directe signalée dans le lockfile | boussole : 31 findings osv sur `*/package-lock.json`, 0 sur `package.json` (S16 à S26 manqués) | `_osv_findings` prend la ligne du lockfile |
| E2 | Dépendances transitives empilées sur `package.json:1` | audit-finale : 13 findings sur la ligne 1, lockfile généré (point 4 du « Déjà fait ») | choix provisoire du point 4 |
| E3 | Deux versions d'un même paquet fusionnées en une seule ligne | `findings.key()` regroupe les dépendances par nom de paquet | choix du point 8 |
| E4 | Runtime en fin de vie non signalé | boussole `server/Dockerfile:1`, `FROM node:14` (S27) | aucune règle |
| E5 | `.env` versionné alors que `.gitignore` ne l'exclut pas | boussole et fixture-repo, défaut S02 attendu sur `.gitignore` | `sec.secret-file` signale `.env:1`, mais rien sur `.gitignore` |

**Approche.**

- **E1.** Quand le paquet vulnérable est une dépendance directe, placer le finding sur la ligne du `package.json` voisin qui le déclare (`"express": "4.16.0"`). La ligne du lockfile reste dans `detail`. `_npm_tree` sait déjà lire l'arbre. Faire de même pour `requirements.txt`, `pyproject.toml` et `composer.json` quand c'est possible.
- **E2.** Pour une dépendance transitive, placer le finding sur la ligne de la dépendance directe qui l'amène (« brought in by send → express »), et non plus sur la ligne 1. Si plusieurs parents l'amènent, choisir le premier dans l'ordre du fichier et lister les autres.
- **E3.** Garder le regroupement par paquet, mais afficher toutes les versions trouvées et leurs identifiants (`moment 2.18.1 (client), 2.19.1 (server)`). Ne fusionner que dans un même manifeste. Le rapport affiche une ligne par paquet. Ce lot ne modifie que cette ligne dans `report.py` : le reste revient au lot G.
- **E4.** Nouvelle règle `sec.eol-runtime`. Elle lit `FROM node:<n>`, `python:<n>`, `php:<n>`, `.nvmrc`, `engines.node` et `python_requires`, puis les compare à une table de dates de fin de vie embarquée, sans réseau. La table est datée dans le code, et une note dans le rapport donne sa date.
- **E5.** Quand `sec.secret-file` détecte un `.env` versionné et que `.gitignore` n'a aucun motif qui le couvre (`.env`, `*.env`, `.env*`), ajouter une occurrence sur `.gitignore:1`, ou créer le finding sur `.gitignore` s'il n'existe pas. La correction proposée a deux parties : ajouter la ligne, et exécuter `git rm --cached .env`.

**Fichiers.** `audit/tools_ext.py`, `audit/findings.py` (seulement `key()`, `dependency_name` et `prefer_osv`), `audit/rules/known_vulns.py` (la table de fin de vie peut y vivre), `audit/rules/security.py` (E5), `audit/report.py` (seulement la ligne d'une dépendance), `tests/test_known_vulns.py`.

**Critères d'acceptation.**

- Sur boussole sans IA, S16 à S27 sont trouvés, chacun sur la ligne de son `package.json` ou de son `Dockerfile`.
- Sur audit-finale, plus aucun finding de dépendance sur `package.json:1`.
- S02 est trouvé sur les deux sites.
- Un test hors ligne couvre chaque cas avec une sortie osv enregistrée dans `tests/fixtures` : il n'appelle ni le réseau ni osv.

**Hors périmètre.** Résoudre les versions Python sans lockfile (pip-compile) : à évaluer plus tard. Les mises à jour automatiques.

**Dépend de.** A.

## Lot F — Correctifs plus sûrs : au-delà de JS, Express et EJS

**Pourquoi.** Depuis le point 1 du « Déjà fait », un correctif n'est « prouvé » que si `contracts.check` ne trouve rien d'autre de cassé. Mais ces contrôles ne lisent que des fichiers JS, des routes Express et des templates EJS. Sur un projet Python, PHP, React ou Jinja, un correctif qui casse l'appli peut encore passer pour « prouvé ». Par ailleurs, Prisme ne lance jamais les tests du projet audité, et ne voit pas un appel client vers une route qui n'existe pas.

**Constats.**

| # | Constat | Où |
| --- | --- | --- |
| F1 | Contrôles limités à JS, Express et EJS : `contracts.definitions`, `calls`, `senders`, `static_mounts` et `render_values` reposent sur des regex JS et EJS | `audit/contracts.py` |
| F2 | Aucune correspondance entre les URL appelées par le client et les routes du serveur. Exemple : `fetch("/api/reserver/" + id, { method: "POST" })` alors qu'aucune route `/api/reserver` n'existe. Le bouton Réserver est cassé avant tout correctif, et un correctif qui renommerait une route passerait aussi | audit-finale `public/js/carte.js:18` ; routes dans `routes/trajets.js:15, 33, 44, 51` et `routes/compte.js:11, 21, 27` |
| F3 | Les tests du projet audité ne sont jamais lancés, même quand ils existent | `audit/proof.py` |
| F4 | Le comportement du correcteur avec son nouveau contexte (`KEEP WORKING`, appelants, définitions) n'a jamais été testé avec un vrai modèle | voir lot H |

**Approche.**

- **F1, plus de langages.** Introduire une petite table par langage dans `contracts.py` (définition de fonction, appel, lecture d'un paramètre de requête, rendu de template, dossier statique), puis l'appliquer à :
  - Python avec Flask et Django : `def`, `request.form[...]`, `request.args.get`, `render_template("x.html", a=...)`, `static_folder` ;
  - PHP : `function`, `$_POST[...]`, `include` ;
  - Jinja et Twig : `{{ var }}` ;
  - React : props d'un composant et appels `fetch` ou axios. Garder les fonctions actuelles comme cas « js » de la table, et ne pas tout réécrire.
- **F2, routes et appels.**
  - Construire la carte des routes du serveur (`app.get/post`, `router.*` avec leur préfixe `app.use("/compte", ...)`, et `@app.route` en Flask), puis la liste des appels du client (`fetch`, axios, `action=` des formulaires, `href` vers `/api`).
  - Pour un correctif : si une route encore appelée disparaît, ou si une route appelée change de méthode, l'ajouter à `patch_checks`.
  - Hors correctif : un appel vers une route absente devient un finding « à confirmer » (« the page calls an endpoint the server does not declare »), sur la ligne de l'appel.
- **F3, tests du projet en option.**
  - Option `--run-tests`, désactivée par défaut. Lancer les tests du projet audité revient à exécuter son code, qui n'est pas de confiance.
  - Avec l'option, lancer `npm test` ou `pytest` sur la copie de base puis sur la copie corrigée, dans un conteneur Docker sans réseau quand Docker est disponible, sinon refuser avec un message.
  - Un test qui passait avant et échoue après s'ajoute à `patch_checks`. Prévoir un temps limité et un rapport qui dit si les tests ont tourné.
- **F4.** Pas de code ici : c'est le lot H qui relance avec Opus et lit les correctifs produits.

**Fichiers.** `audit/contracts.py`, `audit/proof.py`, `audit/__main__.py` (l'option `--run-tests`), `audit/prompts.py` (seulement `SYSTEM_FIX` et `fix_user`, si le contexte des routes y entre), `config.toml`, `tests/test_patch_checks.py`.

**Critères d'acceptation.**

- Les 15 tests actuels de `tests/test_patch_checks.py` passent toujours.
- Nouveaux tests :
  - un correctif Flask qui renomme un paramètre lu par `request.form` est déclassé ;
  - un correctif qui supprime une route encore appelée par un `fetch` est déclassé ;
  - sur audit-finale, `carte.js:18` sort en « à confirmer ».
- Sans `--run-tests`, aucun code du projet audité n'est exécuté : le vérifier par un test.
- Rejouer les 15 correctifs du rapport Opus d'audit-finale avec `proof.prove` sur les findings de `findings.json` donne au moins les mêmes déclassements qu'aujourd'hui : 6 prouvés, avec un déclassement pour le hash, `eval` et `.env`.

**Hors périmètre.** L'analyse de types. Le lancement de l'appli pour la tester dans un navigateur.

**Dépend de.** A.

## Lot G — Rapport et page de présentation

**Pourquoi.** Le rapport est complet, mais il ne met pas les trois axes en avant de la même façon : son Top 10 ne contient que de la sécurité. Il est rédigé en anglais, alors que la page de présentation, les déclarations RGAA et RGESN et le public visé sont français. Enfin, la page « Prisme, expliqué en 5 minutes » annonce des chiffres qui ne sont plus à jour.

**Constats.**

| # | Constat | Où |
| --- | --- | --- |
| G1 | Top 10 entièrement en sécurité : 10 critiques sur 10 (`.env`, hash, session, jeton, IDOR, SQL, `eval`, dossier statique, téléphones). L'accessibilité et l'écoconception n'arrivent qu'en bas du rapport | `reports/audit-finale/REPORT.md:26-37` |
| G2 | Les références (`RGAA 7.3`, `CWE-89`, `RGESN 4.4`) sont du texte brut, sans lien vers le critère | `REPORT.md` (77 occurrences de RGAA ou CWE) et `AUDIT.html` |
| G3 | Rapport en anglais, page de présentation en français. **C'est une décision à prendre** par l'équipe, pas un bug | `audit/report.py`, `audit/html_report.py`, `audit/references.py` |
| G4 | Chiffres périmés ou impossibles à revérifier sur la page de présentation (voir le tableau suivant) | page « Prisme, expliqué en 5 minutes » |

**Ce que dit la page de présentation, et ce qu'on mesure le 4 décembre.**

| La page dit | Mesuré le 4 décembre | À faire |
| --- | --- | --- |
| « 80/80 défauts trouvés sur notre site piégé », « 76/80 sans aucune IA, en 12 secondes » | La liste des 80 défauts est introuvable. Sans IA : 52/58 sur `fixture-repo` en quelques secondes, 92/175 sur `boussole` en 24 s | Remplacer par les chiffres du banc (lot A), avec le nom de chaque site |
| « 44 tests automatiques » | 69 tests, tous au vert | Mettre à jour |
| « prouvé seulement si le problème a disparu » | Prouvé seulement si le problème a disparu **et** si rien d'autre ne casse : appelants, formulaires, URL, template | Mettre à jour la phrase de l'étape 7 |
| « Les règles lisent HTML, CSS, JS/TS et Python » | En React, les composants sont lus un par un (lot C) | Ajouter la nuance, ou attendre le lot C |
| « qwen3.5:4b : 78/80 », « Claude Opus : 80/80 · 8 min » | Pas remesuré sur les nouvelles cibles | À remesurer dans le lot H |

**Approche.**

- **G1, un Top 10 par axe.** Garder un Top 10 global, mais réserver au moins 2 places à chaque axe qui a des findings majeurs ou critiques. Ajouter juste en dessous un « Top 3 » par axe, avec le même format. Appliquer la même logique dans `AUDIT.html`. Dans ce Top 10, une dépendance transitive (le mot « transitive » dans `detail`, voir `tools_ext.py:302`) passe après les failles du code de même sévérité, et une seule ligne regroupe toutes les dépendances : « N vulnerable dependencies, worst: ejs 3.1.6 (RCE) ». Ce sont `form-data` et `tar`, transitives, qui occupaient les places 3 et 4 du Top 10 d'audit-finale avec Opus, devant la XSS stockée et l'IDOR.
- **G2, des liens vers les critères.** Dans `references.py`, une fonction `url(ref)` qui donne :
  - pour `RGAA x.y`, le lien vers le critère sur accessibilite.numerique.gouv.fr ;
  - pour `WCAG`, vers w3.org/WAI/WCAG22/Understanding ;
  - pour `CWE-n`, vers cwe.mitre.org ;
  - pour `RGESN`, vers le référentiel publié par l'Arcep. Pas d'appel réseau : seulement des modèles d'URL. Les rapports rendent ces références sous forme de liens.
- **G3, la langue.** Ne rien coder avant la décision de l'équipe. Si le rapport passe en français, ajouter une option `--lang fr|en` et un dictionnaire de libellés. Les titres des règles sont dans `references.py`. Le texte des findings du modèle reste dans la langue du modèle, sauf si on le demande dans le prompt (lot D).
- **G4, la page de présentation.** Une fois le lot A et le lot H terminés, mettre à jour la page avec les chiffres du banc, la date de la mesure et le commit de Prisme utilisé.

**Fichiers.** `audit/report.py` (sauf la ligne d'une dépendance, qui revient au lot E), `audit/html_report.py`, `audit/references.py` (seulement `url()`), `tests/test_report.py`, la page de présentation.

**Critères d'acceptation.**

- Sur audit-finale, le Top 10 contient au moins 2 findings d'accessibilité et 2 d'écoconception.
- Chaque référence connue est un lien dans `REPORT.md` et `AUDIT.html`.
- `AUDIT.html` passe toujours ses propres contrôles d'accessibilité (test existant).
- La page de présentation ne cite plus que des chiffres reproductibles avec `python -m audit.bench`.

**Hors périmètre.** Changer l'ordre des sections du rapport. Le format SARIF.

**Dépend de.** A ; G4 dépend aussi de H.

## Lot H — Validation complète avec Opus

**Pourquoi.** Tout ce qui est dans « Déjà fait » a été vérifié sans appel au modèle : correctifs rejoués, règles relancées. Mais la partie la plus importante du point 1 n'a jamais tourné avec un vrai modèle. Il s'agit du nouveau contexte donné au correcteur : 10 lignes autour, les appelants, les définitions, et la consigne `KEEP WORKING`. On ne sait donc pas si le correcteur met maintenant à jour les appelants, ni combien de correctifs restent « prouvés » après une vraie relance.

**Étapes.**

1. Partir de `main` après la fusion de A, D et F, et si possible de B, C et E.
2. Lancer avec Opus sur les trois cibles du banc :
   - `python -m audit <cible> --backend claude` sur audit-finale, `boussole` et `fixture-repo` ;
   - le dernier passage sur audit-finale a pris environ 13 minutes et 88 appels ; prévoir l'équivalent par cible ;
   - l'heure limite `--deadline` protège la fin du créneau.
3. Relancer les trois mêmes cibles avec `--backend ollama` (qwen3.5:4b) et avec `--backend none`, pour remplir le tableau de comparaison.
4. Passer `python -m audit.bench` sur chaque rapport, et noter le rappel par axe et le nombre de findings hors liste.
5. Lire un à un les correctifs d'audit-finale. Pour chacun, noter :
   - s'il tient compte des appelants (hash, `eval`, `.env`, alt) ;
   - son statut, « proven » ou la raison du déclassement ;
   - si `patches/all.diff` s'applique avec `git apply --check` sur un clone propre.
6. Écrire les résultats dans une sous-section de ce lot, et mettre à jour le tableau de la page de présentation (lot G4).

**Questions auxquelles le lot doit répondre.**

- Le correcteur met-il à jour l'appelant quand il change une signature ? Exemple : `hacher()` dans `routes/compte.js`, qui sert aussi à la connexion.
- Combien de correctifs sont prouvés, et combien sont déclassés à tort ? Un faux déclassement doit devenir un ticket pour le lot F.
- Les findings D1 et D2 (lot D) ont-ils disparu des « à confirmer » ?
- Quel est l'écart de rappel entre Opus, qwen et le mode sans IA, sur chaque axe ?

**Fichiers.** Aucun fichier de code. Le livrable est un rapport dans `bench/results/`, plus une sous-section de ce document.

**Critères d'acceptation.**

- Un tableau avec une ligne par cible et par moteur : rappel par axe, findings hors liste, durée, appels, Wh.
- Une liste des correctifs d'audit-finale avec leur verdict humain (bon, à revoir, faux).
- Un ticket par problème nouveau, rangé dans le lot concerné.

**Dépend de.** A, D, F (et B, C, E pour des chiffres complets).

## Lot I — Écoconception côté client : appels réseau, événements, scripts tiers

**Pourquoi.** Sans IA, l'écoconception est l'axe le plus faible sur `boussole` : 20 défauts trouvés sur 44. La plupart des défauts manqués sont des motifs simples dans le JavaScript client, que des règles peuvent trouver. Une seule cause en masque plusieurs : `NET_CALL` (dans `audit/rules/green.py:44`) ne reconnaît que `fetch`, `axios(...)`, `$.ajax`, etc. Les appels passent ici par une instance `api` créée avec `axios.create` (`client/src/api.js:4`), puis importée partout. Du coup, le polling et les requêtes dans des boucles ne sont pas vus.

**Constats** (identifiants de `Hackatlon-cible/CORRIGE.md` et de `Hackatlon/tests/expected.json`).

| # | Défauts manqués | Cause |
| --- | --- | --- |
| I1 | Polling toutes les 5 s (`Sidebar.jsx:18`, G28), toutes les 3 s (`CommentSection.jsx:12`, G35) et toutes les 10 s (`Home.jsx:20`, G29) | appels faits avec `api.get(...)`, une instance d'axios inconnue de `NET_CALL` ; seuil strict `< 10000` ms |
| I2 | Une requête à chaque scroll, `getBoundingClientRect` à chaque scroll, un événement à chaque mouvement de souris (`utils/analytics.js:8, 14, 21`, G25 à G27), recherche sans debounce (`Search.jsx:19`, G36) | aucune règle sur les gestionnaires `scroll`, `mousemove`, `resize` ou `onChange` |
| I3 | Font Awesome complet, animate.css, jQuery chargé deux fois, GSAP inutilisé, Hotjar et Meta Pixel (`client/index.html:12-45`, G12 à G18) | `green.analytics` produit un seul finding « 2 outils », à la ligne 19 ; aucune règle par script tiers, ni pour une bibliothèque jamais utilisée |
| I4 | Bundle non minifié (`vite.config.js:17`, G24) ; sourcemaps publiées (`vite.config.js:16`, S67, sécurité) | aucune règle sur la config de build |
| I5 | Images de liste sans `loading="lazy"` dans du JSX (`Home.jsx:27`, `PostCard.jsx:10`, `Footer.jsx:11` : G32, G37, G38) ; `fixture-repo` `public/index.html:16` (G08) | `green.lazy` ne regarde ni les `.map()` en JSX, ni toutes les images d'une page |
| I6 | Police `.ttf` sans `woff2` (`fixture-repo` `public/fonts/brand.ttf`, G03) | aucune règle sur le format des polices |
| I7 | Appel à une API externe à chaque requête, sans cache (`server/routes/misc.js:15`, G42) ; même requête répétée et DOM modifié dans une boucle (`fixture-repo` `public/js/app.js:24, 30`, G12 et G13) | à confirmer règle par règle ; peut-être trop fin pour une règle |

**Approche.**

- **I1.** Calculer, une fois par projet, les noms qui font des appels réseau :
  - les variables affectées par `axios.create(...)`, `ky.create`, `new HttpClient` ;
  - les modules qui les exportent, puis les noms importés depuis ces modules. Construire `NET_CALL` à partir de cette liste plus la liste fixe actuelle. Passer le seuil de polling à `<= 10000` ms, et monter la sévérité quand un `setInterval` placé dans un `useEffect` n'a pas de `clearInterval` (G28).
- **I2.** Nouvelle règle `green.event-flood` : `addEventListener("scroll" | "mousemove" | "resize" | "input")`, `onScroll` ou `onMouseMove`, dont le gestionnaire fait un appel réseau ou lit la mise en page (`getBoundingClientRect`, `offsetTop`, `scrollHeight`), sans `throttle`, `debounce` ni `requestAnimationFrame`. Faire de même pour `onChange` avec un appel réseau sans debounce.
- **I3.** Un finding par script ou feuille de style tiers. Pour une bibliothèque CDN connue (gsap, jquery, animate.css, font-awesome), vérifier qu'au moins un usage existe dans les sources (`gsap.`, `$(`, des classes `animate__`, `fa-`) ; sinon, signaler « chargée mais jamais utilisée ». Signaler aussi un même paquet présent à la fois par CDN et dans `package.json`.
- **I4.** Lire `vite.config.*`, `webpack.config.*` et `next.config.*` : `minify: false`, `sourcemap: true` en production, `mode: "development"`.
- **I5.** Étendre `green.lazy` aux `<img>` du JSX placés dans un `.map(` ou dans un composant de liste, et à toutes les images d'une page sauf la première.
- **I6.** `green.fonts` : un fichier `.ttf` ou `.otf` servi alors qu'aucun `.woff2` du même nom n'existe.
- **I7.** Évaluer ce cas pendant le lot. S'il produit trop de faux positifs, le laisser au modèle (lot D).

**Fichiers.** `audit/rules/green.py`, `audit/references.py`, `audit/coverage.py`, `tests/test_rules.py`, ou un nouveau `tests/test_green_client.py`.

**Critères d'acceptation.**

- Sur `boussole` sans IA, le rappel en écoconception passe de 20/44 à au moins 32/44.
- Sur `fixture-repo` sans IA, il passe de 13/18 à au moins 16/18.
- Aucun nouveau finding sur `tests/fixtures/clean` ni sur le site vitrine.
- Chaque nouvelle règle a un test positif et un test négatif.

**Hors périmètre.** Mesurer le poids réel du bundle (il faudrait builder le projet). La partie serveur au-delà de I7.

**Dépend de.** A, pour le banc.
