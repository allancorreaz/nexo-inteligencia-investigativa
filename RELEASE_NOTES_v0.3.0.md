# NEXO v0.3.0 — Assistente local com Ollama

## Novidades

- Assistente investigativo local via Ollama: endpoint autenticado `POST /api/ai/assistant/` que responde perguntas sobre uma entidade ou caso usando apenas o contexto documentado (identificadores, relações e alertas com fonte, URL e SHA-256 da evidência).
- Regras de uso responsável embutidas: cita evidências, não acusa, correlação não é prova, admite quando não sabe e nunca lê o payload bruto das evidências.
- Desligado por padrão (`NEXO_OLLAMA_ENABLED=1` para ligar), modelo padrão `llama3.1:8b`, cliente só com biblioteca padrão do Python, sem dependência nova.
- Documentação completa em `docs/OLLAMA.md`, incluindo o limite de que a feature é local: no deploy hospedado, o Ollama do notebook não é alcançável e o endpoint responde 503.

## Validação

- Suíte completa verde: 151 testes (144 anteriores + 7 novos do assistente).
- Testes cobrem habilitado, desabilitado, Ollama indisponível, ausência de autenticação, pergunta ausente, entidade inexistente e garantia de que o payload bruto não entra no contexto.

## Direção

- Uso pessoal e de portfólio, com dados reais de fontes públicas oficiais.
- Banco de produção em migração do Neon para o Prisma Postgres; ambiente local segue como base de investigação com IA privada, sem enviar dados para a nuvem.
