# NEXO — Inteligência Investigativa

**Status: em desenvolvimento.** Projeto pessoal, sem lançamento comercial. Privacidade, termos e cookies estão na interface web (`frontend/src/components/legal.tsx`).

Plataforma que coleta dados públicos oficiais do Brasil, preserva cada registro como evidência com hash SHA-256, cruza entidades e gera alertas para revisão humana. O NEXO produz informações rastreáveis e hipóteses explicáveis; não determina culpa e não transforma correlação em prova.

![Visão geral do NEXO](docs/img/nexo-visao-geral.png)

**Dados reais no snapshot atual:** 43.975 evidências · 25.673 entidades · 35.769 relacionamentos · 65 alertas · 15 fontes oficiais ativas. Apresentação completa, arquitetura e limitações: [docs/APRESENTACAO.md](docs/APRESENTACAO.md).

**Stack:** Python 3.12 · Django 5.2 · DRF · SQLite (snapshot) · GitHub Actions · Render · Cloudflare · JavaScript puro.

**Arquitetura em uma linha:** o GitHub Actions coleta as fontes oficiais todo dia e publica um banco SQLite verificado por SHA-256; a API no Render baixa, confere e serve em modo somente leitura, sem banco hospedado e sem custo.

## Backup e restauração

Os backups são criptografados com GPG (chave pública em `ops/nexo-backup-public.asc`). Os procedimentos de restauração e a operação da produção ficam em repositório privado.

## O que está implementado

- Backend em Python 3.12, Django 5.2 e Django REST Framework.
- Registro de fontes, execuções de coleta e evidências com SHA-256; representações JSON canônicas preservadas no PostgreSQL (JSONB) e verificadas no download autenticado.
- Catálogo inicial idempotente das fontes públicas com conectores implementados.
- Coletor PNCP para contratos públicos, com consulta paginada e limites por execução.
- Coletor CGU para PEPs com paginação completa opcional e minimização de CPF.
- Coletores CGU para CEIS, CNEP e CEAF.
- Coletor do TCE-RJ com 40 endpoints oficiais estaduais, municipais e de transparência, com paginação, filtros e preservação de evidências.
- Importador seletivo do Quadro de Sócios e Administradores (QSA) da Receita Federal por CNPJ-base, descartando CPF e dados de representantes.
- Coletor do Portal da Transparência para servidores do Poder Executivo Federal, por órgão SIAPE, cargo e função.
- Coletores TSE para candidaturas, resultados eleitorais, suplências e prestação de contas de campanha (receitas/despesas), com CPF e dados pessoais sensíveis excluídos.
- Coletor da Câmara dos Deputados para mandatos, Cota Parlamentar e proposições legislativas, com fornecedores PJ ligados por CNPJ e CPF descartado.
- Análise cruzada entre fornecedores da Cota Parlamentar e contratos PNCP, com evidências e limitações explícitas.
- Catálogo territorial IBGE com estados e municípios relacionados por código oficial.
- Camada inicial de entidades, identificadores oficiais e relacionamentos tipados/temporais, sempre associados a evidências.
- Cadastro versionado de regras analíticas, execuções, alertas com evidências e fluxo de revisão humana com trilha de auditoria.
- Gestão de casos investigativos com classificação interna/restrita, atribuição, notas append-only e eventos auditáveis.
- Regras analíticas descritivas para fornecedores com múltiplos contratos por órgão e fornecedores presentes em múltiplos órgãos.
- Análise de redes societárias que conecta relações QSA entre empresas e contratos PNCP, com evidências e limitações metodológicas explícitas.
- Cruzamento de empresas com movimentação financeira de campanha com fornecedores de contratos PNCP, usando CNPJ e relações societárias documentadas, sem inferir influência ou irregularidade.
- Fila de resolução de identidade baseada em identificadores oficiais exatos, com evidências de ambos os registros, revisão administrativa justificada e sem fusão automática.
- Cadastro estruturado de cargos e vínculos públicos, com taxonomia distinta para mandato, cargo comissionado, efetivo, temporário, militar, candidatura, suplência, resultado eleitoral, PEP e funções de gestão/fiscalização; cada registro exige evidência primária.
- Interface web autenticada: login/logout, dashboard, gestão de casos, perfis investigativos de entidades, grafo navegável, explorador pesquisável, alertas revisáveis e exportação de dossiês em PDF.
- API com autenticação por token, sessão do usuário, logout com revogação, paginação e pesquisa para fontes, execuções, evidências, entidades, cargos/vínculos públicos, relacionamentos, alertas e casos; painel de indicadores do banco. Health check e consulta PNCP read-only públicos.
- Suíte com 136 testes automatizados, executada em SQLite e PostgreSQL 16 no GitHub Actions; verificações de segurança Django, build do contêiner e teste integrado de backup/restauração com recuperação de evidência.

