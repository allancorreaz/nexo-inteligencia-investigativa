# Roadmap NEXO — cobertura nacional dentro da infraestrutura gratuita

Objetivo: cobrir, progressivamente e só com **fontes oficiais públicas**, os três
Poderes e as três esferas (federal, estadual, municipal), partidos, empresas e
contratos, além de casos já investigados/arquivados/não provados — sem estourar
a infraestrutura gratuita (Prisma Postgres free: 2 GB e 200 mil operações
SQL/mês; Render free; GitHub Actions).

Princípio inegociável: **presunção de inocência**. Estar em um módulo, ser PEP,
ocupar cargo, ter contrato com o governo ou aparecer em alerta **não** é prova
de irregularidade. Toda afirmação exibida precisa de fonte oficial, data e
evidência preservada (SHA-256).

## Módulos

| Módulo | Quem entra | Fontes oficiais | Viabilidade |
|---|---|---|---|
| Executivo federal | Presidente, vice, ministros, secretários, chefes de gabinete, assessores e servidores | Portal da Transparência/CGU (servidores, PEPs), Diário Oficial da União (nomeações/exonerações), TSE (eleitos) | Viável. Equipes aparecem via servidores/DOU; motoristas e seguranças só quando constam em fonte pública oficial (ex.: quadro de servidores, diárias) — nunca dados privados ou de segurança pessoal |
| Legislativo federal | Deputados, senadores, presidentes da Câmara/Senado/Congresso, assessores | API da Câmara, dados abertos do Senado, TSE, Portal da Transparência (cota/verba) | Viável; Câmara já tem coletor, Senado é o próximo |
| Judiciário / STF | Ministros do STF, presidentes de tribunais, magistrados; possíveis candidatos ao STF apenas quando houver indicação oficial publicada | STF (composição, decisões públicas), CNJ (dados abertos), DOU (indicações/nomeações), Senado (sabatinas) | Parcial: composição e atos públicos sim; "possível candidato" só com ato oficial (indicação/sabatina), nunca especulação |
| Estados | Governadores, vices, secretários, deputados estaduais, equipes | TCEs estaduais (ex.: TCE-RJ já coletado), Assembleias Legislativas, Diários Oficiais estaduais, TSE | Viável por estado, um conector por vez; começar RJ e expandir por demanda |
| Municípios | Prefeitos, vices, vereadores (5.571 municípios), secretários | TSE (eleitos de todos os municípios), TCEs/TCMs, portais de transparência municipais, IBGE (base territorial já coletada) | Eleitos via TSE: viável nacional. Equipes municipais: só onde houver portal estruturado |
| Partidos | Partidos, presidentes nacionais/estaduais, dirigentes, finanças | TSE (registro de partidos, dirigentes, prestação de contas, fundo partidário/eleitoral) | Viável via arquivos oficiais do TSE |
| Casos e investigações | Pessoas/empresas sob investigação, casos arquivados, não provados, condenados — sempre com status e fonte | CGU (CEIS/CNEP/CEAF, acordos de leniência), TCU/TCEs (acórdãos, penalidades), Judiciário apenas atos públicos oficiais | Parcial e cuidadoso: só o que órgão oficial publicou; inquérito sigiloso não entra; status sempre datado |
| Empresas e contratos | Fornecedores, sócios, contratos, compras diretas | PNCP, TCEs, QSA/Receita (seletivo por CNPJ), Portal da Transparência | Viável; já há PNCP, TCE-RJ, QSA seletivo e cruzamento sancionados × TCE-RJ |

### O que NÃO é viável (e não será feito)

- Dados privados: endereços, telefones, CPF completo, rotinas, segurança
  pessoal de autoridades, dados de familiares sem função pública.
- Seguranças/motoristas/equipes "ocultas": só entram se constarem em fonte
  pública oficial (quadro de pessoal, diárias, DOU). Sem fonte, sem registro.
- Especulação sobre candidatos a cargos (STF etc.) sem ato oficial.
- Vazamentos, dados de origem ilícita ou sigilosos.
- Fusão de homônimos por nome; reidentificação de dados mascarados.

## Rotulagem de casos (obrigatória)

