# NEXO — Arquitetura do Sistema

> Documento de arquitetura e evolução. Este texto combina a arquitetura implementada com a arquitetura-alvo. O estado operacional e as limitações comprovadas estão em [README.md](../README.md) e [coverage-and-sources.md](coverage-and-sources.md).

## 1. Objetivo arquitetural

O NEXO é uma plataforma em evolução para coleta, preservação, organização e análise de dados públicos oficiais e verificáveis. Seu trabalho é coletar, preservar, normalizar, relacionar e analisar informações para produzir **pistas explicáveis para revisão humana**.

O sistema não determina culpa, não substitui autoridades ou profissionais de investigação e não deve apresentar correlações como prova de ilícito.

## 2. Princípios de projeto

1. **Evidência antes de inferência:** toda observação relevante deve apontar para sua fonte original ou para uma cópia preservada.
2. **Rastreabilidade:** registrar quando, como e por qual versão de coletor cada dado foi obtido e transformado.
3. **Separação semântica:** distinguir dado de origem, entidade resolvida, relacionamento observado, inferência e hipótese.
4. **Identidade cautelosa:** não consolidar pessoas ou empresas apenas por semelhança de nomes.
5. **Explicabilidade:** cada alerta deve expor regra, parâmetros, evidências, limitações e explicações alternativas.
6. **Revisão humana:** nenhuma hipótese deve ser publicada como conclusão automática.
7. **Privacidade e proporcionalidade:** coletar apenas o necessário para finalidade legítima de interesse público, respeitando LGPD, sigilos legais, termos de uso e limites de acesso.
8. **Segurança por padrão:** autenticação, autorização, auditoria, gestão de segredos e isolamento de ambientes.
9. **Reprocessamento idempotente:** permitir executar novamente uma coleta sem duplicar registros ou perder histórico.
10. **Falha explícita:** indisponibilidade, atraso, mudança de schema e baixa qualidade da fonte devem ser registrados, nunca mascarados.

## 3. Visão de alto nível

A arquitetura lógica está organizada nos módulos abaixo; o grau de implementação varia e as limitações estão descritas neste documento:

- **Source Registry:** catálogo de fontes, endpoints, formatos, periodicidade, licenças/termos, limites e responsáveis.
- **Ingestion Engine:** conectores para APIs, arquivos e publicações oficiais; agendamento, paginação, retentativas e controle de checkpoint.
- **Evidence Archive:** armazenamento privado de representações JSON canônicas dos registros selecionados, com SHA-256, metadados de coleta e verificação no download. Não é cópia byte a byte da resposta HTTP ou do documento original.
- **Normalização por conector:** seleção e padronização dos campos necessários em cada importador, mantendo referência à evidência e descartando dados pessoais desnecessários. Ainda não existe um pipeline genérico de schema para todas as fontes.
- **Entity Resolution:** geração de candidatos por correspondência exata de identificadores oficiais suportados, com evidências de ambos os lados e revisão administrativa justificada. Não há resolução probabilística nem fusão automática.
- **Relationship Layer:** relações tipadas, direcionais e opcionalmente temporais, vinculadas a evidências e com estado documentado/revisado/rejeitado.
- **Analytical Engine:** regras determinísticas e descritivas para concentração PNCP, fornecedores em múltiplos órgãos, redes societárias QSA, cruzamentos TSE/PNCP e Cota Parlamentar/PNCP. Não há modelo preditivo nem classificação automática de ilícitos.
- **Case Management:** revisão, triagem, anotação, contestação, histórico e exportação de dossiês com referências.
- **API e Interface:** consulta, visualização de relações, timelines, alertas e gestão de fontes.
- **Observability & Governance:** execuções de coleta, contagens, erros, health check, painel e trilhas de auditoria. Métricas avançadas, monitoramento de custos e SLOs ainda dependem da infraestrutura de implantação.

Fluxo lógico:

`Fonte pública → Coleta → Evidência bruta → Normalização → Resolução de entidades → Relações → Análises → Revisão humana → Relatório rastreável`