## Inteligência investigativa

O NEXO oferece perfis documentais por entidade, grafo de relacionamentos e dossiês PDF por caso. A API autenticada `GET /api/entities/{id}/graph/?depth=2&max_nodes=50` percorre relações em ambas as direções, limita a profundidade a 3 níveis e a quantidade de nós a 200, exclui relações rejeitadas ou sem evidência e retorna fonte, URL, hash e data das evidências. O perfil reúne identificadores, cargos, vínculos, relações, alertas e arquivos canônicos. O dossiê PDF reúne objetivo, hipótese, escopo, metodologia, entidades, relações, alertas, evidências, notas e auditoria. A proximidade no grafo não implica causalidade nem irregularidade.

## O que ainda não está implementado

A cobertura nacional ainda não é integral: nesta etapa há conectores nacionais e cobertura específica do TCE-RJ, mas não conectores próprios para todos os tribunais de contas, estados e municípios. Os 40 endpoints TCE-RJ preservam evidências; o mapeamento de campos e relações ainda depende de validação individual por endpoint. O QSA da Receita Federal é importado seletivamente a partir dos ZIPs oficiais, não baixado automaticamente, e a identidade de pessoas físicas não é consolidada por nome. A resolução de identidade usa identificadores oficiais e revisão humana; não há fusão automática. As regras analíticas são descritivas e dependem dos dados efetivamente coletados. O ambiente de validação atual está publicado em Render (API e interface estática), com banco SQLite gerado pelo GitHub Actions e baixado na inicialização (sem banco hospedado). Ele está em planos gratuitos e ainda não tem aceite operacional de produção; a composição Docker documentada é uma alternativa de implantação com controle próprio da infraestrutura. Os arquivos arquivados são representações JSON canônicas dos registros selecionados, não cópias byte a byte das respostas HTTP ou documentos originais.

A base PEP da CGU não é um cadastro completo de agentes públicos. A cobertura estadual e municipal dependerá de conectores próprios para portais, diários oficiais, tribunais de contas, casas legislativas e demais fontes oficiais. Ausência de registro não prova ausência de vínculo.

## Início rápido — Windows / PowerShell

```powershell
cd .\backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py registrar_fontes_publicas
python manage.py check
python manage.py test
```

Para executar a API:

```powershell
python manage.py runserver 8001
```

A API ficará em `http://127.0.0.1:8001/api/`.

## Coletores

No diretório `backend`:

```powershell
# Importar as 27 UFs e os municípios disponíveis no serviço oficial do IBGE
python manage.py coletar_ibge

# Importar candidaturas do TSE (arquivo nacional; limite opcional para ensaio)
python manage.py coletar_candidaturas_tse --ano 2026 --limite-registros 1000

# Importar receitas e despesas de campanha do TSE (ZIP oficial, limitado à UF RJ)
python manage.py importar_financas_tse --ano 2026 --familia receitas --arquivo D:\\Dados\\prestacao_de_contas_eleitorais_candidatos_2026.zip --uf RJ

# Cruzar empresas doadoras com fornecedores em contratos PNCP
python manage.py analisar_financiamento_pncp --ano-eleitoral 2026

# Consultar opções do coletor PNCP
python manage.py coletar_pncp --help

# Coletar um recorte de PEPs (requer chave da CGU em backend/.env)
# Coletar PEPs sem filtro de função (paginação completa)
python manage.py coletar_peps_cgu --todos

# Ou consultar uma função específica
python manage.py coletar_peps_cgu --descricao-funcao "Presidente" --pagina-inicial 1 --max-paginas 1

# Coletar cadastros CEIS e CNEP (exige chave CGU)
python manage.py coletar_sancoes_cgu --tipo todos --max-paginas 2

# Coletar servidores federais de um órgão SIAPE específico (exige chave CGU)
python manage.py coletar_servidores_federais --orgao 26276 --vinculo ambos

# Coletar todos os órgãos SIAPE (operação longa; limite 10 por padrão)
python manage.py coletar_servidores_federais --todos-orgaos --limite-orgaos 10

# Analisar a amostra PNCP já armazenada (limite padrão: 3 contratos por fornecedor/órgão)
python manage.py analisar_concentracao_pncp --minimo-contratos 3
```

