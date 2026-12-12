#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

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

if [[ "$BACKUP_ROOT" != /* ]]; then
  BACKUP_ROOT="$ROOT_DIR/$BACKUP_ROOT"
  DESTINATION="$BACKUP_ROOT/$TIMESTAMP"
fi
mkdir -p "$DESTINATION"
COMPOSE=(docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE")

"${COMPOSE[@]}" config --quiet
"${COMPOSE[@]}" exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$DESTINATION/postgres.dump"
"${COMPOSE[@]}" exec -T backend tar -czf - -C /app/media . > "$DESTINATION/evidence-media.tar.gz"

test -s "$DESTINATION/postgres.dump"
test -s "$DESTINATION/evidence-media.tar.gz"
(cd "$DESTINATION" && sha256sum postgres.dump evidence-media.tar.gz > SHA256SUMS)

echo "Backup NEXO concluído: $DESTINATION"
echo "Copie o diretório para armazenamento externo criptografado e teste a restauração periodicamente."
