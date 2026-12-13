# NEXO — auditoria de entrega e critérios de aceite

**Atualização:** 13/12/2026  
**Escopo desta etapa:** backend, banco, coletores, automações, segurança, backup e infraestrutura. O frontend permanece congelado até o aceite funcional do backend.

Este documento diferencia código implementado, validação automatizada, execução real em produção e pendências externas. Uma fonte cadastrada ou um deploy ativo não significam, por si só, homologação integral.

## Atualização operacional — 13/12/2026, 14:48 UTC

Esta atualização prevalece sobre valores anteriores deste checklist quando houver divergência.

- **Neon — estado confirmado pela API de gerenciamento:** branch production permanece ready, mas o compute está idle e consta como suspenso desde 13:36 UTC de 13/12. Não foi executado SQL de produção após a suspensão.
- **Armazenamento:** tamanho lógico atual informado pelo Neon: 930.414.592 bytes (aprox. 887 MiB), contra limite de 1 GiB. Snapshot manual snap-restless-queen-b6dmiw5p, criado às 13:37 UTC, preserva o estado pré-recuperação.
- **Transferência:** consumo informado no período 01/12/2026–01/01/2027: 10.027.980.330 bytes. O limite mensal Free informado para o projeto é 5 GB. O valor de transferência, e não o limite lógico de armazenamento, é o bloqueio imediato.
- **Neon Object Storage:** consulta de disponibilidade confirmou que não é oferecido na região aws-sa-east-1. A ferramenta informa suporte apenas em aws-us-east-2, aws-us-east-1, aws-eu-central-1 e aws-ap-southeast-1. Nenhum bucket foi criado.
- **Frontend:** corrigido checkApiHealth() para diferenciar liveness da API e readiness do PostgreSQL. A interface agora não interpreta database: not_checked do endpoint de liveness como falha da API. Commit 7baec55716a2cb28683bd501308e19520d042f68; deploy Render dep-dcfaurm7bikc73a7vu9g foi live.
- **Monitor operacional:** workflow atualizado para continuar validando liveness, autenticação e headers de segurança quando o banco estiver indisponível; as consultas de capacidade/ingestões são ignoradas apenas quando readiness retorna 503. Commit 6a6caabc8a03646b84933283d24db2de2017e232; CI de backend e integração PostgreSQL 49123349921 passou.
- **Readiness e segurança:** endpoint público /api/health/ready/ deixou de retornar a exceção bruta do driver PostgreSQL, evitando exposição de detalhes internos. Teste de regressão acrescentado. Commits 8f550931e09ec7aae6628a555a7b54125abff4b6 e a6f2aeea50f59af2f354fabbc060941dcecb3e15.
- **Validação automatizada:** CI de frontend/monitor e suíte PostgreSQL passaram nos runs 49123345137, 49123349921, 49123433071, 49123438304 e 49123448734; validação de container de produção 49123448693 passou. O deploy Render do último commit de limpeza do endpoint ainda estava em andamento no momento desta atualização.
- **Redução de egress:** /api/evidence/ não carrega nem serializa mais o JSON bruto metadata na listagem; os dados canônicos continuam preservados no PostgreSQL. Commit fcfd8de2b16463bbe0cf28120a18f074c5ea7b9b.
- **Auditoria de armazenamento:** comando auditar_armazenamento --json foi adicionado e é somente leitura. Ainda não foi executado contra produção, pois o compute está suspenso.
- **Backup:** o último dump criptografado conhecido continua sendo nexo-postgres-backup-encrypted-49115863027, com checksum SHA-256 registrado acima. O teste de restauração desse artefato real segue pendente da chave privada GPG mantida fora do GitHub e de um banco isolado.
- **Política de custo:** nenhum upgrade, recurso pago, cobrança excedente ou cartão foi habilitado. A coleta e o backup de produção permanecem condicionados às variáveis de controle dos workflows.
- **Limitação de validação externa:** chamadas diretas HTTP a partir do ambiente de execução desta sessão falharam por indisponibilidade de DNS. Logs do Render confirmam healthcheck de liveness HTTP 200; login autenticado e readiness de produção ainda precisam de validação externa após a reativação do Neon.

