# NEXO API e coletores

Backend em Django REST Framework para catálogo de fontes, execuções de ingestão, evidências e território nacional.

## Requisitos

- Python 3.12
- Acesso à internet para executar coletores
- SQLite para desenvolvimento; PostgreSQL recomendado para ambiente compartilhado
- Chave da API do Portal da Transparência da CGU para o coletor de PEPs

## Instalação local (PowerShell)

Na raiz do repositório:

```powershell
cd .\backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py check
python manage.py test
```

Edite `.env` e configure `PORTAL_TRANSPARENCIA_API_KEY` somente se for executar o coletor da CGU. Nunca envie esse arquivo ao Git.

## Executar a API

```powershell
python manage.py runserver 8001
```

- `GET /api/health/` — health check técnico, público.
- `GET /api/pncp/contracts/?page=1&page_size=20` — consulta somente evidências de contratos PNCP já coletadas; público e somente leitura.
- `/api/sources/`, `/api/ingestion-runs/`, `/api/evidence/` — endpoints administrativos protegidos por autenticação.

## Coletores disponíveis

### Território IBGE

```powershell
python manage.py coletar_ibge
```

Importa as 27 unidades da federação e os municípios publicados pelo serviço oficial do IBGE, relacionando cada município à sua UF por código IBGE. A execução é idempotente: atualiza os cadastros e não duplica evidências com o mesmo hash.

### Contratos PNCP

```powershell
python manage.py coletar_pncp --help
```

Exemplo de coleta limitada (datas no formato AAAAMMDD):

```powershell
python manage.py coletar_pncp --data-inicial 20261201 --data-final 20261202 --pagina-inicial 1 --max-paginas 1 --tamanho-pagina 10
```

### Pessoas Expostas Politicamente — CGU

Obtenha a chave por meio do Portal da Transparência e configure-a no `.env`. O coletor exige um filtro de função:

```powershell
python manage.py coletar_peps_cgu --descricao-funcao "Presidente" --pagina-inicial 1 --max-paginas 1
```

O endpoint de PEPs exige filtros e não equivale a uma relação completa de todos os servidores ou ocupantes de cargos públicos. O filtro "Presidente" é apenas um recorte de teste, não uma coleta nacional completa.

## Evidências e integridade

Cada registro coletado é armazenado como metadado JSON e recebe SHA-256 sobre uma representação JSON canônica. Esse hash permite detectar alteração do conteúdo canônico armazenado, mas não é hash dos bytes HTTP originais e, isoladamente, não comprova autoria ou veracidade. A preservação de arquivos/respostas brutas em armazenamento imutável é uma etapa operacional futura.

## Segurança

- Não versione `.env`, chaves ou credenciais.
- Não consulte endpoints restritos da CGU nem tente reidentificar documentos pessoais mascarados.
- Respeite termos, documentação, limites e disponibilidade das fontes.
- A API de contratos é pública e somente leitura; os demais endpoints exigem autenticação.
- Antes de publicar o serviço, configure `NEXO_SECRET_KEY`, `NEXO_DEBUG=0`, hosts, HTTPS, CORS, CSRF, banco gerenciado, backups, monitoramento e política de acesso.
