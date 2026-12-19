# NEXO local com Ollama e frontend React

Passo a passo no Windows (PowerShell). **Um comando por vez**, apertando Enter e esperando terminar.

## Pré-requisitos

- Python 3.12, Node.js 20+ e Ollama instalados
- Modelo baixado (uma vez só):

```powershell
ollama pull llama3.1:8b
```

## Subir tudo (backend + frontend + Ollama)

Na pasta do projeto:

```powershell
cd C:\projetos\nexo-inteligencia-investigativa
```

```powershell
git pull
```

```powershell
.\scripts\iniciar-nexo-local.ps1
```

O script instala dependências, migra o banco, cadastra as fontes, confere o Ollama,
sobe o backend em `http://127.0.0.1:8010` e o frontend React em `http://127.0.0.1:5173`.

Abra no navegador:

```text
http://127.0.0.1:5173
```

## Primeira vez: criar seu usuário local

Em **outra janela** do PowerShell (a primeira fica ocupada com os servidores):

```powershell
cd C:\projetos\nexo-inteligencia-investigativa\backend
```

```powershell
.venv\Scripts\python.exe manage.py createsuperuser
```

## Coletar dados reais locais

Ainda na pasta `backend`, um comando por vez:

```powershell
.venv\Scripts\python.exe manage.py coletar_ibge
```

```powershell
.venv\Scripts\python.exe manage.py coletar_senado
```

```powershell
.venv\Scripts\python.exe manage.py coletar_camara_deputados --ano 2026 --uf RJ --max-deputados 46 --max-paginas-despesas 2 --include-proposicoes
```

Ou suba já coletando:

```powershell
.\scripts\iniciar-nexo-local.ps1 -Coletar
```

## Usar o assistente Ollama

No frontend local, entre com seu usuário e use o painel
**Assistente investigativo (Ollama local)**. Cole o ID de uma entidade ou caso
para dar contexto; sem contexto, ele se recusa a inventar — é o comportamento esperado.

## Problemas comuns

- **Porta ocupada/permissão**: feche o processo que usa 8010/5173 ou troque a porta do backend no script.
- **Ollama não respondeu**: abra o aplicativo Ollama e rode o script de novo.
- **Tela sem dados**: você está sem sessão; clique em **Entrar**. Dados só aparecem após login e coleta.
- **Frontend antigo**: o `web/` continua no repo como fallback; o novo é `frontend/` (React + TypeScript + Tailwind + shadcn/ui).
