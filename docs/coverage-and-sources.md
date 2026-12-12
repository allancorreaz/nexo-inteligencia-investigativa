# Cobertura de dados e fontes — NEXO

## Princípio de cobertura

O objetivo do NEXO é construir cobertura nacional progressiva a partir de fontes oficiais e legitimamente acessíveis. "Cobertura nacional" descreve a abrangência geográfica pretendida, não garante que toda pessoa, cargo, vínculo ou ato esteja publicado, padronizado ou disponível por API.

O NEXO não deve preencher lacunas com inferências apresentadas como fatos. Cada registro deve manter fonte, data de coleta, identificador de origem, hash e limitações conhecidas.

## Conectores implementados nesta versão

| Fonte | Conteúdo | Situação | Limitação |
|---|---|---|---|
| PNCP | Contratos públicos | Coletor implementado; consulta sob demanda e rotina agendada opcional | Cobertura depende do período, paginação e disponibilidade do PNCP |
| CGU — PEP | Pessoas Expostas Politicamente | Coletor implementado; requer chave de API | PEP não equivale a todos os agentes públicos |
| CGU — CEIS/CNEP/CEAF | Sanções e expulsões administrativas | Coletor implementado; requer chave de API | Registros administrativos; não são conclusões criminais |
| IBGE | 27 UFs e municípios | Coletor territorial implementado | Referência geográfica; não é cadastro de agentes públicos |
| TCE-RJ | Compras, contratos, licitações, dados funcionais e transparência em 40 endpoints | Coletor implementado por endpoint; execução sob demanda | Preserva evidências; mapeamento de campos e relações depende de validação por endpoint. Licença ODbL. |
| Receita Federal — QSA | Sócios e administradores de CNPJs selecionados | Importador de ZIP oficial filtrado por CNPJ-base | Importação seletiva; CPF e dados de representantes/faixa etária são descartados; PFs não são consolidadas por nome |
| Portal da Transparência | Servidores do Poder Executivo Federal | Coletor implementado por órgão SIAPE | Requer chave de API; não cobre automaticamente estados, municípios, Legislativo ou Judiciário |
| TSE — candidaturas e resultados | Candidaturas, situação e resultados eleitorais | Importador de arquivos oficiais por ano | Resultado eleitoral não comprova posse ou exercício de mandato |
| TSE — prestação de contas | Receitas, despesas contratadas e despesas pagas de campanha | Importador de ZIP oficial, com filtro por UF/candidatura | Grandes arquivos exigem seleção explícita; CPFs e dados pessoais não necessários são descartados |
| Câmara dos Deputados | Mandatos, Cota Parlamentar e proposições | Coletor via API oficial; proposições opcionais | Não inclui Senado nem votações nominais nesta etapa |

## Receita Federal — Quadro de Sócios e Administradores (QSA)

O comando `importar_qsa_rfb` processa arquivos oficiais `Socios*.zip` do repositório de dados abertos da Receita Federal. A importação exige CNPJ-base de oito posições e competência mensal, evitando uma ingestão nacional irrestrita de milhões de linhas. Os campos de CPF de sócio pessoa física, CPF de representante, nome de representante e faixa etária são descartados. Para sócio PJ, preserva-se o CNPJ público; pessoas físicas são registradas por evidência individual e não são consolidadas por nome. A relação societária é marcada como observada na competência da base, sem presumir vigência atual.

A RFB publica um layout oficial dos campos QSA. A base é um retrato da competência e pode exigir consulta às tabelas de domínio para interpretar qualificações. O NEXO mantém a evidência e a data de entrada informada, mas não infere percentual de participação ou beneficiário final.

## TCE-RJ — dados abertos estaduais e municipais

O comando `coletar_tcerj` consulta a API oficial do Portal de Dados Abertos do TCE-RJ. Endpoints suportados: `prestacao_contas_estado`, `compras_diretas_estado`, `compras_covid_estado`, `contratos_estado`, `convenios_estado`, `obras_paralisadas_estado`, `situacao_funcional_estado`, `receitas_estado`, `empenho_estado`, `dotacao_estado`, `contrato_estadual`; `prestacao_contas_municipio`, `compras_diretas_municipio`, `compras_covid_municipio`, `concessoes_publicas`, `contratos_municipio`, `convenios_municipio`, `licitacoes`, `situacao_funcional`, `obras_paralisadas`, `gastos_com_pessoal`, `despesas_educacao`, `indicadores_educacao`, `despesas_saude`, `indicadores_saude`, `receitas_municipio`, `receita_despesa`, `dotacao_municipio`, `empenho_municipio`, `licitante_perdedor_municipio`, `licitante_vencedor_municipio`; e `penalidades_ressarcimento_municipio`, `penalidades_ressarcimento_estado`, `pagamento_convenio_tce`, `despesa_total_tce`, `diaria_complementar_tce`, `terceirizados_tce`, `cargos_efetivos_tce`, `estagiarios_tce` e `duodecimo_tce`. Os endpoints paginados aceitam deslocamento (`inicio`) e limite (`limite`); outros endpoints retornam o conjunto disponível em uma única resposta. Ano, município, tipo de contrato, tipo de fornecedor e tipo de penalidade são enviados apenas quando documentados para o endpoint selecionado. O parâmetro `jsonfull` permite solicitar a representação completa quando disponível. A licença publicada é Open Database License (ODbL).

