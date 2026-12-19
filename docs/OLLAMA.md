# Assistente local com Ollama

O NEXO tem um assistente investigativo opcional que roda **100% localmente**
via [Ollama](https://ollama.com): nenhum dado sai da máquina do operador.
Ele responde perguntas usando, quando informado, um contexto resumido e
limitado de uma entidade ou de um caso (nome, identificadores oficiais,
relações e alertas recentes com referência de fonte/URL/hash). O payload
bruto das evidências nunca é enviado ao modelo.

> **Aviso — feature local:** o Ollama roda no seu notebook/PC. Um deploy
> remoto (ex.: Render) **não alcança** o Ollama da sua máquina, então no
> ambiente publicado o assistente fica desabilitado e o endpoint responde
> `503`. Para usar o assistente, rode o backend localmente, na mesma
> máquina (ou rede) do Ollama.

## Pré-requisitos

1. Instale o Ollama: https://ollama.com/download
2. Baixe um modelo (o padrão do NEXO é o `llama3.1:8b`):

   ```bash
   ollama pull llama3.1:8b
   ```

   Modelos menores (ex.: `llama3.2:3b`) funcionam em máquinas mais fracas,
   com qualidade menor. Para trocar, ajuste `NEXO_OLLAMA_MODEL`.

3. Confirme que o Ollama está respondendo:

   ```bash
   curl http://127.0.0.1:11434/api/tags
   ```

## Configuração (variáveis de ambiente)

No `backend/.env` (veja `backend/.env.example`):

```dotenv
NEXO_OLLAMA_ENABLED=1
NEXO_OLLAMA_BASE_URL=http://127.0.0.1:11434
NEXO_OLLAMA_MODEL=llama3.1:8b
NEXO_OLLAMA_TIMEOUT_SECONDS=120
```

| Variável | Padrão | Descrição |
|---|---|---|
| `NEXO_OLLAMA_ENABLED` | `0` (desligado) | `1`/`true`/`yes` liga o assistente |
| `NEXO_OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Endereço do Ollama |
| `NEXO_OLLAMA_MODEL` | `llama3.1:8b` | Modelo usado no chat |
| `NEXO_OLLAMA_TIMEOUT_SECONDS` | `120` | Timeout da chamada ao modelo (a primeira resposta pode demorar enquanto o modelo carrega) |

## Rodando localmente

```bash
cd backend
# venv já criado e dependências instaladas (ver README)
python manage.py migrate
python manage.py runserver 8001
```

## Uso da API

Endpoint autenticado (token ou sessão), igual ao restante da API:

```http
POST /api/ai/assistant/
Content-Type: application/json
Authorization: Token <seu-token>

{
  "question": "Resuma o que se sabe sobre esta empresa e cite as fontes.",
  "entity_id": "<uuid-da-entidade>"
}
```

- `question` (obrigatório): a pergunta, até 4.000 caracteres.
- `entity_id` (opcional): UUID de uma entidade — monta o contexto dela.
- `case_id` (opcional): UUID de um caso investigativo — monta o contexto
  do caso. Pode ser combinado com `entity_id`.

Resposta `200`:

```json
{
  "answer": "…texto do modelo, citando as evidências do contexto…",
  "model": "llama3.1:8b",
  "context": {"entity_id": "…", "case_id": null}
}
```

Erros:

- `400` — pergunta ausente/longa demais ou UUID inválido.
- `401`/`403` — sem autenticação.
- `404` — entidade ou caso não encontrado.
- `503` — assistente desabilitado neste ambiente ou Ollama indisponível
  (não está rodando / modelo não baixado). A mensagem não expõe detalhes
  internos.

Exemplo com `curl` (backend local na porta 8001):

```bash
curl -X POST http://127.0.0.1:8001/api/ai/assistant/ \
  -H "Authorization: Token <seu-token>" \
  -H "Content-Type: application/json" \
  -d '{"question": "Quais relações documentadas existem aqui?", "entity_id": "<uuid>"}'
```

## Limites e uso responsável

- O assistente só pode usar o contexto fornecido; o prompt de sistema
  manda ele dizer quando não sabe, citar evidências e nunca acusar —
  correlação não é prova. Ainda assim, **toda resposta é hipótese para
  revisão humana**: confira as fontes citadas antes de usar qualquer
  afirmação.
- O contexto é resumido e limitado (identificadores, relações e alertas
  recentes, referências de evidência). Sem entidade/caso, ele responde
  apenas que não há base no contexto.
- Modelos locais pequenos erram mais que modelos grandes: trate a saída
  como rascunho de análise, não como conclusão.