Consulte [backend/README.md](backend/README.md) para detalhes, limites e configuração de credenciais.

## Documentação

- [Arquitetura](docs/ARCHITECTURE.md)
- [Cobertura e fontes](docs/coverage-and-sources.md)
- [Demonstração](docs/DEMO.md)
- [Testes do backend](backend/TESTING.md)
- [Critérios de aceite e pendências operacionais](docs/ACCEPTANCE_CHECKLIST.md)
- [Histórico de versões](CHANGELOG.md)
- [Implantação de produção](docs/DEPLOYMENT.md)
- [Agendamento de coletas](docs/COLLECTION_SCHEDULING.md)

## Verificação de fontes em tempo real

O workflow [NEXO live public-source smoke tests](.github/workflows/live-public-sources.yml) foi adicionado para consultar as APIs oficiais do IBGE e PNCP diariamente e também pode ser iniciado manualmente pela aba Actions. Ele verifica a importação territorial real e a persistência de contratos PNCP em banco descartável do CI. A existência do workflow não significa que uma execução já tenha sido realizada; consulte o histórico de execuções antes de considerar uma fonte homologada.

## Segurança, privacidade e uso responsável

Use apenas dados legitimamente acessíveis, respeitando finalidade, necessidade, proporcionalidade, LGPD, termos e limites das fontes. Não acessar dados sigilosos, comunicações privadas, credenciais ou bases vazadas. Não tentar reidentificar identificadores mascarados. PEP, cargo público, contrato, vínculo societário ou alerta analítico não constituem, isoladamente, indício de crime.

O hash SHA-256 é calculado sobre a representação JSON canônica do registro selecionado pelo coletor e também verificado no arquivo arquivado. Isso permite detectar alterações nessa representação, mas não comprova autoria, veracidade ou integridade dos bytes HTTP originais.

## Interface

A pasta `web/` contém a interface autenticada, com dashboard, investigações, explorador de dados e grafo de relacionamentos documentados. Os indicadores refletem o banco local e não significam consulta em tempo real a todas as fontes externas. A cobertura analítica depende das coletas executadas e dos relacionamentos efetivamente documentados.


## Publicação da interface

A publicação automática no GitHub Pages é opt-in: configure o Pages do repositório para usar GitHub Actions e defina a variável de repositório `NEXO_ENABLE_GITHUB_PAGES=true`. O workflow permanece desativado por padrão para não publicar a interface sem uma decisão explícita de hospedagem/visibilidade. A API Django ainda precisa de hospedagem própria, HTTPS, banco persistente e configuração CORS compatível; GitHub Pages publica apenas os arquivos estáticos.

## Autor

<img src="web/assets/autor.jpg" width="96" align="left" alt="Foto de Allan De Melo Correa" style="border-radius:50%; margin-right:16px">

**Allan De Melo Correa**: desenvolvedor backend, formado em Análise e Desenvolvimento de Sistemas.

Concepção, arquitetura, desenvolvimento e implantação do NEXO.

[Portfólio](https://contatoallancorrea.com.br) · [GitHub](https://github.com/allancorreaz)

<br clear="left">

© 2026 Allan De Melo Correa. Todos os direitos reservados.

