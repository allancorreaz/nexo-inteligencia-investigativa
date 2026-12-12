# NEXO — Arquitetura do Sistema

> Documento de arquitetura inicial. As decisões aqui registradas são propostas técnicas sujeitas a validação por protótipos, requisitos legais, disponibilidade das fontes e testes de carga.

## 1. Objetivo arquitetural

O NEXO será uma plataforma de inteligência investigativa baseada em dados públicos e verificáveis. Seu trabalho é coletar, preservar, normalizar, relacionar e analisar informações para produzir **pistas explicáveis para revisão humana**.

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

A arquitetura será organizada em módulos com contratos claros:

- **Source Registry:** catálogo de fontes, endpoints, formatos, periodicidade, licenças/termos, limites e responsáveis.
- **Ingestion Engine:** conectores para APIs, arquivos e publicações oficiais; agendamento, paginação, retentativas e controle de checkpoint.
- **Raw Evidence Store:** preservação de arquivos e respostas originais, com hash SHA-256, metadados de coleta e política de retenção.
- **Normalization Pipeline:** validação de schema, padronização de datas, documentos, moedas, endereços e códigos; manutenção do valor original.
- **Entity Resolution:** resolução probabilística e auditável de pessoas jurídicas, órgãos, contratos e, quando justificável, pessoas naturais.
- **Relationship Layer:** relações temporais e tipadas entre entidades, sempre vinculadas a evidências.
- **Analytical Engine:** regras determinísticas, estatística descritiva e detecção de anomalias; resultados reproduzíveis e explicáveis.
- **Case Management:** revisão, triagem, anotação, contestação, histórico e exportação de dossiês com referências.
- **API e Interface:** consulta, visualização de relações, timelines, alertas e gestão de fontes.
- **Observability & Governance:** logs, métricas, auditoria, qualidade dos dados, custos e conformidade.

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

Responsável por obter dados sem alterar a evidência original.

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

Armazena o conteúdo original obtido, sem sobrescrever versões anteriores.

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

O hash permite verificar integridade; não prova, isoladamente, autoria ou veracidade do documento. A evidência deve preservar contexto e cadeia de transformações.

### 4.4 Normalization Pipeline

Converte formatos heterogêneos em estruturas internas consistentes, mantendo:
- valor bruto;
- valor normalizado;
- regra e versão de transformação;
- erros e avisos de qualidade;
- referência à evidência de origem.

Datas devem manter fuso/precisão conhecidos. Valores monetários devem registrar moeda e escala. Identificadores devem preservar zeros à esquerda e formatação original quando relevante.

### 4.5 Entity Resolution

O sistema não deve assumir que registros com nomes iguais representam a mesma entidade.

Estratégia inicial:
1. correspondência exata por identificador oficial confiável, quando disponível;
2. combinação de atributos independentes e compatíveis;
3. pontuação de confiança acompanhada dos fatores que contribuíram;
4. revisão humana para casos ambíguos ou de alto impacto;
5. histórico de fusões, separações e correções, com possibilidade de reversão.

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

Toda relação deve conter:
- entidade de origem e destino;
- tipo de relação;
- período de validade, quando conhecido;
- evidência(s) que sustentam a relação;
- método de extração;
- confiança/qualidade e limitações;
- estado de revisão.

Uma aresta no grafo significa que há uma relação documentada ou inferida segundo método declarado; não significa irregularidade.

### 4.7 Analytical Engine

Começar com regras transparentes e indicadores descritivos antes de modelos complexos.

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

PostgreSQL será a fonte de verdade transacional. O primeiro modelo conceitual inclui:

- `sources`: cadastro e política das fontes;
- `ingestion_runs`: execuções de coleta;
- `raw_evidence`: metadados e localização do conteúdo preservado;
- `normalized_records`: registros normalizados e vínculo com evidências;
- `entities`: entidades canônicas;
- `entity_identifiers`: identificadores tipados, com origem e validade;
- `entity_matches`: candidatos, pontuações e decisões de resolução;
- `relationships`: relações tipadas, temporais e rastreáveis;
- `analytical_rules`: regras e versões;
- `analysis_runs`: execuções analíticas;
- `alerts`: resultados para triagem;
- `cases`, `case_items`, `case_notes`: gestão de casos;
- `audit_events`: trilha de auditoria.