A API informa que os dados refletem os registros enviados pelos jurisdicionados e que completude e consistência são responsabilidade das unidades que os cadastraram. Portanto, o NEXO preserva endpoint, parâmetros, fonte, data, hash e licença, mas não interpreta ausência de registro como ausência de contrato, servidor ou vínculo. Os campos de cada endpoint devem ser mapeados individualmente antes de criar relações automáticas; nesta etapa, o conector preserva os registros como evidências.

## Taxonomia de vínculos públicos implementada

O modelo `PublicRole` já distingue as categorias abaixo. A disponibilidade efetiva de cada categoria depende de haver coletor e evidência oficial suficiente:

- cargos eletivos: titulares, suplentes e mandatos;
- cargos políticos e de direção: ministros, secretários, dirigentes e equivalentes;
- cargos comissionados: assessores, chefias de gabinete e funções de confiança;
- servidores efetivos e empregados públicos;
- vínculos temporários;
- aposentados e pensionistas, quando a publicação e finalidade forem juridicamente adequadas;
- terceirizados e prestadores, somente quando houver publicação oficial pertinente;
- gestores, fiscais, ordenadores de despesa e responsáveis por atos específicos;
- PEPs, conforme definição e janela temporal da fonte;
- representantes legais e sócios de empresas, em bases próprias e com resolução cautelosa.

Não tratar as categorias acima como intercambiáveis. Um PEP não é necessariamente investigado; ocupar cargo público ou ter contrato com o governo não é indício de irregularidade.

## Lacunas de cobertura

A CGU/Portal da Transparência é uma fonte federal e não substitui portais de transparência estaduais e municipais, tribunais de contas, diários oficiais, casas legislativas, tribunais eleitorais e cadastros funcionais específicos. A cobertura de estados e municípios exige conectores próprios, avaliação de termos e validação de schema por órgão.

Antes de afirmar cobertura de uma categoria, o NEXO deve documentar: órgão responsável, abrangência geográfica, período histórico, filtros, campos disponíveis, frequência, limites, taxa de falha e data da última coleta bem-sucedida.

## Regras de interpretação

1. PEP é classificação administrativa de exposição política, não acusação.
2. Homônimos não podem ser fundidos automaticamente apenas pelo nome.
3. Relações societárias, cargos e contratos precisam de vigência temporal.
4. Alertas são hipóteses explicáveis para revisão humana.
5. Ausência de registro não prova ausência de vínculo.
6. Dados pessoais mascarados devem permanecer mascarados; não tentar reidentificação.
7. Toda expansão de fonte exige avaliação de base legal, finalidade, necessidade, proporcionalidade, termos e segurança.


## Camada de entidades, identificadores e relacionamentos

O domínio inicial do NEXO agora distingue entidades canônicas de registros de origem:

- entidades tipadas como pessoa, empresa, órgão público, contrato ou outro;
- identificadores tipados, sempre associados à evidência que os publicou;
- relacionamentos direcionais, tipados e com período de validade opcional;
- evidências vinculadas às entidades e obrigatórias no formulário administrativo de relacionamentos;
- nomes não são únicos e não autorizam fusão automática de homônimos;
- APIs de consulta são autenticadas e somente leitura nesta etapa.

A existência de uma entidade ou relacionamento significa apenas que há um registro estruturado. A interpretação depende da evidência, da vigência, da fonte e da revisão humana. A resolução inicial de identidade já propõe correspondências por identificadores oficiais exatos e exige revisão administrativa justificada. Não há fusão automática. Regras analíticas descritivas também estão implementadas; seus resultados dependem das evidências realmente coletadas.


## Regras analíticas, alertas e revisão

A fundação de governança analítica inclui cadastro versionado de regras, registro de execuções, alertas vinculados à regra/execução e referências de evidência, além de histórico imutável de revisões com usuário, estado anterior, novo estado e justificativa.

