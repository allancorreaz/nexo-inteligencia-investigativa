# Implantação do NEXO — Render + Neon + Cloudflare Pages

Esta configuração prepara o NEXO para implantação sem armazenar credenciais no repositório.

## Arquitetura

- **Render:** API Django, Gunicorn e migrações.
- **Neon:** PostgreSQL persistente; não usar o PostgreSQL gratuito temporário do Render.
- **Cloudflare Pages:** interface estática, com diretório de publicação `web/`.
- **GitHub Actions:** coletas automatizadas independentes do ciclo de vida do serviço web.

## Render

O arquivo `render.yaml` define o serviço `nexo-api`. O endereço esperado é
`https://nexo-api.onrender.com`; confirme o endereço efetivo após criar o serviço.

Ao configurar o Blueprint, informe a variável `DATABASE_URL` com a connection string pooled do Neon. O valor é solicitado fora do Git e não deve ser commitado. O serviço exige PostgreSQL; SQLite não é adequado para esta implantação.

Depois que o endereço do Cloudflare Pages for criado, configure no Render:

- `NEXO_CORS_ALLOWED_ORIGINS`: origem HTTPS exata do site Pages (sem caminho).
- `NEXO_CSRF_TRUSTED_ORIGINS`: a mesma origem HTTPS exata.

O serviço gratuito do Render pode suspender por inatividade e iniciar com atraso. Seu filesystem é efêmero. Portanto, banco e arquivos persistentes não podem depender do disco local do serviço. O NEXO deve usar Neon para o banco; evidências e backups precisam de armazenamento externo persistente antes de uso operacional.

## Cloudflare Pages

- Conecte o repositório GitHub.
- Branch de produção: `main` (somente depois de aprovar e integrar esta preparação).
- Diretório raiz: `web`.
- Comando de build: vazio (site HTML/CSS/JS estático).
- Diretório de saída: `.`.

O frontend já aponta para `https://nexo-api.onrender.com/api`. Se o Render atribuir outro hostname, atualize a meta `nexo-api-base` nos três HTMLs.

## Antes de declarar operação

1. Confirmar hostname real da API e deploy bem-sucedido.
2. Configurar Neon e as origens CORS/CSRF.
3. Criar o primeiro usuário administrador por procedimento seguro fora do repositório.
4. Validar HTTPS, health check, login/logout, permissões, consultas, perfis, grafo e geração de PDF.
5. Validar backup externo e restauração.
6. Executar e documentar homologação das fontes externas.

**Atenção:** este arquivo prepara a infraestrutura como código; não cria serviços, não conecta contas e não comprova que a aplicação está publicada.
