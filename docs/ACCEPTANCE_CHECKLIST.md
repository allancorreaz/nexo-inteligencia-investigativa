# Critérios de aceite e pendências operacionais do NEXO

Este documento distingue implementação, validação automatizada, implantação em ambiente gratuito e aceite operacional. Um item não é concluído apenas porque existe código para ele.

## A. Qualidade de software

- [x] Backend Django passa em `manage.py check`.
- [x] Migrações sincronizadas e aplicadas em CI.
- [x] Módulos Python compilam com `compileall`.
- [x] Sintaxe JavaScript e PowerShell validada.
- [x] `manage.py check --deploy` executado com configuração de produção no CI; resta uma advertência opcional de HSTS preload.
- [x] 136 testes passaram em SQLite no workflow #232, commit `464f41e8cbf4ea1fbdce6d1827d80cf9b28fbd8e`.
- [x] 136 testes passaram em PostgreSQL 16 no workflow #232, mesmo commit.
- [x] Imagem Docker de produção construída no workflow #125, mesmo commit.
- [x] Stack Docker com PostgreSQL, backup e restauração de banco/mídia exercitados no CI (workflow #125).
- [x] Configuração Nginx validada no CI.
- [x] Workflows finais de backend e produção executados com sucesso antes do merge; PR #62 integrada à `main`.
- [x] Corrigido o health check para não consumir o limite anônimo de 60 requisições/hora; o teste de regressão com 65 chamadas passou e o novo deploy Render ficou live com respostas HTTP 200 repetidas. Os últimos ajustes de deduplicação e preservação de vínculos ocorreram depois da execução #222/#115.

## B. Funcionalidades implementadas

- [x] Catálogo de fontes e conectores para PNCP, IBGE, CGU, TCE-RJ, Receita Federal/QSA, TSE e Câmara.
- [x] Evidências canônicas com SHA-256 e download autenticado com verificação.
- [x] Entidades, identificadores, relacionamentos tipados e resolução de identidade com revisão humana.
- [x] Regras analíticas descritivas, alertas e fluxo de revisão auditável.
- [x] Casos investigativos, notas, eventos, perfis, grafo e dossiê PDF.
- [x] Interface web autenticada implementada.
- [x] Scripts de coleta, configuração Docker, backup e restauração documentados.
- [x] As evidências atuais estão armazenadas como JSONB no PostgreSQL; a consulta de produção encontrou todos os registros com chave `postgres-jsonb:`. O backup do banco inclui esses conteúdos.

## C. Homologação das fontes externas

- [x] Coleta real IBGE concluída no workflow #9: 5.598 registros territoriais lidos.
- [ ] Coleta real PNCP no workflow #9: etapa de coleta ainda estava em andamento na última consulta; uma execução anterior foi encerrada por interrupção administrativa.
- [ ] Confirmar persistência, hashes, deduplicação e análise após o término da coleta PNCP.
- [ ] Validar individualmente os 40 endpoints TCE-RJ: parâmetros, paginação, semântica, cobertura e datas.
- [ ] Executar amostras reais dos conectores CGU com chave válida.
- [ ] Validar arquivos oficiais da Câmara e do TSE por competência/ano.
- [ ] Validar importação seletiva do QSA com ZIP oficial.
- [ ] Registrar termos, licenças, limites, frequência e lacunas de cada fonte no catálogo.
- [ ] Revisar formalmente os termos de uso: a consulta anterior indicou `terms_reviewed=false` nas fontes ativas.
- [ ] Situação observada no banco: 16 fontes cadastradas, 5 ativas e 11 em preparação. "Ativa" não significa homologação integral de todos os endpoints ou cobertura nacional.

## D. Implantação e operação atuais

- [x] API Django publicada no Render: https://nexo-api-gze0.onrender.com
- [x] PostgreSQL 16 gerenciado no Neon, região São Paulo.
- [x] Health check da API respondeu HTTP 200 nos logs recentes do Render.
- [x] Interface estática publicada no Render: https://nexo-dashboard-6e1c.onrender.com
- [x] Segredos de conexão e configuração de aplicação presentes nos ambientes Render/GitHub Actions; valores não são documentados neste repositório.
- [x] Workflow de backup automatizado após releases do backend e diariamente, com artefato GPG criptografado, SHA-256 e retenção de 30 dias. Backup #49052683488 concluído em 13/12/2026: artefato criptografado de 38.700.375 bytes, expira em 12/01/2027.
- [x] Artefatos antigos sem criptografia removidos do repositório público; lista de artefatos conferida: apenas backups com prefixo `nexo-postgres-backup-encrypted-` permanecem.
- [x] Checksum do artefato atual validado, GPG descriptografado com a chave privada correspondente e arquivo PostgreSQL custom-format confirmado; `pg_restore --list` passou no workflow.
- [ ] Responsável operacional deve baixar e guardar a chave privada fora do repositório, em local protegido. Perder a chave impede restaurar os backups.
- [ ] Validar a interface no navegador e concluir o fluxo ponta a ponta (login, dashboard, pesquisa, perfil, grafo, caso, revisão e PDF).
- [ ] Confirmar login real do administrador já cadastrado. A conta existe, mas a consulta anterior não mostrava login concluído; não redefinir credenciais automaticamente.
- [ ] Validar cookies, CSRF, CORS, hosts e permissões com sessão real do usuário.
- [ ] Executar teste de restauração do backup do ambiente hospedado em banco isolado e documentar o resultado. O teste atual do CI restaura um ambiente Docker descartável, não o Neon de produção.
- [ ] Configurar cópia de backup externa e independente, com retenção além dos 30 dias do artefato GitHub.
- [ ] Definir monitoramento operacional e alertas de indisponibilidade, falha de coleta, limite de banco e armazenamento.
- [ ] Resolver e documentar execuções de coleta que permaneçam em estado `running`; na última consulta havia cinco execuções nesse estado.
- [ ] Definir domínio próprio, política de acesso, responsável operacional e plano de resposta a incidentes.
- [ ] Registrar aceite operacional.

## E. Limites conhecidos

- Cobertura subnacional não é nacional: há conector específico do TCE-RJ, não conectores equivalentes para todos os tribunais de contas, estados e municípios.
- Os 40 endpoints TCE-RJ ainda dependem de homologação individual.
- QSA é importado seletivamente de ZIP oficial; download automático mensal não está implementado.
- O arquivo preservado é uma representação JSON canônica dos campos selecionados, não captura byte a byte da resposta HTTP ou do documento original.
- SHA-256 detecta alteração na representação armazenada, mas não prova autoria ou veracidade da fonte.
- Identidade exige identificadores oficiais e revisão humana; não há fusão automática de pessoas por nome.
- Alertas e regras são descritivos; não determinam fraude, irregularidade ou culpa.
- Render e Neon estão em planos gratuitos. São suficientes para validação/MVP, mas não asseguram disponibilidade, capacidade ou continuidade operacional de produção.
- A composição Docker é uma opção documentada e validada em CI; ela não é a infraestrutura atualmente publicada.

## Definição de pronto

O NEXO poderá ser declarado pronto para operação quando a PR #61 estiver validada e integrada, as coletas aplicáveis tiverem resultados conferidos, o fluxo autenticado estiver validado no ambiente hospedado, e os controles de backup/restauração, monitoramento, segurança e aceite operacional estiverem concluídos. A expansão de cobertura nacional deve ser tratada como evolução de produto separada.
