# NEXO — Neon quota recovery

**Status as of 2026-12-13:** production Neon compute is suspended because the Free-plan public network transfer quota was exceeded. This is not a storage-limit failure.

## Confirmed state

- Project: `silent-dream-15247797` — `NEXO Inteligencia Investigativa`.
- Production branch: `br-winter-tooth-b6yfhzm7`.
- Database: `nexo`, PostgreSQL 16, `aws-sa-east-1`.
- Neon usage before suspension: `10,027,980,330` bytes of project-reported network transfer as of 2026-12-13 14:42 UTC. Free allowance: 5 GB/project/month.
- Branch logical size: `930,414,592` bytes, below the 1 GiB storage limit.
- Neon returned `HTTP 402` / `Your account or project has exceeded the quota`; Render logs show the same error. Neon documentation says compute is suspended when Free-plan egress is exhausted; data is not deleted.
- Monthly public network transfer resets on 2027-01-01.
- Manual snapshot created after the last successful federal-source sample: `snap-restless-queen-b6dmiw5p`, name `NEXO pre-recovery snapshot 2026-12-13`.
- Latest encrypted full backup artifact: `nexo-postgres-backup-encrypted-49115863027`, 85,056,025 bytes, SHA-256 `87d1d3502e255070cf06a39a873958993bc28f0dc76318ed0ba09c0a48641a47`, expires 2027-01-12.
- Backup is encrypted to GPG fingerprint `69850ED8BB67B0616EDC347EE412EFCED7113F58`. The private key is not stored in this repository or in Render.
- The latest federal-servants validation completed before suspension: SIAPE 37000, 17 records seen, 15 new evidence records persisted. TSE has 8,944 historical evidence records.

## Render degraded mode

- Render environment variable `NEXO_ALLOW_DB_OFFLINE_START=1` is set.
- Startup management commands (`migrate`, `bootstrap_admin`, `issue_admin_setup_token`) now skip only database connection failures while Neon is unavailable; Gunicorn can start instead of entering a restart loop.
- `/api/health/` is the process liveness endpoint and returns HTTP 200 without querying PostgreSQL, so Render keeps the process alive.
- `/api/health/ready/` is the database readiness endpoint. It returns HTTP 503 while Neon is suspended. The daily monitor checks liveness, authentication and security headers even during the outage, and skips database-only checks when readiness returns 503.
- This is degraded operation, not full application availability: API functions that need PostgreSQL remain unavailable until Neon resumes.
- The dashboard now distinguishes API liveness from PostgreSQL readiness instead of treating `database: not_checked` as an API failure. The API readiness response exposes a generic database-unavailable message, not the raw driver exception. The latest API deployment for commit `a6f2aeea50f59af2f354fabbc060941dcecb3e15` is `live`; the dashboard is also `live`.

## Why the quota was exhausted

The production backup workflow was configured to run on every push affecting backend files. Each full `pg_dump` reads the entire database from Neon; several code commits therefore caused repeated full exports. The project usage reached 8.59 GB, exceeding the 5 GB Free allowance.

The backup workflow was corrected:
- No longer runs on backend pushes.
- Runs weekly on Sunday at 06:41 UTC, plus manual dispatch.
- A 30-minute job timeout prevents duplicate/abandoned full exports.

The operational monitor was reduced from every 30 minutes to once daily at 08:00 UTC while Neon is suspended.

## Recovery choices

### Option A — wait for the free monthly reset

On 2027-01-01, Neon should restore compute when the monthly transfer allowance resets. The daily monitor will detect when the database and API become healthy again. No billing change is required.

After service resumes:
1. Verify the Neon branch is ready and the API database health check is green.
2. Run one backup only if required; a full backup consumes substantial egress.
3. Resume the optimized Câmara graph linker.
4. Generate human-review entity-resolution candidates; do not merge entities automatically.
5. Re-run the TCE-RJ controlled validation.
6. Re-check counts and storage before enabling further collection.

### Option B — restore access sooner

A temporary upgrade to Neon Launch restores compute and provides a much larger transfer allowance. Neon documents Launch as usage-based with no monthly minimum; actual cost depends on runtime and storage. This is a billing change and must not be performed without explicit user approval.

If approved, recover access, export/restore from the latest encrypted backup or the manual snapshot, validate the database, then decide whether to remain on Launch or return to Free. The private GPG key must be supplied through a secure GitHub Actions secret; never paste it into chat or commit it to the repository.

## Do not do while suspended

- Do not run `migrate`, `pg_dump`, data collectors, graph jobs, or SQL writes against production Neon; they will fail with quota errors.
- Do not create more full backup runs.
- Do not delete the production project, branch, snapshot, or encrypted artifact.
- Do not mark a source as validated from a zero-result query.