## 4. Componentes e responsabilidades

### 4.1 Source Registry

Cada fonte terá um cadastro com:

- identificador interno e nome;
- órgão/publicador e descrição;
- URL/API/documentação oficial;
- tipo de dado e cobertura temporal/geográfica;
- formato, autenticação e limites técnicos;
- periodicidade esperada e última coleta bem-sucedida;
- termos de uso, licença e restrições conhecidas;
- classificação de sensibilidade e política de retenção;
- versão do conector e responsável técnico.

Uma fonte não deve ser ativada antes de sua forma de acesso e suas condições de uso serem avaliadas.

### 4.2 Ingestion Engine

Responsável por obter registros públicos, selecionar campos necessários e preservar a representação canônica resultante. O NEXO não afirma preservar os bytes originais das respostas HTTP.

Requisitos:
- conectores isolados por fonte;
- paginação, checkpoints e retomada;
- timeouts, backoff exponencial e limites de requisição;
- deduplicação por identificador da origem e/ou hash;
- registro de execução, duração, volume, erros e cobertura;
- validação de integridade e detecção de mudanças de schema;
- suporte a importação manual controlada quando não houver API adequada.

A coleta deve respeitar políticas de acesso, robots/termos aplicáveis, limites publicados e disponibilidade dos serviços. Não contornar autenticação, CAPTCHA, paywall, controles de acesso ou restrições legais.

### 4.3 Raw Evidence Store

Armazena o JSON canônico do registro selecionado pelo conector. O arquivo arquivado corresponde ao hash SHA-256 registrado; isso detecta alteração do arquivo canônico, mas não comprova autoria ou veracidade da publicação original.

Metadados mínimos:
- `evidence_id`;
- fonte e identificador externo;
- URL ou referência de origem;
- instante da coleta em UTC;
- instante declarado no documento, se houver;
- hash SHA-256 do conteúdo;
- tipo MIME, tamanho e formato;
- versão do conector;
- execução de coleta associada;
- estado de validação e política de retenção.

O hash permite verificar integridade da representação canônica arquivada; não prova, isoladamente, autoria ou veracidade do documento de origem. A evidência mantém fonte, URL, data, identificador externo e versão do conector quando disponível.

### 4.4 Normalization Pipeline

Cada conector converte o formato da fonte em campos selecionados e estruturas internas consistentes, mantendo:
- valor bruto;
- valor normalizado;
- regra e versão de transformação;
- erros e avisos de qualidade;
- referência à evidência de origem.

Datas devem manter fuso/precisão conhecidos. Valores monetários devem registrar moeda e escala. Identificadores devem preservar zeros à esquerda e formatação original quando relevante.

### 4.5 Entity Resolution

O sistema não deve assumir que registros com nomes iguais representam a mesma entidade.

Estratégia implementada nesta etapa:
1. correspondência exata por identificador oficial confiável, quando disponível;
2. geração de candidatos somente por identificadores exatos suportados e compatíveis;
3. armazenamento das evidências, emissor, confiança e justificativa;
4. revisão administrativa com decisão e justificativa auditadas;
5. nenhuma fusão, exclusão ou propagação automática de vínculos.

Não realizar fusão automática de pessoas naturais com base apenas em nome, município, parentesco alegado ou coincidência contextual. Identificadores pessoais devem ser minimizados e protegidos.

### 4.6 Relationship Layer

Representa relações tipadas, direcionais quando necessário e válidas em intervalos de tempo.

Exemplos de tipos:
- empresa possui participação societária em empresa;
- fornecedor celebrou contrato com órgão;
- pessoa ocupa cargo público em determinado período;
- contrato possui aditivo;
- pagamento está associado a contrato/empenho;
- registro menciona determinada entidade.

Toda relação implementada contém entidade de origem e destino, tipo, evidências, estado e período de validade opcional. Método, confiança e limitações são documentados no contexto da regra/registro quando aplicável; ainda não são campos universais do modelo Relationship.

Uma aresta no grafo significa que há uma relação documentada ou inferida segundo método declarado; não significa irregularidade.