## 1. Estado atual observado

### Infraestrutura

- **API Render:** `nexo-api-gze0`, serviço `srv-dcet96utlv9c73bl4i40`, https://nexo-api-gze0.onrender.com, plano Free, região Oregon. Deploy mais recente `dep-dcfav8bt0ekc73f3j8i0` (commit `a6f2aeea50f59af2f354fabbc060941dcecb3e15`) está `live`; `/api/health/` responde HTTP 200 como liveness sem depender do banco. `NEXO_ALLOW_DB_OFFLINE_START=1` evita loop de reinicialização; migrações/bootstrap são pulados somente quando a conexão falha. `/api/health/ready/` verifica PostgreSQL e retorna 503 quando indisponível. A API permanece em modo degradado até o Neon reativar.
- **Frontend Render:** `nexo-dashboard-6e1c`, serviço `srv-dceu1rvf3r2c73f211mg`, https://nexo-dashboard-6e1c.onrender.com. Deploy mais recente `dep-dcfav9qu0lps73e59o70` está `live`; a interface diferencia liveness da API e readiness do banco.
- **Banco Neon:** projeto `silent-dream-15247797`, PostgreSQL 16, branch `production`, região `aws-sa-east-1` (São Paulo).
- **Capacidade Neon:** último estado de gerenciamento antes da suspensão: branch lógico 930.414.592 bytes (aprox. 887 MiB; 86,7% de 1 GiB). A tabela `core_evidence` ocupa aproximadamente 812 MiB. **A causa da suspensão não foi storage:** o projeto consumiu 10.027.980.330 bytes de transferência de rede reportada pelo projeto, acima dos 5 GB mensais do Free.
- **Armazenamento de evidências:** os payloads canônicos são persistidos em JSONB no PostgreSQL, com SHA-256. Isso é durável, mas pressiona a cota do banco. Neon Object Storage não está disponível na região atual; armazenamento externo compatível com S3 (por exemplo, R2) ou migração regional precisa ser planejado antes de ampliar muito o volume.
- **Regiões diferentes:** API Render em Oregon e banco Neon em São Paulo; a latência inter-regional deve ser medida antes de escalar.
- **Execução de coletas:** GitHub Actions; não há worker, fila ou Redis/Key Value provisionado no Render.
- **Planos:** Render e Neon estão em planos gratuitos. O ambiente serve para validação/MVP, sem SLA ou garantia de alta disponibilidade. Nenhum recurso pago foi criado.

### Dados atuais no Neon

Última consulta direta ao banco:

| Indicador | Quantidade |
|---|---:|
| Evidências | 350.240 |
| Entidades | 23.320 |
| Relacionamentos | 13.804 |
| Papéis públicos | 7.575 |
| Alertas | 12 |
| Estados | 27 |
| Municípios | 5.571 |
| Fontes cadastradas | 16 |
| Fontes com status ativo | 10 |
| Fontes sem revisão formal de termos | 11 |

O status `active` indica que o conector/fonte foi habilitado tecnicamente; não representa parecer jurídico, cobertura integral ou confirmação de todos os endpoints.

## 2. Homologação de fontes — resultados reais

| Fonte | Resultado observado | Situação |
|---|---|---|
| IBGE — divisão territorial | 5.598 registros lidos; 27 UFs e 5.571 municípios conferidos | **Validado** |
| PNCP — contratos | Execuções anteriores concluídas: 5.000 registros em cada uma; 889 e 4.031 evidências novas, respectivamente | **Validado em amostra** |
| CGU — PEPs | 30 registros recebidos e 30 evidências persistidas, consulta filtrada por função “Presidente” | **Validado em amostra** |
| CGU — CEIS | 30 registros recebidos e 30 evidências persistidas, janela de 365 dias | **Validado em amostra** |
| CGU — CNEP | Consulta concluída, zero registros na janela de 365 dias | **Conexão/consulta validada; resultado vazio não prova ausência histórica** |
| CGU — CEAF | 30 registros recebidos e 30 evidências persistidas, janela de 365 dias | **Validado em amostra** |
| TCE-RJ | Coletor agora mantém fonte em `preparation` até amostra positiva; teste de resposta vazia e positiva passou. Execução controlada ainda pendente | **Pendente de confirmação** |
| TSE — candidaturas | Amostra de 1.000 registros concluída; 998 evidências novas persistidas | **Validado em amostra** |
| Receita Federal — QSA | Importador seletivo de ZIP oficial existe; requer arquivos oficiais e CNPJs-base escolhidos | **Pendente** |
| CGU — servidores federais | Fonte em `preparation`; SIAPE 37000 está em nova execução controlada, com 2 evidências parciais de uma tentativa cancelada reconciliada e reprocessamento atual pendente | **Pendente — validação positiva aguardando** |

