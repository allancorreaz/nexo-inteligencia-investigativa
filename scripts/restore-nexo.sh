#!/usr/bin/env bash
set -Eeuo pipefail

if [[ "$#" -ne 2 || "$1" != "--confirm" ]]; then
  echo "Uso: scripts/restore-nexo.sh --confirm <diretorio-do-backup>" >&2
  exit 2
fi

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$ROOT_DIR/.env.production"
COMPOSE_FILE="$ROOT_DIR/docker-compose.production.yml"
if [[ "$2" = /* ]]; then
  BACKUP_DIR="$(cd "$2" && pwd)"
else
  BACKUP_DIR="$(cd "$ROOT_DIR/$2" && pwd)"
fi

if [[ ! -f "$ENV_FILE" ]]; then
  echo "Arquivo .env.production não encontrado." >&2
  exit 2
fi
for artifact in postgres.dump evidence-media.tar.gz SHA256SUMS; do
  if [[ ! -s "$BACKUP_DIR/$artifact" ]]; then
    echo "Artefato ausente ou vazio: $BACKUP_DIR/$artifact" >&2
    exit 2
  fi
done

(
  cd "$BACKUP_DIR"
  sha256sum --check SHA256SUMS
)

echo "ATENÇÃO: o banco PostgreSQL atual será substituído e o conteúdo atual de /app/media será sobrescrito."
read -r -p "Digite RESTORE para confirmar: " CONFIRMATION
if [[ "$CONFIRMATION" != "RESTORE" ]]; then
  echo "Restauração cancelada."
  exit 1
fi

COMPOSE=(docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE")
"${COMPOSE[@]}" stop web backend
"${COMPOSE[@]}" exec -T db sh -c 'dropdb --if-exists -U "$POSTGRES_USER" "$POSTGRES_DB" && createdb -U "$POSTGRES_USER" "$POSTGRES_DB"'
cat "$BACKUP_DIR/postgres.dump" | "${COMPOSE[@]}" exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner'

"${COMPOSE[@]}" up -d backend
"${COMPOSE[@]}" exec -T backend sh -c 'find /app/media -mindepth 1 -maxdepth 1 -exec rm -rf -- {} +'
cat "$BACKUP_DIR/evidence-media.tar.gz" | "${COMPOSE[@]}" exec -T backend tar -xzf - -C /app/media
"${COMPOSE[@]}" up -d web
"${COMPOSE[@]}" exec -T backend python manage.py check

echo "Restauração concluída. Valide login, dashboard, downloads de evidência e histórico de coletas."