### 4.7 Analytical Engine

A implementação atual prioriza regras transparentes e indicadores descritivos. Regras disponíveis incluem concentração de contratos por fornecedor/órgão, fornecedores em múltiplos órgãos, redes societárias conectadas a fornecedores PNCP, cruzamentos de prestação de contas TSE/PNCP e Cota Parlamentar/PNCP.

Cada regra deve possuir:
- identificador e versão;
- finalidade e justificativa;
- campos de entrada e fontes aceitas;
- fórmula/parâmetros;
- critérios de alerta;
- limitações e falsos positivos conhecidos;
- conjunto de testes e exemplos;
- data de ativação e responsável pela aprovação.

Exemplos de linhas analíticas a validar:
- concentração de contratos em fornecedores, considerando porte, setor, região e período;
- aditivos e alterações contratuais fora de padrões comparáveis;
- vínculos societários temporalmente relevantes entre fornecedores;
- coincidências entre agentes, empresas e decisões administrativas documentadas;
- divergências entre bases oficiais;
- mudanças atípicas em valores, frequência ou distribuição de contratações.

Nenhum indicador isolado deve ser rotulado como corrupção, fraude, lavagem de dinheiro ou outro crime. Alertas devem usar linguagem neutra, como “padrão atípico para revisão”.

### 4.8 Case Management

Um caso reúne perguntas, entidades, eventos, evidências e análises. Deve permitir:
- registrar hipótese de trabalho sem tratá-la como fato;
- anexar evidências e notas com autoria e data;
- registrar explicações alternativas e evidências contrárias;
- atribuir estado: novo, em triagem, em revisão, descartado ou concluído;
- manter trilha de auditoria de alterações;
- exportar relatório com fontes, datas, metodologia e limitações;
- corrigir ou retirar conteúdo quando a fonte for retificada ou a análise estiver errada.

## 5. Modelo de dados inicial

O modelo implementado inclui:

- `Source`, `IngestionRun` e `Evidence`: catálogo, execuções e evidências;
- `State` e `Municipality`: território IBGE;
- `Entity`, `EntityIdentifier` e `EntityResolutionCandidate`: entidades, identificadores e fila de revisão;
- `PublicRole` e `Relationship`: vínculos públicos e relações documentadas;
- `AnalysisRule`, `AnalysisRun`, `Alert` e `AlertReviewEvent`: regras, execuções, alertas e revisão;
- `InvestigationCase`, `CaseNote` e `CaseEvent`: casos, notas append-only e auditoria.

As tabelas devem usar chaves estáveis, timestamps UTC, restrições de integridade e índices orientados às consultas reais. Dados de origem e dados derivados não devem ser confundidos.

## 6. Persistência e tecnologias

### Stack implementada

- **Python 3.12, Django 5.2 e Django REST Framework:** backend, API, autenticação e administração.
- **SQLite:** banco padrão de desenvolvimento e testes rápidos.
- **PostgreSQL 16:** banco configurado para produção e validado em CI.
- **Armazenamento de arquivos Django:** volume privado para JSON canônico de evidências, verificado por SHA-256.
- **HTML, CSS e JavaScript sem build:** interface web.
- **Docker Compose, Gunicorn e Nginx:** composição de produção preparada e validada em CI, ainda sem implantação em servidor real.

### Tecnologias não adotadas nesta etapa

- **Neo4j:** não é necessário para o grafo inicial; as relações são consultadas no PostgreSQL.
- **OpenSearch:** não adotado; a busca atual usa filtros do Django REST Framework.
- **Prefect:** não adotado; coletas são executadas por comandos Django e scripts PowerShell agendáveis.
- **React/TypeScript:** não fazem parte da interface atual.

Evitar distribuir serviços antes de existir necessidade comprovada. O MVP deve priorizar simplicidade operacional e auditabilidade.

## 7. Segurança, privacidade e governança