A consulta CGU foi feita com filtros exigidos pela API. O workflow verifica status de execução e persistência; o código evita armazenar chaves de CPF nos payloads amostrados. Nas evidências CGU verificadas, não foi encontrado nenhum dos campos de chave CPF que a consulta de auditoria procurou.

### Limites da cobertura

- PNCP foi validado em janela recente e amostra limitada; não equivale a todo o histórico de contratações do país.
- O TCE-RJ possui vários endpoints no coletor; apenas os endpoints efetivamente executados e conferidos poderão ser declarados homologados. Não presumir cobertura dos 40 endpoints.
- TSE candidaturas e prestação de contas são famílias distintas. A existência de importadores não prova coleta completa de todos os arquivos/anos.
- QSA da Receita é importado seletivamente; o download e processamento integral mensal da base nacional não estão automatizados.
- Não há cobertura equivalente homologada para todos os TCEs estaduais, municípios, diários oficiais ou órgãos subnacionais.
- SHA-256 verifica integridade da representação canônica armazenada; não prova autoria, autenticidade jurídica ou veracidade material da fonte.
- Alertas são indicadores para revisão humana; não determinam fraude, crime, irregularidade ou culpa.

## 3. Qualidade de software e testes

- [x] `manage.py check` e validação de configuração Django.
- [x] `compileall` dos módulos Python.
- [x] Sintaxe JavaScript e PowerShell validada no CI.
- [x] `manage.py check --deploy` executado com configuração de produção no CI.
- [x] Migrações verificadas e aplicadas em CI.
- [x] **137 testes passaram em SQLite.**
- [x] **137 testes passaram em PostgreSQL 16.**
- [x] Imagem Docker de produção construída.
- [x] Compose de produção validado.
- [x] Backup e restauração do ambiente Docker descartável testados no CI.
- [x] Configuração Nginx validada.
- [x] Ajuste recente no coletor de sanções CGU preserva compatibilidade com testes que chamam `handle()` diretamente; os testes SQLite e PostgreSQL passaram após a correção.

## 4. Execuções e integridade operacional

- Cinco execuções antigas ficaram em `running` sem `finished_at`, sem job ativo correspondente no GitHub Actions. Foram reconciliadas para `failed`, preservando registros e contagens:
  - TSE candidaturas: zero registros;
  - Câmara — Cota Parlamentar: 136.066 vistos e 136.027 criados;
  - Câmara — Proposições: zero registros;
  - uma execução anterior da Câmara — Cota Parlamentar: zero registros;
  - uma execução anterior de Proposições: zero registros.
- A reconciliação não apagou evidências; o caso com 136.027 evidências criadas permanece com os dados parciais preservados e execução marcada como falha/interrupção.
- A auditoria de código encontrou `QuerySet.iterator()` no resolvedor de entidades, vulnerável a perda de cursor em PgBouncer/transaction pooling. Foi substituído por paginação por chave primária em lotes de 500, com teste de regressão que cruza a fronteira entre lotes. Os workflows de coleta também foram padronizados para usar `NEXO_DATABASE_URL_UNPOOLED` e um único grupo de concorrência.
- A execução PNCP `49107139174` foi cancelada após mais de 75 minutos na consulta da API, sem progresso: 0 registros vistos, 0 evidências criadas e 0 vinculadas. A `IngestionRun` correspondente foi encerrada como `failed`, sem apagar dados. As 5.000 evidências PNCP de execuções anteriores permanecem válidas; reprocessamento com timeout e checkpoint por página ainda pendente.
- A manutenção do grafo `49108870417` foi cancelada após 70+ minutos com apenas 180 vínculos de fornecedores; o algoritmo por par estava lento demais para 41.625 pares parlamentar/CNPJ. A implementação foi reescrita com `bulk_create` e lotes de 5.000 vínculos de evidência; 142 testes passaram em SQLite/PostgreSQL. A nova execução otimizada ainda precisa ser disparada.
- A execução antiga de manutenção do grafo foi cancelada; o algoritmo foi reescrito para vincular em lotes e passou em 142 testes. O novo job deve ser disparado após a validação da fonte federal.
- O workflow adicional de fontes oficiais `49116039811` está executando a amostra SIAPE 37000; a homologação depende de retorno positivo e contagem persistida.
- Há execuções antigas `failed` que ainda precisam de triagem individual. Não alterar estados sem confirmar a execução responsável.

