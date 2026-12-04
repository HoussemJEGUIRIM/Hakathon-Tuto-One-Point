# syntax=docker/dockerfile:1
# Image de déploiement d'auditor : interface web (python -m auditor serve) + moteur d'audit.
#   docker compose up -d --build        (voir docker-compose.yml et la section Docker du README)

# ---------------------------------------------------------------- 1. frontend (React + Vite)
FROM node:22-alpine AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# Sous-chemin de publication derrière un reverse proxy (ex. /hakathon_one_point/) ; « / » par défaut.
ARG VITE_BASE=/
RUN VITE_BASE="$VITE_BASE" npm run build

# ---------------------------------------------------------------- 2. dépendances Python
FROM python:3.13-slim AS python-deps
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /src
COPY pyproject.toml ./
COPY auditor/ auditor/
RUN python -m venv /opt/venv \
 && /opt/venv/bin/pip install ".[web]"

# ---------------------------------------------------------------- 3. image finale
FROM python:3.13-slim
LABEL org.opencontainers.image.title="auditor" \
      org.opencontainers.image.description="Audit de dépôts : accessibilité, sécurité, Green IT"

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Europe/Paris

# Utilisateur sans privilèges ; aucun outil superflu (ni git, ni compilateur, ni shell de build).
RUN groupadd --system --gid 10001 auditor \
 && useradd --system --uid 10001 --gid auditor --home-dir /app --shell /usr/sbin/nologin auditor \
 && mkdir -p /app/reports /app/logs /data/repos /data/uploads \
 && chown -R auditor:auditor /app /data

COPY --from=python-deps /opt/venv /opt/venv
COPY --from=frontend /build/dist /app/frontend/dist
COPY auditor.toml /app/auditor.toml

WORKDIR /app
USER auditor
EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/healthz', timeout=4)"]

# 0.0.0.0 : nécessaire dans le conteneur ; l'exposition réelle est décidée par le mapping de ports
# (127.0.0.1 seulement dans docker-compose.yml). Les dépôts locaux sont montés en lecture seule sous
# /data/repos, les envois vont dans /data/uploads, les rapports dans /app/reports.
ENTRYPOINT ["python", "-m", "auditor", "--config", "/app/auditor.toml", "--env-file", "/app/.env"]
CMD ["serve", "--host", "0.0.0.0", "--port", "8765", \
     "--allow-root", "/data/repos", "--uploads-dir", "/data/uploads", "--reports-dir", "/app/reports", \
     "--static-dir", "/app/frontend/dist"]
