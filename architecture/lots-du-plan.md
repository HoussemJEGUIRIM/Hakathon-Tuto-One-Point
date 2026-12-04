# Lots de PLAN.md et étapes du pipeline

[← Vue d'ensemble](README.md)

Ce document rattache chaque lot de [`PLAN.md`](../PLAN.md) aux étapes qu'il modifie. Il indique aussi si le lot entre dans la cible **« les agents détectent, ils ne corrigent pas »**.

## Vue matricielle

| Lot | 01 Config | 02 Inventaire | 03 Règles | 04 Explorateur | 05 Auditeurs | 06 Vérificateur | 07 Variantes | 08 Fusion | 09 Rapport | Périmètre |
| --- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: | --- |
| **P** Précision | | | ● | | | | | | | ✅ détection |
| **V** Vérificateur et exclusions | ● | | | | | ● | | ● | | ✅ détection |
| **A** Banc et fins de ligne | | ● | | | | | | | ● | ✅ mesure de la détection |
| **B** Règles Express | | | ● | | ○ | | | | | ✅ détection |
| **C** Accessibilité | | ○ | ● | | ○ | | | | | ✅ détection |
| **D** Constats du modèle | | | | ● | ● | ● | | ● | | ✅ détection |
| **E** Dépendances | | | ● | | | | | ● | ○ | ✅ détection |
| **F1** Contrôles des correctifs, autres langages | | | | | | | | | | ⛔ hors périmètre (correcteur) |
| **F2** Routes appelées mais absentes | | | ● | | | | | | | ✅ détection (`to_confirm`) |
| **F3** Lancer les tests du projet | ● | | | | | | | | | ⛔ hors périmètre (preuve de correctif, exécution de code) |
| **F4** Correcteur avec un vrai modèle | | | | | | | | | | ⛔ hors périmètre |
| **G1** Top 10 par axe, « Ce qui est bien fait » | | | | | | | | | ● | ✅ présentation des constats |
| **G2** Liens vers les critères | | | | | | | | | ● | ✅ |
| **G3** Langue | | | | | | | | | ● | ✅ (décision de l'équipe) |
| **G4** Page de présentation | | | | | | | | | | ✅ (hors code) |
| **H** Validation complète | | | | | ○ | ○ | | | ○ | ✅ mesure du rappel ; ⛔ lecture des correctifs |
| **I** Écoconception côté client | | | ● | | | | | | | ✅ détection |

● : étape modifiée par le lot. ○ : étape touchée indirectement, ou seulement mesurée.

## Détail par lot

### P : précision, aucun faux positif sur un site propre

- **Étape :** [03](etapes/03-regles-et-outils.md).
- **Entrées modifiées :** aucune.
- **Sorties modifiées :** `found` perd 4 faux positifs sur la piscine :
  - le secret d'exemple dans `.env.example` ;
  - la donnée de test prise pour un secret ;
  - le contraste calculé sans la règle CSS la plus spécifique ;
  - le `maxAge` non vu par `green.cache`.
- **Scénarios corrigés :** les faux positifs de règle, 🔴 et 🟠 dans le [catalogue](scenarios-problematiques.md#2-qualité-de-la-détection).

### V : vérificateur et exclusions, ne plus jeter de vrais défauts

- **Étapes :** [01](etapes/01-cible-et-configuration.md) (`config.toml`), [06](etapes/06-verificateur.md) et [08](etapes/08-fusion-et-priorisation.md).
- **Entrées ajoutées :** `review.trusted_verifiers` ; `exclusions` corrigées (`"missing rate limit"`).
- **Sorties modifiées :**
  - V1 : un `invalid` sur un constat critique ou majeur, rendu par un vérificateur faible, devient `to_confirm` ;
  - V2 : une exclusion donne `to_confirm` au lieu de `rejected` ;
  - V3 : les secrets venus des outils dans les fichiers d'exemple ou de test reçoivent un second avis ;
  - V4 : les doublons entre une règle et le modèle sont fusionnés en occurrences.
- **Détection seule :** oui. Le vérificateur ne fait que changer des statuts.

### A : banc de mesure

- **Étapes :** [02](etapes/02-inventaire.md) (exclusion de `bench/`) et [09](etapes/09-rapport.md) (lecture de `findings.json`).
- **Nouvelle sortie :** `audit/bench.py` donne le rappel par axe, les défauts manqués, les constats hors liste et l'écart de sévérité, avec un export `bench/results/<cible>-<date>.json`.
- **Détection seule :** c'est l'outil qui **mesure** la détection, la métrique que le jury évalue.

### B : règles Express

- **Étape :** [03](etapes/03-regles-et-outils.md), avec un nouveau module `audit/rules/express.py` appelé depuis `security.run`.
- **Nouvelles sorties :** `sec.static-root`, `sec.secret-fallback`, `sec.csrf`, `sec.headers`, `sec.session-fixation`, `sec.weak-random`, `sec.async-callback`, `sec.rate-limit`, et `sec.sqli` sur plusieurs lignes.
- **Indirect :** l'étape 05 reçoit plus de constats dans la liste « already reported ».

### C : accessibilité

- **Étape :** [03](etapes/03-regles-et-outils.md). Nouveaux contrôles : `a11y.link-button`, contraste quand seul le CSS est connu, arbre de composants (`components.py`), carrousel automatique.
- **C5 :** questions fermées ajoutées au prompt de l'auditeur ([05](etapes/05-auditeurs.md)), en commun avec D6.

### D : constats du modèle

- **[04](etapes/04-explorateur.md) :** D5, brancher `risk_areas`.
- **[05](etapes/05-auditeurs.md) :**
  - D1 : contexte d'exécution ;
  - D3 : identifiants de règle imposés ;
  - D4 : `ref` choisi dans une liste fermée ;
  - D6 : checklist complétée.
- **[06](etapes/06-verificateur.md) :** D2, CSS de la cascade et rejet déterministe d'un élément en `display: none`.
- **[08](etapes/08-fusion-et-priorisation.md) :** D1, rattachement dans `merge_related`.
- **Détection seule :** oui. La section « Fichiers » de D dit déjà « seulement le contre-avis, pas le correcteur ».

### E : dépendances et fichiers du projet

- **Étapes :** [03](etapes/03-regles-et-outils.md) (E1, E2, E4, E5) et [08](etapes/08-fusion-et-priorisation.md) (E3, `key()`).
- **Sorties modifiées :**
  - constats placés sur la ligne du `package.json` qui déclare le paquet ;
  - nouvelle règle `sec.eol-runtime` ;
  - occurrence ajoutée sur `.gitignore`.
- **Attention :** E5 propose « ajouter la ligne et exécuter `git rm --cached .env` ». Cette consigne doit rester dans la **remédiation de référence** de la règle, en texte statique. Ce n'est pas une action de l'agent.

### F : correctifs plus sûrs

- **F2 est dans le périmètre.** Il compare les appels du client aux routes du serveur. Un appel vers une route absente donne un **constat** `to_confirm`.
- **F1, F3 et F4 sont hors périmètre.** Ils n'existent que pour vérifier des correctifs (`contracts.py`, `--run-tests`, relance du correcteur). Avec la détection seule, ils n'ont pas d'objet. F3 ajouterait en plus l'exécution du code audité.

### G : rapport

- **Étape :** [09](etapes/09-rapport.md).
- **G1 :** Top 10 avec au moins 2 places par axe ; une seule ligne pour toutes les dépendances transitives ; section « Ce qui est bien fait ».
- **G2 :** liens vers les critères.
- **G3 :** langue, décision de l'équipe.
- **Détection seule :** les mentions de correctifs dans le rapport disparaissent (voir l'écart de l'étape 09).

### H : validation complète

- **Dans le périmètre :** le tableau du rappel par axe et par moteur (Opus, qwen, sans IA), les constats hors liste, la durée, le nombre d'appels et la consommation en Wh.
- **Hors périmètre :** la lecture un à un des correctifs, le statut « proven » et `git apply --check` sur `patches/all.diff`.

### I : écoconception côté client

- **Étape :** [03](etapes/03-regles-et-outils.md).
- **Ajouts :** `NET_CALL` construit à partir du projet, `green.event-flood`, scripts tiers, configuration de build, `green.lazy` étendu, `green.fonts`.

## Éléments de « Déjà fait » concernés par la détection seule

Les 10 corrections de « Déjà fait » sont sur la branche `feat/patch-checks-and-pages`, pas sur `main` (`3d3f46f`).

| # | Correction | Périmètre |
| --- | --- | --- |
| 1 | Correctifs « proven » qui cassaient l'application, avec `contracts.py` | ⛔ correcteur |
| 2 | Ancrage d'une ligne masquée | ✅ vérificateur, étape 06 |
| 3 | Fusion des constats du modèle voisins ayant la même CWE | ✅ fusion, étape 08 |
| 4 | Lockfile généré pour osv-scanner | ✅ outils, étape 03 |
| 5 | EcoIndex calculé sur des pages EJS assemblées (`templates.py`) | ✅ règles, étape 03 |
| 6 | Contraste sur le fond blanc par défaut du navigateur | ✅ règles, étape 03 |
| 7 | Correctifs qui se chevauchent dans `all.diff` | ⛔ correcteur |
| 8 | Ligne « Vulnerable dependency (N) » | ✅ rapport, étape 09 |
| 9 | Explications du correcteur tronquées | ⛔ correcteur |
| 10 | Diffs en CRLF | ⛔ correcteur |

## Ordre conseillé, vu sous l'angle des étapes

1. **P et V** (étapes 03 et 06) : précision et rappel sur les deux dépôts évalués.
2. **B9, puis B3, B4, E5** (étape 03) : défauts manqués sans modèle fort.
3. **F2** (étape 03) : un constat par dépôt évalué qu'aucun outil classique ne trouve.
4. **G1** (étape 09) : un Top 10 qui montre les trois axes.
5. Après le hackathon : **A**, puis **C, I, E, D**, puis **H** (mesure seulement).
