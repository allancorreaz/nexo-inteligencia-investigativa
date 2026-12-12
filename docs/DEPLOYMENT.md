# Implantação de produção

## Arquitetura

A composição de produção usa:
- PostgreSQL 16 com volume persistente.
- Django REST Framework servido por Gunicorn.
- Nginx para arquivos estáticos, frontend e proxy para API/Admin.
- Volume persistente privado para arquivos de evidência.
- Endpoint autenticado de download com verificação SHA-256; o diretório de mídia não é exposto pelo Nginx.

O arquivo de composição de produção é separado do ambiente de desenvolvimento: `docker-compose.production.yml`.

## Pré-requisitos

- Docker Engine e Docker Compose v2.
- Domínio configurado para apontar a um proxy TLS/reverse proxy.
- Volume persistente e backup externo para PostgreSQL e arquivos de evidência.
- Segredos gerados especificamente para produção.

## Configuração

1. Copie `.env.production.example` para `.env.production`.
2. Defina `POSTGRES_PASSWORD`, `DATABASE_URL` com a mesma senha e uma `NEXO_SECRET_KEY` aleatória longa. Prefira senha de banco com caracteres URL-safe para evitar erros de codificação na DSN.
3. Substitua `nexo.example.com` pelo domínio real em `NEXO_ALLOWED_HOSTS`, `NEXO_CORS_ALLOWED_ORIGINS` e `NEXO_CSRF_TRUSTED_ORIGINS`.
4. Configure `PORTAL_TRANSPARENCIA_API_KEY` se os conectores CGU forem utilizados.
5. Não versione `.env.production`.

## Inicialização

Na raiz do repositório:

```powershell
docker compose --env-file .env.production -f docker-compose.production.yml config
docker compose --env-file .env.production -f docker-compose.production.yml up -d --build
docker compose --env-file .env.production -f docker-compose.production.yml ps
```

O backend aplica migrações e executa `collectstatic` antes de iniciar o Gunicorn. O Nginx fica disponível localmente em `http://127.0.0.1:8088`; encaminhe esse endereço por um proxy TLS com certificado válido. O proxy TLS deve encaminhar o cabeçalho `X-Forwarded-Proto: https` ao Nginx, que o repassa ao Django. Sem esse cabeçalho, a proteção de redirecionamento HTTPS pode gerar redirecionamentos incorretos.

Crie o primeiro administrador interativamente:

```bash
docker compose --env-file .env.production -f docker-compose.production.yml exec backend python manage.py createsuperuser
```

Use essa conta para entrar na interface e administrar fontes, casos e revisões. Não habilite cadastro público de usuários sem implementar e avaliar um fluxo próprio de autorização.

A porta do PostgreSQL e a porta do backend não são publicadas no host. O Nginx escuta somente em loopback. Exponha publicamente apenas o proxy TLS.

## Segurança e operação

- `NEXO_DEBUG=0` é obrigatório; o Django rejeita a chave secreta padrão nesse modo.
- Cookies seguros, redirecionamento HTTPS e HSTS são configuráveis no arquivo de ambiente.
- O volume `evidence_media` não é servido como diretório público. Arquivos são entregues somente pelo endpoint autenticado, após verificação do SHA-256.
- Faça backup consistente do volume PostgreSQL e do volume de evidências; teste restauração periodicamente.
- Restrinja acesso ao Docker host, aos arquivos de ambiente e aos backups.
- Configure monitoramento de disponibilidade, espaço em disco e falhas de coleta.
- Execute as coletas de dados por agendador controlado, com credenciais e limites adequados.
- Para múltiplas réplicas, execute migrações como etapa de release única, não em cada réplica simultaneamente.
- O NEXO não inclui certificado TLS nem gerencia DNS; isso deve ser provido pelo proxy TLS/infraestrutura de hospedagem.

## Atualizações

```powershell
git pull origin main
docker compose --env-file .env.production -f docker-compose.production.yml up -d --build
```

Antes de atualizar, faça backup do banco e dos arquivos de evidência. Não remova volumes com `docker compose down -v`.


## Backups

O script scripts/backup-nexo.sh gera um backup PostgreSQL em formato custom, um arquivo compactado do volume de evidências e um manifesto SHA-256. Execute no host Docker após configurar .env.production:

```bash
chmod +x scripts/backup-nexo.sh
./scripts/backup-nexo.sh
```

Por padrão, os backups ficam em backups/ com diretório UTC por execução. Para outro destino, defina NEXO_BACKUP_DIR antes de executar. O script não apaga backups antigos. Copie os diretórios para armazenamento externo criptografado, com controle de acesso e retenção. Em host Linux, uma execução diária pode ser agendada pelo cron, por exemplo: `0 2 * * * cd /opt/nexo && ./scripts/backup-nexo.sh >> /var/log/nexo-backup.log 2>&1`. O arquivo .env.production contém segredos e deve ser guardado separadamente em cofre de segredos; não o inclua no backup comum.

O manifesto SHA256SUMS permite verificar integridade dos artefatos antes da restauração. A rotina de backup não substitui teste periódico de restauração em ambiente isolado. Restaure primeiro PostgreSQL e volume de evidências, depois inicie o backend e valide dashboard, downloads e histórico de coletas.

Para restaurar um backup, primeiro teste o procedimento em ambiente isolado. O script de restauração verifica o manifesto SHA-256 e exige confirmação digitada porque substitui o banco e o conteúdo atual do volume de evidências:

```bash
chmod +x scripts/restore-nexo.sh
./scripts/restore-nexo.sh --confirm backups/AAAAMMDDTHHMMSSZ
```

A restauração interrompe frontend/backend, recria o banco PostgreSQL, restaura o dump, substitui o conteúdo do volume de evidências e reinicia os serviços. Não execute em produção sem janela de manutenção, backup atual e autorização explícita.