Todo caso/pessoa investigada exibida precisa de: **status**, **órgão**,
**fonte oficial**, **data do ato** e **evidência**. Status possíveis:

- `sob_investigacao` — órgão oficial declarou investigação em curso (dizer qual e desde quando).
- `denunciado` / `reu` — denúncia aceita pela Justiça (ainda sem condenação).
- `condenado` — condenação, indicando instância e se transitou em julgado.
- `absolvido` — absolvição.
- `arquivado` — arquivamento, com motivo oficial quando publicado.
- `nao_provado` — encerrado sem comprovação; exibir com o mesmo destaque do início.
- `sancionado_administrativo` — CEIS/CNEP/CEAF etc.; sanção administrativa não é condenação criminal; indicar período e âmbito.
- `acordo` — leniência/colaboração, nos termos publicados pelo órgão.

Regras: atualizar o status quando a fonte mudar; nunca apagar o desfecho
favorável; alerta analítico do NEXO é **sinal para revisão humana**, jamais
acusação; padrões semelhantes em quem não está sob investigação são hipóteses
estatísticas rotuladas como tal.

## Cadência de coleta (para caber no Prisma free)

Orçamento: 200 mil operações SQL/mês ≈ 6,5 mil/dia. Uma rodada pesada
(TCE-RJ completa) já consumiu ~50 min e milhares de gravações; portanto:

- **Diário de madrugada (leve):** IBGE (só deltas), CGU sanções/PEPs
  (amostra incremental), PNCP janela curta (últimos dias), análises/alertas.
  Meta: ≤ 2 mil operações/dia.
- **Semanal (pesado, um tema por dia):** seg TCE-RJ contratos; ter TCE-RJ
  compras; qua Câmara; qui Senado/TCU; sex TSE/partidos; sáb QSA seletivo dos
  CNPJs alertados; dom manutenção (grafo, resolução de entidades).
- **Mensal (cadastro):** eleitos TSE, dirigentes partidários, composição
  STF/tribunais, servidores federais por órgão, revisão de termos das fontes.
- **Sob demanda:** investigação específica (CNPJ, órgão, município).

Regras de economia: gravar só deltas (hash já deduplica evidências), paginar
com limite, análises sobre amostras limitadas, nunca `pg_dump` completo
rotineiro (foi o que estourou o Neon), monitorar uso do Prisma mensalmente.
Armazenamento: evidências são o maior custo; 2 GB comportam a fase atual com
folga se o payload bruto for enxuto (campos selecionados, não o JSON inteiro
quando ele for gigante).

## Fases priorizadas

1. **Agora (feito/em curso):** IBGE, CGU (PEP/CEIS/CNEP/CEAF), TCE-RJ,
   PNCP (quando o certificado voltar), alerta sancionados × contratos,
   dashboard por módulos, coleta diária leve automática.
2. **Congresso completo:** coletor do Senado (senadores, verba, assessores),
   votações nominais da Câmara, presidentes das Casas.
3. **Eleitos do país inteiro:** importação TSE de prefeitos, vereadores,
   governadores, deputados estaduais/federais, senadores, presidente/vice —
   um cadastro nacional de mandatos com partido e município/UF.
4. **Partidos:** dirigentes e presidentes (nacional/estadual), contas e fundos.
5. **Executivo federal:** servidores por órgão (Presidência, ministérios),
   nomeações do DOU para chefias/gabinetes.
6. **Judiciário:** composição STF/tribunais superiores, presidentes, atos
   públicos; indicações oficiais em andamento.
7. **Casos:** módulo com status rotulado (acima), começando por CGU/TCU/TCEs;
   linha do tempo por pessoa/empresa com desfechos.
8. **Estados/municípios:** novos TCEs e assembleias por prioridade (RJ → SP/MG),
   sempre um conector validado por vez.
9. **Análises de padrão:** concentração de fornecedores, sancionado
   contratando, sócio de empresa contratada em cargo público, doador ×
   contrato — sempre como hipótese revisável.

Cada fase só entra com: fonte oficial documentada, termos revisados, coletor
com teste, limite de volume compatível com o orçamento e rótulos de status.
