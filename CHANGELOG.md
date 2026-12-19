# Changelog

Todas as mudanças relevantes do NEXO são registradas aqui. Datas em UTC.

## v0.3.0 — 2026-12-19

- Assistente investigativo local com Ollama: endpoint autenticado `POST /api/ai/assistant/`, desligado por padrão, contexto limitado a dados documentados com fonte e SHA-256, sem payload bruto de evidências.
- Documentação em `docs/OLLAMA.md` e notas em `RELEASE_NOTES_v0.3.0.md`.
- Suíte completa: 151 testes aprovados.

## Em preparação — v0.2.1 (ainda não publicada)

- Health check passa a responder HTTP 503 quando o banco de dados está indisponível, permitindo que o Docker detecte degradação real.
- Teste automatizado específico para indisponibilidade do banco.
- Coleta PNCP bem-sucedida agora marca a fonte como ativa e atualiza `last_success_at`, com teste de regressão.
- Rotina PowerShell agora executa também o cruzamento TSE/PNCP e permite importar QSA seletivo por arquivos, CNPJ-base e competência.
- Rotina TCE-RJ ampliada passa a percorrer também os dois endpoints de penalidades e ressarcimento, completando os 40 endpoints declarados.
- CI de produção sobe o stack Docker com PostgreSQL 16, executa backup/restauração e verifica a recuperação de uma evidência e seu arquivo de mídia.
- Pipeline backend reforçado com compilação de todos os módulos Python e `manage.py check --deploy`.
- Integração automatizada com PostgreSQL 16, além da suíte SQLite.
- Pipeline de contêiner de produção acionado por qualquer alteração no backend.
- Identidade visual da interface atualizada para grafite e sálvia, reduzindo a dependência de tons azuis e violetas.
- Metadados visuais e versão exibida alinhados à release publicada v0.2.0.
- Documentação da suíte de testes atualizada com os cenários e limites reais de validação.
- Pipeline executa 124 testes em SQLite e os mesmos 124 testes em PostgreSQL 16; ambos aprovados.
- Documentação de arquitetura, cobertura de fontes e execução local revisada para refletir a implementação real e suas limitações.
- Workflow diário e manual de smoke tests contra APIs oficiais do IBGE e PNCP adicionado; homologação depende da primeira execução real.

## v0.2.0 — 2026-12-12

### Primeira ingestão funcional do NEXO

- Coletor da API pública de consulta do PNCP.
- Consulta paginada de contratos por período.
- Persistência de registros como evidências com SHA-256.
- Registro das execuções em `IngestionRun`.
- Cadastro automático da fonte PNCP.
- Tratamento de erros HTTP, conexão e respostas JSON inválidas.

### Validação registrada na release

- Coleta real de 10 contratos do PNCP.
- 10 evidências persistidas no banco local.
- 10 hashes SHA-256 válidos e únicos.
- Execução registrada com status `succeeded`.
- Verificação do Django sem erros.

### Limitações da release

- Coleta sob demanda.
- Limite de até 10 páginas por execução.
- Banco SQLite no ambiente local de desenvolvimento.
- Sem armazenamento externo dos documentos originais ou agendamento automático.