Os estados de revisão são operacionais: novo, em revisão, acompanhamento autorizado e descartado. "Acompanhamento autorizado" não significa confirmação de irregularidade. A API de revisão exige usuário administrador e justificativa; consultas permanecem autenticadas e somente leitura.

**Limite atual:** existem regras executáveis para concentração de contratos por fornecedor/órgão, fornecedores em múltiplos órgãos, redes societárias QSA conectadas a fornecedores PNCP, cruzamento entre prestação de contas TSE e contratos PNCP e cruzamento entre Cota Parlamentar e PNCP. São análises descritivas e informativas, não detectores de crime. Os testes automatizados usam dados sintéticos/mocks; antes de interpretar um alerta operacional, confirme a coleta, a evidência e o contexto nas fontes oficiais.


## Primeira regra executável: contratos por fornecedor e órgão

O comando `python manage.py analisar_concentracao_pncp` agrupa registros PNCP armazenados por CNPJ de fornecedor pessoa jurídica e CNPJ do órgão contratante. Conta números de controle PNCP distintos, seleciona a versão mais recentemente coletada de cada contrato e cria alerta informativo quando o grupo atinge o limite configurado (padrão: três contratos).

A regra:
- utiliza os campos publicados `tipoPessoa`, `niFornecedor`, `orgaoEntidade.cnpj` e `numeroControlePNCP`;
- aceita CNPJ numérico e o formato alfanumérico de 14 posições;
- exclui fornecedores identificados como pessoa física;
- vincula todas as evidências do grupo ao alerta e ao relacionamento estruturado;
- gera fingerprint determinístico para evitar alertas duplicados em reexecuções com o mesmo conjunto de contratos;
- não classifica concentração como irregularidade, favorecimento ou cartel.

A análise é limitada às evidências armazenadas no NEXO e ao limite de registros da execução. Não calcula market share, competição, preço de referência, execução financeira, aditivos ou justificativa legal. A interpretação depende de revisão documental e contextual.


## TSE — candidaturas e cargos disputados

O conector `coletar_candidaturas_tse` importa o arquivo CSV nacional de candidaturas do TSE, preservando somente campos públicos necessários para identificar a candidatura, o cargo disputado, a unidade eleitoral, o partido e a situação publicada. CPF, data de nascimento e outros campos não necessários são descartados antes de gerar a evidência.

Cada registro é estruturado como pessoa + identificador eleitoral (ano e código de candidatura) + relação com uma representação do cargo/unidade/ano. A relação é `eleito_para` quando o TSE publica situação iniciada por ELEITO, `suplente_para` quando publica SUPLENTE e `candidatou_se` nos demais casos. **Mesmo `eleito_para` registra o resultado eleitoral publicado; não prova posse, exercício atual ou permanência no mandato.** A situação original permanece na evidência.

A coleta usa o catálogo oficial de Dados Abertos do TSE e o arquivo ZIP da eleição selecionada. O conjunto de 2026 declara escopo Brasil, licença Creative Commons Atribuição e atualização quatro vezes ao dia durante a publicação ativa. A disponibilidade de cada campo e a cobertura histórica dependem do conjunto/ano.


## Portal da Transparência — servidores do Poder Executivo Federal

O comando `coletar_servidores_federais` consulta os endpoints oficiais de órgãos SIAPE e cadastro de servidores. Permite coletar um órgão por vez (`--orgao`) ou percorrer a lista de órgãos (`--todos-orgaos`). Por segurança operacional, a coleta nacional é limitada a dez órgãos por padrão; `--limite-orgaos 0` remove esse limite e pode gerar uma execução longa, sujeita aos limites da API.

O conector estrutura:
- pessoa vinculada a identificador interno SIAPE/Portal da Transparência;
- órgão de lotação e órgão de exercício;
- ficha de cargo efetivo;
- ficha de função/cargo de confiança;
- ficha de vínculo militar, quando publicada;
- evidências associadas a cada vínculo.

**Minimização:** não armazena CPF, CPF mascarado, matrícula, remuneração, dados de pensionistas/representantes ou dados familiares. Os campos funcionais selecionados são armazenados com hash canônico e contexto da consulta.

**Escopo:** somente servidores do Poder Executivo Federal cobertos pelo cadastro SIAPE. Isso não cobre automaticamente Legislativo, Judiciário, estados, municípios, terceirizados ou todos os ocupantes de cargos políticos. A existência de uma ficha não prova, isoladamente, exercício atual; datas e situação devem ser verificadas na evidência. A API exige chave no cabeçalho `chave-api-dados`, configurada por `PORTAL_TRANSPARENCIA_API_KEY`.


