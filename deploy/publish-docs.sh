#!/usr/bin/env bash
# Publie la documentation Sphinx sur le VPS, servie sous https://<DOMAIN><PREFIX>/ .
# À lancer EN LOCAL, depuis la racine du dépôt :
#
#   SSH_TARGET=utilisateur@jeguirim-houssem.com ./deploy/publish-docs.sh               # conteneur Docker
#   SSH_TARGET=utilisateur@jeguirim-houssem.com MODE=static ./deploy/publish-docs.sh   # fichiers statiques
#
# MODE=docker (défaut) : envoie les sources, construit l'image (docs/Dockerfile) sur le serveur et lance
#   le conteneur (docker-compose.docs.yml, écoute 127.0.0.1:8766) ; Nginx de l'hôte fait proxy_pass.
# MODE=static : construit le site en local et le copie dans WEB_ROOT ; Nginx le sert avec alias.
#
# L'utilisateur SSH doit pouvoir lancer sudo sur le serveur (le mot de passe est demandé si besoin).
# Idempotent : relancer le script remplace le site et ne duplique pas l'include Nginx.
# Si « nginx -t » échoue, la configuration précédente est restaurée et Nginx n'est pas rechargé.
#
# Variables :
#   SSH_TARGET  utilisateur@hôte du VPS                       (obligatoire)
#   MODE        docker | static                               (défaut : docker)
#   DOMAIN      domaine du vhost existant                     (défaut : jeguirim-houssem.com)
#   PREFIX      sous-chemin public, sans « / » final           (défaut : /hakathon_one_point_docs)
#   APP_DIR     dossier des sources sur le serveur (docker)   (défaut : /opt/auditor-docs)
#   PORT        port local du conteneur (docker)              (défaut : 8766, comme docker-compose.docs.yml)
#   WEB_ROOT    dossier servi sur le serveur (static)         (défaut : /var/www/hakathon_one_point_docs)
#   PYTHON      interpréteur local ayant les extras « docs,web » (static) (défaut : python3)
set -euo pipefail

: "${SSH_TARGET:?définir SSH_TARGET=utilisateur@hôte}"
MODE="${MODE:-docker}"
DOMAIN="${DOMAIN:-jeguirim-houssem.com}"
PREFIX="${PREFIX:-/hakathon_one_point_docs}"
PREFIX="/${PREFIX#/}"; PREFIX="${PREFIX%/}"
APP_DIR="${APP_DIR:-/opt/auditor-docs}"
PORT="${PORT:-8766}"
WEB_ROOT="${WEB_ROOT:-/var/www/hakathon_one_point_docs}"
PYTHON="${PYTHON:-python3}"
REMOTE_TMP="/tmp/hakathon-docs-upload"

cd "$(dirname "$0")/.."

# ------------------------------------------------------------------ 1. préparation et envoi
ssh "$SSH_TARGET" "rm -rf '$REMOTE_TMP' && mkdir -p '$REMOTE_TMP'"
case "$MODE" in
  docker)
    echo "envoi des sources vers ${SSH_TARGET}…"
    tar --exclude='__pycache__' --exclude='*.pyc' -czf - \
        pyproject.toml .dockerignore docker-compose.docs.yml auditor architecture \
        docs/Dockerfile docs/nginx.conf docs/conf.py docs/index.rst docs/api.rst \
      | ssh "$SSH_TARGET" "tar -C '$REMOTE_TMP' -xzf -"
    ;;
  static)
    echo "construction de la documentation…"
    rm -rf docs/_build/html
    "$PYTHON" -m sphinx -W --keep-going -q -b html docs docs/_build/html
    echo "envoi du site vers ${SSH_TARGET}…"
    tar -C docs/_build/html -czf - . | ssh "$SSH_TARGET" "tar -C '$REMOTE_TMP' -xzf -"
    ;;
  *) echo "MODE inconnu : $MODE (docker | static)" >&2; exit 2 ;;
esac

# ------------------------------------------------------------------ 2. installation + Nginx (sur le serveur, avec sudo)
ssh -t "$SSH_TARGET" sudo bash -s -- "$MODE" "$DOMAIN" "$PREFIX" "$WEB_ROOT" "$APP_DIR" "$PORT" "$REMOTE_TMP" <<'REMOTE'
set -euo pipefail
MODE="$1"; DOMAIN="$2"; PREFIX="$3"; WEB_ROOT="$4"; APP_DIR="$5"; PORT="$6"; UPLOAD="$7"
NAME="${PREFIX#/}"
SNIPPET="/etc/nginx/snippets/${NAME}.conf"
INCLUDE_LINE="include ${SNIPPET};"
die() { echo "erreur : $*" >&2; exit 1; }
command -v nginx >/dev/null || die "nginx introuvable"