## 5. Backup e recuperação

- [x] Workflow de backup PostgreSQL executado com sucesso.
- [x] Dump custom-format criado, comprimido e criptografado com GPG.
- [x] Checksum SHA-256 do artefato de backup calculado e digest do artefato enviado registrado pelo GitHub.
- [x] Rotina de CI executou backup/restauração de banco e mídia em ambiente Docker descartável.
- [ ] Restaurar o artefato criptografado mais recente do Neon em banco isolado e comparar contagens/checksums. Isso depende da chave privada GPG sob custódia do operador.
- [ ] Manter cópia independente dos artefatos e da chave privada fora do repositório público e fora da conta de execução.
- [ ] Definir retenção de longo prazo e procedimento de recuperação testado.

Último artefato de backup confirmado:
- Nome: `nexo-postgres-backup-encrypted-49115863027`
- Tamanho: 85.056.025 bytes; SHA-256: `87d1d3502e255070cf06a39a873958993bc28f0dc76318ed0ba09c0a48641a47`; expira em 12/01/2027.
- Execução de produção do backup: `49115863027` concluída com sucesso antes da suspensão do compute.
- Tamanho: 84.640.964 bytes
- Digest do ZIP do artefato: `sha256:692730330bc2b642ff48a703e03102cc31ba797b2092134d989360a87d220f44`
- Expiração: 12/01/2027

## 6. Segurança e operação

- [x] API em produção usa PostgreSQL; configuração de produção não permite SQLite como banco persistente.
- [x] Segredos de banco e chave Django estão configurados no serviço Render; valores não são registrados neste documento.
- [x] Nomes de variáveis de ambiente da API foram auditados; flags de HTTPS, cookies, CSRF, CORS e HSTS existem no serviço.
- [x] Chave `PORTAL_TRANSPARENCIA_API_KEY` cadastrada como secret do GitHub Actions e utilizada sem expor seu valor.
- [x] Conta administrativa existente preservada; bootstrap não redefine senha nem permissões.
- [ ] Confirmar login real da conta administrativa no ambiente hospedado; não redefinir credenciais automaticamente.
- [x] Configuração de produção atualizada para HTTPS redirect, cookies de sessão/CSRF `Secure`, HSTS de 1 ano e origem explícita do dashboard em CORS/CSRF; deploy `dep-dcf9mbou01pc73b3hhs0` está `live` e a nova instância respondeu HTTP 200 em `/api/health/`.
- [x] Monitor automatizado confirmou API sem token = HTTP 401 e preflight CORS do dashboard aprovado.
- [ ] Validar login real, sessão, cookies e CSRF no navegador autenticado.
- [x] Criado `.github/workflows/operational-health-monitor.yml`: verifica `/api/health/`, bloqueio de API sem autenticação, CORS do dashboard, HSTS, cookie CSRF `Secure`, headers de segurança, tamanho lógico do banco, ingestões abandonadas e workflows operacionais com mais de 45 minutos de aviso, 90 minutos de falha (180 para o lote de grafo); agenda a cada 30 minutos e executa após mudanças no próprio workflow.
- [x] Primeira execução real `49114363898` confirmou health 200/database ok; API sem token = 401; preflight CORS do dashboard aprovado; conexão Neon/`psql` funcionou.
- [x] Segunda execução `49114718319` validou HSTS de um ano, cookie CSRF `Secure`, `X-Content-Type-Options: nosniff` e `X-Frame-Options: DENY`.
- [x] Execução `49115262909` validou alerta para workflow longo do grafo.
- [x] Monitor agora roda diariamente (não a cada 30 min) enquanto o Neon estiver suspenso; será retomado automaticamente após o reset/reativação.
- [ ] Definir responsável operacional, resposta a incidentes e rotina de revisão das fontes.