## CEIS e CNEP — registros de sanções

O comando `coletar_sancoes_cgu` importa os cadastros oficiais CEIS e CNEP do Portal da Transparência, com paginação e limite de requisições. Os registros são preservados como evidências e relacionados à pessoa ou empresa indicada pela fonte e a uma entidade que representa o registro de sanção.

- Empresas podem ser relacionadas por CNPJ publicado.
- Pessoas físicas são relacionadas pelo identificador interno de pessoa do Portal da Transparência, quando disponível.
- CPF, código pessoal mascarado e dados não necessários são descartados.
- Datas de início/fim, tipo de sanção, órgão sancionador, fundamentação e publicação são preservados na evidência.
- O relacionamento indica que há um registro no cadastro; não substitui consulta à publicação original, análise de vigência, recurso, decisão judicial ou atualização do órgão responsável.

CEIS/CNEP não são cadastros de culpabilidade criminal. O significado jurídico varia conforme a espécie de sanção e a decisão de origem. A API exige chave no cabeçalho `chave-api-dados`.


### Cobertura da coleta PEP

O comando `coletar_peps_cgu` aceita `--todos` para percorrer a paginação sem filtro de função, ou `--descricao-funcao` para consultas específicas. `--max-paginas 0` (padrão) percorre até a API retornar uma página vazia; limites explícitos podem ser usados para ensaios.

O conector mantém somente nome, função, nível, órgão e datas funcionais selecionadas do registro PEP. O campo CPF é excluído antes da serialização e do hash. A classificação PEP continua sendo apenas uma categoria de exposição pública, não uma suspeita ou alerta de irregularidade.


### CEAF — expulsões da Administração Federal

O coletor de sanções também consulta o CEAF (`--tipo ceaf`), preservando a publicação, a espécie de punição, o órgão de lotação e os campos de cargo efetivo/comissão quando publicados. O relacionamento é `consta_no_ceaf`; não é atribuído período de vigência sem datas de início/fim confiáveis no registro.

O CPF da pessoa e o CPF mascarado do objeto de punição são descartados. A associação da pessoa usa o identificador interno do Portal quando disponível; sem identificador estável, o conector mantém a evidência sem fundir registros por nome. CEAF é um registro administrativo de expulsão, não uma conclusão penal.


## Gestão de casos investigativos

A API `/api/cases/` permite criar e manter casos por usuários administradores. Cada caso tem referência NEXO, objetivo, hipótese, escopo, metodologia, limitações, prioridade, classificação e responsável; pode ser vinculado a entidades, relacionamentos, alertas e evidências.

- Casos internos são visíveis a usuários autenticados; casos restritos ficam limitados a administradores.
- Criação e atualização geram eventos de auditoria com ator e alterações relevantes.
- Notas são append-only: podem ser adicionadas, mas não alteradas ou excluídas pela API.
- Eventos e notas têm endpoints de consulta próprios.
- Encerramento registra data; reabertura remove a data de encerramento.
- A gestão de casos organiza trabalho investigativo; não transforma hipótese em fato nem substitui revisão documental.

Endpoints: `/api/cases/`, `/api/case-notes/` e `/api/case-events/`.


## API operacional e painel

O endpoint autenticado `GET /api/dashboard/` retorna contagens calculadas no banco (fontes, evidências, entidades, relacionamentos, alertas, casos e execuções de coleta), além dos cinco alertas e coletas mais recentes. Esses números refletem o que está armazenado no NEXO; não significam que todas as fontes externas foram consultadas em tempo real.

As coleções REST usam paginação por número de página: `page` e `page_size`, com 25 itens por padrão e máximo de 100. Endpoints com busca aceitam `search`. A manutenção de fontes e casos, assim como a revisão de alertas, é restrita a administradores.


## Cadastro estruturado de cargos e vínculos públicos

O modelo `PublicRole` representa separadamente a pessoa, o órgão quando identificado, a designação publicada, a categoria, o período de vigência e a evidência primária. Evidências adicionais podem ser associadas ao mesmo vínculo. O endpoint de consulta é `GET /api/public-roles/`.

Categorias incluem mandato eletivo, cargo político, cargo comissionado, cargo efetivo/de carreira, vínculo temporário, militar, função pública, terceirização publicada, candidatura, resultado eleitoral (eleito ou suplente), classificação PEP, gestor/fiscal de contrato, ordenador de despesa e membro de conselho.