# Remplacement atomique d'un dossier : nouveau dossier, puis échange.
swap_dir() {  # swap_dir <source> <destination>
  mkdir -p "$(dirname "$2")"
  rm -rf "$2.new" "$2.old"
  cp -a "$1" "$2.new"
  chown -R root:root "$2.new"
  find "$2.new" -type d -exec chmod 755 {} + ; find "$2.new" -type f -exec chmod 644 {} +
  [[ -d "$2" ]] && mv "$2" "$2.old"
  mv "$2.new" "$2"
  rm -rf "$2.old"
}

if [[ "$MODE" == docker ]]; then
  command -v docker >/dev/null || die "docker introuvable"
  swap_dir "$UPLOAD" "$APP_DIR"
  docker compose -f "$APP_DIR/docker-compose.docs.yml" --project-directory "$APP_DIR" up -d --build
  for _ in $(seq 1 20); do
    curl -fsS -o /dev/null "http://127.0.0.1:${PORT}/" && break; sleep 1
  done
  curl -fsS -o /dev/null "http://127.0.0.1:${PORT}/" || die "le conteneur ne répond pas sur 127.0.0.1:${PORT}"
  echo "conteneur auditor-docs démarré (127.0.0.1:${PORT})"
  LOCATION_BODY="    proxy_pass http://127.0.0.1:${PORT}/;
    proxy_redirect / ${PREFIX}/;
    proxy_set_header Host \$host;
    proxy_set_header X-Forwarded-Proto \$scheme;"
else
  swap_dir "$UPLOAD" "$WEB_ROOT"
  echo "site installé dans $WEB_ROOT"
  LOCATION_BODY="    alias ${WEB_ROOT}/;
    index index.html;
    expires 1h;
    add_header X-Content-Type-Options nosniff always;"
fi
rm -rf "$UPLOAD"

mapfile -t VHOSTS < <(grep -lE "server_name[^;]*\b${DOMAIN//./\\.}\b" \
  /etc/nginx/sites-enabled/* /etc/nginx/conf.d/*.conf 2>/dev/null | xargs -r -n1 readlink -f | sort -u)
[[ ${#VHOSTS[@]} -gt 0 ]] || die "aucun vhost Nginx avec server_name ${DOMAIN}"

BACKUP_DIR="$(mktemp -d /tmp/nginx-backup.XXXXXX)"
for f in "${VHOSTS[@]}"; do cp -a "$f" "$BACKUP_DIR/$(basename "$f")"; done
[[ -f "$SNIPPET" ]] && cp -a "$SNIPPET" "$BACKUP_DIR/snippet.conf"
restore() {
  for f in "${VHOSTS[@]}"; do cp -a "$BACKUP_DIR/$(basename "$f")" "$f"; done
  if [[ -f "$BACKUP_DIR/snippet.conf" ]]; then cp -a "$BACKUP_DIR/snippet.conf" "$SNIPPET"; else rm -f "$SNIPPET"; fi
}

mkdir -p "$(dirname "$SNIPPET")"
cat > "$SNIPPET" <<EOF
# Généré par deploy/publish-docs.sh (MODE=${MODE}) — documentation Sphinx d'auditor sous ${PREFIX}/
location = ${PREFIX} { return 301 ${PREFIX}/; }

location ${PREFIX}/ {
${LOCATION_BODY}
}
EOF

for f in "${VHOSTS[@]}"; do
  if grep -qF "$INCLUDE_LINE" "$f"; then
    echo "include déjà présent : $f"
  else
    sed -i -E "/server_name[^;]*\b${DOMAIN//./\\.}\b[^;]*;/a\\    ${INCLUDE_LINE}" "$f"
    echo "include ajouté : $f"
  fi
done

if ! nginx -t; then
  restore
  die "configuration invalide, restaurée ; rien n'a été rechargé (sauvegarde : $BACKUP_DIR)"
fi
systemctl reload nginx
echo "Nginx rechargé. Sauvegarde : $BACKUP_DIR"
REMOTE

# ------------------------------------------------------------------ 3. vérification
URL="https://${DOMAIN}${PREFIX}/"
if curl -fsS -o /dev/null --max-time 10 "$URL"; then
  echo "documentation en ligne : $URL"
else
  echo "attention : $URL ne répond pas encore (vérifier le vhost HTTPS)" >&2
  exit 1
fi
