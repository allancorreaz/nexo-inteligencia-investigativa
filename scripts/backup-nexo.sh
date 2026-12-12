#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$ROOT_DIR/.env.production"
COMPOSE_FILE="$ROOT_DIR/docker-compose.production.yml"
BACKUP_ROOT="${NEXO_BACKUP_DIR:-$ROOT_DIR/backups}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DESTINATION="$BACKUP_ROOT/$TIMESTAMP"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "Arquivo .env.production não encontrado." >&2
  exit 2
fi

mkdir -p "$DESTINATION"
COMPOSE=(docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE")

"${COMPOSE[@]}" config --quiet
"${COMPOSE[@]}" exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$DESTINATION/postgres.dump"
"${COMPOSE[@]}" exec -T backend tar -czf - -C /app/media . > "$DESTINATION/evidence-media.tar.gz"

test -s "$DESTINATION/postgres.dump"
test -s "$DESTINATION/evidence-media.tar.gz"
sha256sum "$DESTINATION/postgres.dump" "$DESTINATION/evidence-media.tar.gz" > "$DESTINATION/SHA256SUMS"

echo "Backup NEXO concluído: $DESTINATION"
echo "Copie o diretório para armazenamento externo criptografado e teste a restauração periodicamente."
