# NEXO API

Backend inicial em Django REST Framework. Nesta etapa, o núcleo registra fontes públicas, execuções de coleta e metadados de evidências. Ainda não existem conectores externos ativos.

## Executar localmente sem Docker

Requer Python 3.12.

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

A API estará em `http://127.0.0.1:8000/api/`.

## Executar com PostgreSQL via Docker

Na raiz do repositório:

```powershell
docker compose up --build
```

A API ficará em `http://localhost:8000/api/`; PostgreSQL ficará exposto na porta local 5433.

## Endpoints iniciais

- `GET /api/health/` — estado da aplicação e conexão com banco.
- `GET /api/sources/` — fontes cadastradas.
- `POST /api/sources/` — cadastrar fonte (marcação de termos revisados é responsabilidade administrativa).
- `GET /api/ingestion-runs/` — histórico de coletas.
- `GET /api/evidence/` — metadados de evidências preservadas.

O endpoint de saúde é público e não expõe dados. Os demais usam autenticação de leitura/gravação conforme as permissões padrão do DRF: leitura pública e escrita autenticada. Antes de qualquer ambiente público, revisar política de acesso, CORS, CSRF, segredos, HTTPS e permissões.

## Limite importante

A API não baixa nem coleta dados de terceiros nesta versão. O cadastro de uma fonte não autoriza sua coleta. Cada conector exigirá avaliação de documentação, termos, limites, finalidade e qualidade dos dados.
