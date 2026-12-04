# Étape 10 — Documentation en ligne (Sphinx)

## But

Publier une documentation navigable qui reste **à jour sans effort** :

- la **référence d'API** est générée à partir des docstrings du code (une page par module, lien vers la source) ;
- les **notes d'architecture** (ce dossier) sont reprises telles quelles, diagrammes Mermaid compris ;
- le site est construit à chaque push et publié sur **GitHub Pages** depuis `main`.

Fin d'étape : `sphinx-build -W -b html docs docs/_build/html` construit le site sans avertissement, et le workflow `docs` le publie.

## Fichiers

```text
docs/conf.py                     # configuration Sphinx (copie aussi architecture/*.md dans docs/architecture/)
docs/index.rst                   # page d'accueil et tables des matières
docs/api.rst                     # point d'entrée autosummary récursif sur le paquet auditor
docs/_autosummary/               # pages générées par module (ignorées par git)
docs/architecture/               # copie des notes d'architecture faite au build (ignorée par git)
docs/_build/                     # site HTML (ignoré par git)
.github/workflows/docs.yaml      # construction (-W) puis publication GitHub Pages
pyproject.toml                   # extra « docs »
```

## Chaîne de génération

```mermaid
flowchart LR
    SRC[auditor/**/*.py<br/>docstrings Google] --> AS[autosummary<br/>une page par module]
    AS --> AD[autodoc<br/>classes, fonctions, signatures]
    AD --> NP[napoleon<br/>Args / Returns / Raises / Attributes]
    ARCH[architecture/*.md] -->|copie au build| MY[MyST Markdown]
    MY --> MM[sphinxcontrib-mermaid<br/>diagrammes]
    NP --> HTML[site HTML<br/>thème furo]
    MM --> HTML
    HTML --> GP[GitHub Pages]
```

