# Documentation Sphinx d'auditor, servie par Nginx.
# Construire depuis la RACINE du dépôt (le contexte doit contenir auditor/, architecture/ et docs/) :
#
#   docker build -f docs/Dockerfile -t auditor-docs .
#   docker run --rm -p 127.0.0.1:8766:80 auditor-docs     # http://127.0.0.1:8766/
#
# ---------------------------------------------------------------- 1. construction
FROM python:3.13-slim AS build
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /src

# Dépendances d'abord : la couche reste en cache tant que pyproject.toml ne change pas.
COPY pyproject.toml ./
RUN mkdir auditor && touch auditor/__init__.py \
 && pip install ".[docs,web]" && pip uninstall -y auditor

COPY auditor/ auditor/
COPY architecture/ architecture/
COPY docs/ docs/
# autodoc importe le paquet depuis les sources (conf.py ajoute la racine à sys.path).
RUN python -m sphinx -W --keep-going -q -b html docs /site

# ---------------------------------------------------------------- 2. service
FROM nginx:1.27-alpine
COPY docs/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /site /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=3s CMD wget -qO /dev/null http://127.0.0.1/ || exit 1