As tabelas devem usar chaves estáveis, timestamps UTC, restrições de integridade e índices orientados às consultas reais. Dados de origem e dados derivados não devem ser confundidos.

## 6. Persistência e tecnologias

### Decisão inicial

- **Python 3.12:** linguagem principal dos conectores e processamento.
- **Django + Django REST Framework:** backend, API, autenticação e administração.
- **PostgreSQL:** banco transacional e fonte de verdade.
- **Armazenamento S3 compatível:** documentos e arquivos brutos, com versionamento quando disponível.
- **React + TypeScript:** interface web.
- **Docker Compose:** ambiente local reproduzível no Windows.

### Tecnologias condicionais

- **Neo4j:** avaliar após o modelo relacional e consultas de relacionamento estarem implementados. Não é requisito para o primeiro MVP; PostgreSQL pode representar relações iniciais.
- **OpenSearch:** adotar apenas se busca textual, volume e desempenho justificarem a operação adicional.
- **Prefect:** avaliar para orquestração quando houver múltiplos conectores e dependências; no protótipo, tarefas gerenciadas pelo próprio backend podem ser suficientes.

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

## 9. Estratégia de implantação incremental

### Fase 0 — Fundação
- repositório, documentação, convenções, ambiente local;
- configuração segura e testes automatizados;
- modelo inicial de fontes, coletas e evidências.

### Fase 1 — Primeiro fluxo vertical
- selecionar uma fonte pública com API/documentação estável;
- implementar um conector;
- preservar resposta original e hash;
- normalizar um conjunto pequeno de registros;
- expor consulta e proveniência pela API.

### Fase 2 — Entidades e relações
- introduzir resolução cautelosa;
- modelar relações temporais;
- permitir revisão manual e correções auditáveis.

### Fase 3 — Primeiras análises
- implementar poucas regras transparentes;
- testar com dados históricos e casos conhecidos;
- medir falsos positivos e limitações;
- criar alertas neutros e explicáveis.

### Fase 4 — Gestão de casos
- timeline, evidências, notas, revisão e exportação;
- controles de acesso e trilha de auditoria.

### Fase 5 — Expansão nacional
- adicionar fontes gradualmente;
- medir qualidade, cobertura e custo;
- escalar componentes somente quando necessário;
- preparar avaliação jurídica, de segurança e de impacto antes de disponibilização pública.

## 10. Critérios de aceite do MVP

O MVP só será considerado funcional quando:
1. uma fonte pública documentada puder ser coletada de forma reproduzível;
2. a resposta original for preservada e tiver hash verificável;
3. cada registro normalizado apontar para sua evidência;
4. falhas e reexecuções forem rastreáveis e idempotentes;
5. consultas exibirem data, origem e limitações;
6. uma regra analítica produzir resultado reproduzível e explicável;
7. um revisor puder aceitar, rejeitar ou corrigir um alerta sem apagar o histórico;
8. testes cobrirem os caminhos críticos e os controles de acesso.

## 11. Decisões em aberto

As decisões abaixo devem ser tomadas com evidência técnica, não por preferência antecipada:
- primeira fonte e primeiro conjunto de dados;
- formato e política de retenção do armazenamento bruto;
- necessidade real de Neo4j e OpenSearch;
- orquestrador de coletas;
- política de acesso e publicação de relatórios;
- requisitos de hospedagem, disponibilidade, backup e recuperação;
- avaliação jurídica e de impacto para cada nova categoria de dado.

## 12. Regra central

**O NEXO organiza evidências e aponta padrões que merecem análise; não acusa pessoas, não presume intenção e não transforma associação estatística em prova.**