| Extension | Rôle |
|---|---|
| `sphinx.ext.autodoc` | Importe chaque module et documente ses membres publics (`members`, `show-inheritance`, ordre du source) |
| `sphinx.ext.autosummary` | Parcourt `auditor` **récursivement** et génère une page par sous-paquet et module : un nouveau module apparaît sans rien écrire |
| `sphinx.ext.napoleon` | Lit les docstrings au format Google (le format imposé par ruff, règles `D`) ; `Attributes:` est rendu en champs `:ivar:` pour éviter les doublons avec autodoc |
| `sphinx.ext.viewcode` | Lien `[source]` vers le code surligné |
| `sphinx.ext.intersphinx` | Liens vers la documentation Python (`pathlib.Path`, `asyncio.Queue`…) |
| `myst_parser` | Lit les notes Markdown ; les liens relatifs entre notes (`[01](01-fondations-config-client-llm.md)`) deviennent des liens internes |
| `sphinxcontrib.mermaid` | Rend les blocs ` ```mermaid ` (`myst_fence_as_directive`) dans le navigateur |

Les annotations de type sont affichées dans la description des paramètres documentés (`autodoc_typehints = "description"`), pas dans la signature, pour garder des signatures lisibles.

### Pourquoi copier `architecture/` au lieu de le déplacer

Les notes doivent rester lisibles sur GitHub, à leur place, et liées depuis le README. Sphinx ne lit que les fichiers sous `docs/` : `conf.py` recopie donc `architecture/*.md` dans `docs/architecture/` à chaque construction. **On modifie toujours `architecture/`**, jamais la copie.

## Écrire une docstring qui passe dans la doc

```python
def resolve_deadline(deadline: time | datetime | None, now: datetime) -> datetime | None:
    """Turn a deadline into an absolute local datetime.

    Args:
        deadline: Time of day (today) or absolute datetime; ``None`` for no deadline.
        now: Current local time.

    Returns:
        The absolute deadline, or ``None``.

    Raises:
        ValueError: The deadline is already past.
    """
```

- Une première ligne courte à l'impératif, puis une ligne vide (règles `D` de ruff).
- Le code en ligne entre doubles accents graves (``` ``code`` ```, syntaxe reStructuredText).
- Les renvois avec des rôles Sphinx : `` :class:`ProviderPool` ``, `` :meth:`active` ``, `` :func:`load_environment` ``.
- Les attributs d'une classe (modèles pydantic, dataclasses) dans une section `Attributes:` de la docstring de classe ; les arguments du constructeur dans `Args:` de la docstring de classe.

## Construire en local

```console
python -m pip install -e ".[docs,web]"
sphinx-build -W --keep-going -b html docs docs/_build/html
# puis ouvrir docs/_build/html/index.html
```

`-W` transforme les avertissements en erreurs : une docstring mal formée, un renvoi cassé ou une note absente de la table des matières fait échouer la construction, en local comme en CI.

## Publication (`.github/workflows/docs.yaml`)

```mermaid
sequenceDiagram
    actor Dev as Développeur
    participant GH as GitHub
    participant B as Job build
    participant D as Job deploy
    participant P as GitHub Pages

    Dev->>GH: push (toute branche) ou pull request
    GH->>B: pip install -e ".[docs,web]"
    B->>B: sphinx-build -W --keep-going
    alt push sur main
        B->>GH: upload-pages-artifact (docs/_build/html)
        GH->>D: deploy-pages
        D->>P: site publié
    else autre branche ou PR
        Note over B: construction seulement : vérifie que la doc compile
    end
```

Prérequis, une seule fois : dans le dépôt GitHub, **Settings → Pages → Build and deployment → Source : GitHub Actions**. L'adresse du site est ensuite affichée dans le job `deploy` (`https://<compte>.github.io/<dépôt>/`).

Le workflow n'a que les permissions nécessaires : `contents: read` pour tous, `pages: write` et `id-token: write` pour le seul job de publication. Une publication en cours n'est pas annulée par la suivante (`concurrency` sans `cancel-in-progress` sur `main`).

## Conteneur Docker et VPS

```text
docs/Dockerfile                  # étape 1 : python:3.13-slim, pip install ".[docs,web]", sphinx-build -W
                                 # étape 2 : nginx:1.27-alpine sert le site (port 80)
docs/nginx.conf                  # Nginx du conteneur : statique, gzip, redirections relatives
docker-compose.docs.yml          # projet « auditor-docs », 127.0.0.1:8766 -> 80, conteneur en lecture seule
.dockerignore                    # contexte réduit à pyproject.toml, auditor/, architecture/, docs/
deploy/publish-docs.sh           # publication sur le VPS
```

L'image est construite depuis la racine du dépôt : `docker build -f docs/Dockerfile -t auditor-docs .`. La construction échoue, comme en CI, si Sphinx émet un avertissement.

`deploy/publish-docs.sh` (lancé en local, `SSH_TARGET=utilisateur@hôte`) :

- `MODE=docker` (défaut) : envoie les sources dans `/opt/auditor-docs`, lance `docker compose up -d --build` sur le serveur, puis ajoute au vhost un snippet Nginx `location /hakathon_one_point_docs/ { proxy_pass http://127.0.0.1:8766/; }` ;
- `MODE=static` : construit le site en local et le copie dans `/var/www/hakathon_one_point_docs`, servi par `alias`.

Dans les deux cas, le vhost est sauvegardé, `nginx -t` est lancé et la configuration est restaurée en cas d'échec. Le site n'utilise que des liens relatifs : il fonctionne sous n'importe quel sous-chemin.

## Tests

- La construction avec `-W` en CI vaut test : elle échoue sur toute docstring ou note invalide.
- Vérifier à l'œil, après une modification d'architecture : les diagrammes Mermaid s'affichent, et chaque module de `auditor` a sa page dans « Référence de l'API ».

## Critère de fin

- [x] `sphinx-build -W` construit le site sans avertissement.
- [x] Toutes les notes de `architecture/` et tous les modules de `auditor` apparaissent dans le site.
- [ ] GitHub Pages activé avec la source « GitHub Actions », site accessible.