## 7. Automação e mudanças desta entrega

- [x] Corrigida a condição do workflow de coleta que impedia a criação do job.
- [x] Removidas condições de etapa que impediam a avaliação correta do workflow; a chave CGU é verificada dentro do shell sem expor o segredo.
- [x] PEPs agora consulta com filtro de função; CEIS/CNEP usam período de sanção; CEAF usa período de publicação.
- [x] Erros HTTP CGU registram detalhe de resposta limitado e sem incluir a chave.
- [x] TSE validado em amostra histórica de 1.000 (998 evidências novas); amostra repetida de 50 registros foi deduplicada corretamente. Servidores federais estão em nova tentativa com SIAPE 37000.
- [x] O validador de zero resultados foi corrigido para diferenciar execução técnica de fonte homologada; CI passou.
- [x] A consulta de servidores federais foi ajustada para testar o código SIAPE conhecido da CGU (`37000`) em vez dos primeiros dez órgãos retornados sem filtro; exige amostra positiva e evidências persistidas. Execução `49116039811` em andamento.
- [x] O coletor de servidores federais não ativa mais a fonte quando a consulta retorna zero; dois testes automatizados cobrem amostra vazia e positiva.
- [x] O coletor TCE-RJ também mantém a fonte em `preparation` até receber uma amostra positiva; dois testes cobrem resposta vazia e positiva.
- [x] Suíte completa passou em SQLite e PostgreSQL: 143 testes (`49117233435`), incluindo liveness/readiness separados; o batch linker e a recusa de CNPJ ambíguo passaram nos 142 testes anteriores (`49115863099`).
- [x] Auditoria de identificadores encontrou 3.771 grupos duplicados por CNPJ e 2.076 por identificador oficial (5.847 pares); todos os grupos analisados têm mesmo tipo e nome, sem conflitos. Nenhuma entidade foi mesclada automaticamente.
- [ ] Workflow de candidatos de resolução humana (CNPJ e identificador oficial) foi criado, mas a execução `49116128193` falhou na migração por HTTP 402 do Neon; nenhuma proposta foi gravada.
- [x] Workflows separados para validação TCE-RJ e manutenção do grafo foram criados; execução serializada pelo grupo comum de coleta. A validação TCE-RJ deve ser disparada após a manutenção do grafo.
- [ ] Manter coletas agendadas condicionadas a uma variável de habilitação até que a capacidade de armazenamento e o custo estejam definidos.
- [ ] Evitar importações repetidas de grandes janelas PNCP sem necessidade; usar deduplicação e checkpoints.

## 8. Frontend — congelado nesta etapa

Nenhuma alteração funcional ou visual será feita no frontend antes da homologação do backend. Depois do aceite do backend, validar o fluxo completo: login, dashboard, pesquisa, perfil, grafo, casos, evidências, revisão e exportação PDF.

## 9. Critério para declarar 90% pronto

O backend poderá ser considerado aproximadamente 90% pronto quando:
1. CI de SQLite e PostgreSQL estiver verde;
2. API Render e banco Neon permanecerem saudáveis após o deploy;
3. IBGE, PNCP e amostras CGU estiverem persistidas e verificadas;
4. TCE-RJ e ao menos uma amostra TSE estiverem executadas e conferidas;
5. execuções antigas não permanecerem falsamente em `running`;
6. backup criptografado estiver gerando artefatos válidos e o procedimento de recuperação estiver documentado;
7. limitações de capacidade, fontes sem revisão jurídica e itens de E2E estiverem explicitamente registrados.

A declaração de pronto para operação real ainda depende de login E2E, revisão dos termos de cada fonte, restauração do backup de produção em banco isolado, armazenamento externo/capacidade, monitoramento e aceite operacional.