- Separar desenvolvimento, teste e produção.
- Nunca versionar tokens, senhas, certificados ou arquivos sensíveis.
- Usar variáveis de ambiente e um mecanismo apropriado de gestão de segredos.
- Aplicar menor privilégio, autenticação forte e autorização por função.
- Registrar acessos e alterações relevantes sem expor segredos nos logs.
- Criptografar tráfego e proteger backups.
- Definir retenção, descarte e resposta a incidentes.
- Documentar base legal, finalidade, necessidade e proporcionalidade para cada categoria de dado pessoal.
- Restringir dados pessoais sensíveis e informações protegidas por sigilo; não coletar dados bancários sigilosos, comunicações privadas, credenciais, bases vazadas ou dados obtidos por acesso não autorizado.
- Disponibilizar revisão, correção e contestação apropriadas, conforme o contexto jurídico.
- Não permitir listas públicas de “suspeitos” nem perfis de risco criminal individual automatizados.

## 8. Observabilidade e qualidade

Indicadores mínimos:
- sucesso/falha e duração por execução;
- última coleta e atraso por fonte;
- registros obtidos, rejeitados e duplicados;
- mudanças de schema;
- percentual de registros com evidência íntegra;
- conflitos de resolução de entidades;
- alertas por regra e taxa de descarte após revisão;
- latência e erros da API;
- uso de armazenamento e custo operacional.

Toda falha de coleta deve indicar fonte, execução, etapa e causa conhecida. Dados desatualizados devem ser exibidos com a data da última atualização.

## 9. Estado das fases e evolução

### Fase 0 — Fundação <badge>Implementada</badge>
- repositório, documentação, convenções, ambiente local;
- configuração segura e testes automatizados;
- modelo inicial de fontes, coletas e evidências.

### Fase 1 — Primeiro fluxo vertical <badge>Implementada</badge>
- selecionar uma fonte pública com API/documentação estável;
- implementar um conector;
- preservar resposta original e hash;
- normalizar um conjunto pequeno de registros;
- expor consulta e proveniência pela API.

### Fase 2 — Entidades e relações <badge>Implementada parcialmente</badge>
- introduzir resolução cautelosa;
- modelar relações temporais;
- permitir revisão manual e correções auditáveis.

### Fase 3 — Primeiras análises <badge>Implementada parcialmente</badge>
- implementar poucas regras transparentes;
- testar com dados históricos e casos conhecidos;
- medir falsos positivos e limitações;
- criar alertas neutros e explicáveis.

### Fase 4 — Gestão de casos <badge>Implementada</badge>
- timeline, evidências, notas, revisão e exportação;
- controles de acesso e trilha de auditoria.

### Fase 5 — Expansão nacional <badge>Em evolução</badge>
- adicionar fontes gradualmente;
- medir qualidade, cobertura e custo;
- escalar componentes somente quando necessário;
- preparar avaliação jurídica, de segurança e de impacto antes de disponibilização pública.

## 10. Critérios de aceite do MVP

Os critérios de aceite do primeiro MVP foram implementados em nível de código e cobertos por testes automatizados. A validação operacional continua condicionada a:
1. executar coletas reais controladas e conferir registros com as fontes oficiais;
2. validar cada mapeamento de endpoint, principalmente os 40 endpoints TCE-RJ;
3. testar backup e restauração em ambiente isolado;
4. implantar em servidor real com HTTPS, segredos, banco e armazenamento persistentes;
5. avaliar segurança, carga, retenção, acesso por função e requisitos legais antes de uso operacional.

## 11. Decisões em aberto

Os principais pontos ainda dependentes de decisão ou execução operacional são:
- ampliar cobertura geográfica e temporal com novos conectores oficiais;
- validar individualmente schemas e relações dos endpoints TCE-RJ;
- definir hospedagem, domínio, proxy TLS e política de acesso por equipe;
- testar backup e restauração em ambiente isolado e configurar cópias externas;
- estabelecer retenção, monitoramento, resposta a incidentes e revisão jurídica por categoria de dado.

## 12. Regra central

**O NEXO organiza evidências e aponta padrões que merecem análise; não acusa pessoas, não presume intenção e não transforma associação estatística em prova.**
