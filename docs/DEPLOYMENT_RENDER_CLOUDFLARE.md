# Implantação do NEXO — Render + Neon + Cloudflare Pages + R2

Esta configuração prepara a implantação sem armazenar credenciais no repositório.

## Arquitetura

- **Render:** API Django e Gunicorn. O plano gratuito pode suspender por inatividade e não oferece disco persistente.
- **Neon:** PostgreSQL persistente. Usar a connection string pooled.
- **Cloudflare R2:** armazenamento privado e persistente dos arquivos canônicos de evidência.
- **Cloudflare Pages:** interface estática publicada a partir de `web/`.
- **GitHub Actions:** coletas agendadas gravadas no mesmo Neon e R2 de produção; backup lógico do PostgreSQL em workflow separado.

## Render

O arquivo `render.yaml` define o serviço `nexo-api`. O endereço esperado é
`https://nexo-api.onrender.com`; confirme o endereço efetivo após criar o serviço.

No Blueprint, configure `DATABASE_URL` com a connection string pooled do Neon. O serviço exige PostgreSQL e R2: `NEXO_REQUIRE_OBJECT_STORAGE=1` impede iniciar em produção sem o bucket e as credenciais S3 compatíveis.

Variáveis R2 exigidas no Render:
- `AWS_STORAGE_BUCKET_NAME`: nome do bucket privado.
- `AWS_S3_ENDPOINT_URL`: endpoint S3 da conta R2 (`https://<ACCOUNT_ID>.r2.cloudflarestorage.com`).
- `AWS_ACCESS_KEY_ID` e `AWS_SECRET_ACCESS_KEY`: credenciais de API do bucket, não a chave global da conta.
- `AWS_S3_REGION_NAME=auto`.

Não tornar o bucket público. Downloads de evidência passam pela API autenticada, que confere SHA-256 antes de responder.

Depois que o endereço do Cloudflare Pages for criado, configure no Render:
- `NEXO_CORS_ALLOWED_ORIGINS`: origem HTTPS exata do site Pages (sem caminho).
- `NEXO_CSRF_TRUSTED_ORIGINS`: a mesma origem HTTPS exata.

## Coletas persistentes (GitHub Actions)

O workflow `.github/workflows/live-public-sources.yml` não usa SQLite temporário: exige as credenciais abaixo e falha explicitamente se alguma estiver ausente. Configure em **Settings → Secrets and variables → Actions**:

- `NEXO_DATABASE_URL`: connection string pooled do mesmo Neon usado pela API.
- `NEXO_R2_BUCKET`: bucket privado de evidências.
- `NEXO_R2_ENDPOINT`: endpoint S3 da conta R2.
- `NEXO_R2_ACCESS_KEY_ID` e `NEXO_R2_SECRET_ACCESS_KEY`: credenciais de API limitadas ao bucket.

As coletas IBGE e PNCP passam a escrever no banco de produção e a arquivar os payloads no R2. A janela PNCP automatizada é móvel de 90 dias, com uma página por execução; isso é uma coleta incremental limitada, não cobertura integral do PNCP.

## Backup e recuperação

O workflow `.github/workflows/backup-production.yml` gera diariamente um dump lógico PostgreSQL comprimido, calcula SHA-256 e envia ambos a um bucket R2 privado. Configure os secrets `NEXO_DATABASE_URL`, `NEXO_R2_BACKUP_BUCKET`, `NEXO_R2_ENDPOINT`, `NEXO_R2_BACKUP_ACCESS_KEY_ID` e `NEXO_R2_BACKUP_SECRET_ACCESS_KEY`. Use credenciais dedicadas, com acesso somente ao bucket de backup. Configure uma regra de lifecycle no R2 para retenção (por exemplo, 30 cópias diárias e 12 mensais) e proteja o bucket contra exclusão acidental. A política não é criada pelo workflow.

Para restaurar, baixe `nexo.dump.gz` e `SHA256SUMS`, valide `sha256sum -c SHA256SUMS`, descomprima e execute `pg_restore --no-owner --no-acl --clean --if-exists --dbname=<DATABASE_URL_DE_RESTAURACAO> nexo.dump` em um banco isolado e vazio. Nunca faça teste de restauração sobre o banco de produção. Não considere o NEXO protegido contra perda de dados até que pelo menos uma restauração seja concluída e registrada. O bucket R2 de evidências e o bucket de backups devem ter permissões e políticas de retenção separadas.

## Cloudflare Pages

- Conecte o repositório GitHub.
- Branch de produção: `main`, somente depois de aprovar e integrar a preparação.
- Diretório raiz: `web`.
- Comando de build: vazio (HTML/CSS/JS estático).
- Diretório de saída: `.`.

O frontend aponta para `https://nexo-api.onrender.com/api`. Se o Render atribuir outro hostname, atualize a meta `nexo-api-base` nos três HTMLs.

## Critérios para declarar operação

1. Neon, Render, R2 e Pages criados e conectados com credenciais fora do Git.
2. Health check, HTTPS, login/logout e permissões validados no endereço público.
3. Upload/download de evidência no R2 validado com verificação SHA-256.
4. Coletas agendadas confirmadas no banco persistente, após uma segunda execução.
5. Backup remoto concluído e restauração testada em banco isolado.
6. Primeiro administrador criado por procedimento seguro; nunca commitar senha.
7. Perfis, grafo, casos, alertas, exportação PDF e fluxos de revisão testados no ambiente publicado.
8. Cada conector oficial homologado com limites, paginação, atualização, proveniência e interpretação documentados.

**Esta configuração não cria serviços nem comprova publicação.** Não declarar operação enquanto os critérios acima não tiverem evidência de execução.