Os coletores CGU PEP, Portal da Transparência de servidores federais e TSE passam a criar registros tipados e vinculados às evidências que os sustentam. Resultado eleitoral não equivale a posse ou exercício de mandato. A classificação PEP não equivale a vínculo atual. Identidades continuam separadas quando não existe identificador oficial suficiente; nomes iguais não são fundidos automaticamente.


## Resolução de identidade — candidatos para revisão

O comando `propor_resolucao_entidades` gera candidatos somente quando identificadores públicos suportados coincidem exatamente após normalização. CNPJ pode ser comparado entre fontes; identificadores oficiais, eleitorais e IBGE exigem compatibilidade do emissor e do tipo de entidade. Não há correspondência automática por nome.

Cada candidato preserva as duas evidências que sustentam a correspondência, o identificador, o emissor, a confiança e a justificativa. A fila é consultável em `/api/entity-resolution-candidates/`. Administradores podem registrar uma decisão justificada (`same_entity` ou `distinct_entities`), gerando evento de auditoria.

A decisão não funde registros, não apaga entidades e não propaga vínculos automaticamente. A consolidação de identidades é uma operação futura separada e exige política de reversão e auditoria.


## Segunda regra executável: fornecedores em múltiplos órgãos

O comando `analisar_rede_fornecedores_pncp` agrupa contratos PNCP por CNPJ de fornecedor PJ e identifica fornecedores com contratos publicados em dois ou mais órgãos distintos, identificados pelo CNPJ do órgão. O resultado gera alerta informativo, relações fornecedor–órgão e referências às evidências de cada contrato.

A regra não classifica atuação em vários órgãos como irregularidade. Não mede competição, market share, preços, execução financeira ou justificativa legal. A amostra é limitada aos registros coletados e ao limite de evidências configurado. A interpretação exige análise documental e contextual.


## Dossiês investigativos

O endpoint autenticado `GET /api/cases/{id}/report/` gera PDF com objetivo, hipótese, escopo, metodologia, conclusão, limitações, entidades, identificadores públicos, cargos/vínculos, relações, alertas, evidências, notas e eventos de auditoria do caso. Casos classificados como restritos permanecem invisíveis a usuários que não sejam staff. O dossiê inclui referências de origem e hashes, além de ressalva explícita de que alertas e hipóteses não são provas ou conclusões de culpa.


## Análise de redes societárias

O comando `analisar_rede_societaria` constrói componentes conectados por relações QSA entre empresas e relações de estabelecimento, e procura componentes que contenham ao menos duas empresas com contratos PNCP publicados. O alerta vincula as relações QSA, os contratos e os órgãos que aparecem nas evidências. É uma triagem documental: o QSA não informa percentuais de participação nem comprova controle, beneficiário final, vigência atual ou irregularidade.


## Prestação de contas eleitorais do TSE

O comando `importar_financas_tse` importa receitas, despesas contratadas e despesas pagas de candidaturas, a partir dos ZIPs oficiais de prestação de contas. A ingestão pode ser limitada por UF ou identificador de candidatura. CNPJ de doadores/fornecedores PJ é preservado para cruzamento com empresas do PNCP; CPF, dados de gênero/raça, endereços, contatos e dados bancários são descartados. Pessoas físicas não são consolidadas por nome.

O comando `analisar_financiamento_pncp` cruza empresas que receberam receitas ou forneceram serviços a campanhas com empresas fornecedoras em contratos PNCP, incluindo conexões societárias documentadas. O alerta é informativo e não avalia legalidade da doação, influência, contrapartida ou irregularidade. O TSE informa a licença Creative Commons Attribution (CC BY) para o conjunto de prestação de contas.


## Câmara dos Deputados — mandatos, cota parlamentar e proposições

O comando `coletar_camara_deputados` consulta a API oficial para identificar deputados por legislatura, registrar mandato eletivo documentado, coletar despesas da Cota Parlamentar e, opcionalmente, proposições de autoria. Fornecedores PJ são relacionados por CNPJ; CPF de fornecedores PF e dados pessoais não necessários são descartados. As datas gerais da legislatura não são apresentadas como datas individuais de exercício. A API informa atualização diária e oferece arquivos históricos de despesas desde 2008. Votações nominais e Senado permanecem fora desta etapa.


## Cruzamento da Cota Parlamentar com contratos PNCP

O comando `analisar_cota_pncp` identifica empresas que aparecem como fornecedoras em despesas da Cota Parlamentar e em contratos PNCP, considerando relações societárias/estabelecimento documentadas. O alerta reúne deputados, empresas, contratos, órgãos e evidências. Fornecedores PF não são vinculados por nome; CPF é descartado. A coincidência não demonstra irregularidade, favorecimento, conflito de interesses ou contrapartida.
