# Arquitetura econômica e migração — NEXO (2026-12-24)

## Por que encheu
Neon chegou a ~887MiB/350 mil evidências e o backup completo a cada push
estourou transferência; depois o Prisma Free bloqueou por cota de operações.
Causa estrutural no código: `Evidence.metadata.record` guardava o JSON bruto
e `archive_evidence_payload` duplicava em `_archive_payload` no Postgres.

## Regra nova
Banco guarda só: entidade normalizada, sinal, índice, SHA-256, URL da fonte
e metadados pequenos. Payload bruto:
- `metadata_only` (padrão): descartável/reproduzível da fonte oficial,
  conferível pelo hash. Download responde 410 com URL+hash de recuperação.
- `external`: gzip fora do banco (S3/artefato/release).
- `postgres`: legado caro, só com `NEXO_EVIDENCE_PAYLOAD_MODE=postgres`.

## Freio de cota e cadência
- `NEXO_DB_BUDGET_MB=450`, aviso 70%, parada 85% (`verificar_cota`).
- Coleta leve diária (janela curta/incremental), pesada semanal
  (`obras-semanal.yml`, Câmara/TCE/cartão), backup semanal.
- Cursor incremental por fonte (`CollectionCursor`), dedupe por
  `(source, sha256)`, limite por fonte `NEXO_SOURCE_RECORD_LIMIT=5000`.
- Retenção: `limpar_payloads_evidencias --apply` remove payload bruto
  antigo mantendo hash/URL.

Economia estimada: evidência típica de 1–3KB de JSON duplicado cai para
~200–400B de metadados; 350 mil evidências deixam de ocupar centenas de MB
e passam a dezenas de MB. Estimativa, não medição do banco bloqueado.

## Exportar do Prisma quando Allan restaurar 24h (um comando por vez)
1. Allan clica Restore access no console Prisma (só ele).
2. `python manage.py verificar_cota`
3. `python manage.py limpar_payloads_evidencias` (dry-run, conferir MB)
4. `python manage.py limpar_payloads_evidencias --apply --dias 0`
5. Backup/export pelo workflow `backup-production.yml` (manual) ou
   `pg_dump` com a URL direta, fora do chat.
6. Importar no destino, rodar `migrate`, conferir contagens e login.

## Destino sustentável gratuito
Preferência: Postgres em VM Oracle Cloud Always Free (disco/RAM próprios,
sem cota de operações; exige Allan criar a VM e guardar credenciais).
Alternativas: Supabase Free (apertado, exige modo econômico), Neon Free
(transferência limitada), SQLite local para estudo/Ollama. Nenhuma promete
cobertura nacional total: fases por fonte/UF dentro da cota.
