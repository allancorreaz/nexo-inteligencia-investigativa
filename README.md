# NEXO — Inteligência Investigativa

Plataforma em desenvolvimento para coleta, preservação, organização e análise de dados públicos oficiais no Brasil. O NEXO produz informações rastreáveis e hipóteses explicáveis para revisão humana; não determina culpa e não transforma correlação em prova.

## O que está implementado

- Backend em Python 3.12, Django 5.2 e Django REST Framework.
- Registro de fontes, execuções de coleta e evidências com SHA-256; arquivos JSON canônicos arquivados em armazenamento persistente e verificados pelo hash.
- Catálogo inicial idempotente das fontes públicas com conectores implementados.
- Coletor PNCP para contratos públicos, com consulta paginada e limites por execução.
- Coletor CGU para PEPs com paginação completa opcional e minimização de CPF.
- Coletores CGU para CEIS, CNEP e CEAF.
- Coletor do Portal da Transparência para servidores do Poder Executivo Federal, por órgão SIAPE, cargo e função.
- Coletor TSE para candidaturas, resultados eleitorais e suplências, com CPF excluído.
- Catálogo territorial IBGE com estados e municípios relacionados por código oficial.
- Camada inicial de entidades, identificadores oficiais e relacionamentos tipados/temporais, sempre associados a evidências.
- Cadastro versionado de regras analíticas, execuções, alertas com evidências e fluxo de revisão humana com trilha de auditoria.
- Gestão de casos investigativos com classificação interna/restrita, atribuição, notas append-only e eventos auditáveis.
- Primeira análise descritiva executável do PNCP: contagem de contratos distintos por CNPJ de fornecedor PJ e órgão, com deduplicação por número de controle e fingerprint para idempotência.
- Fila de resolução de identidade baseada em identificadores oficiais exatos, com evidências de ambos os registros, revisão administrativa justificada e sem fusão automática.
- Cadastro estruturado de cargos e vínculos públicos, com taxonomia distinta para mandato, cargo comissionado, efetivo, temporário, militar, candidatura, suplência, resultado eleitoral, PEP e funções de gestão/fiscalização; cada registro exige evidência primária.
- Interface web conectada à API autenticada: login/logout, indicadores reais do banco, alertas recentes com revisão justificada, gestão de casos e histórico, além de explorador pesquisável e paginado de entidades, cargos/vínculos, relacionamentos, fontes, evidências, coletas e alertas.
- API com autenticação por token, sessão do usuário, logout com revogação, paginação e pesquisa para fontes, execuções, evidências, entidades, cargos/vínculos públicos, relacionamentos, alertas e casos; painel de indicadores do banco. Health check e consulta PNCP read-only públicos.
- Testes automatizados e GitHub Actions para validação do backend.

## Grafo investigativo

A página `web/graph.html` permite pesquisar entidades e explorar vizinhanças de relacionamentos documentados. A API autenticada `GET /api/entities/{id}/graph/?depth=2&max_nodes=50` percorre relações em ambas as direções, limita a profundidade a 3 níveis e a quantidade de nós a 200, exclui relações rejeitadas ou sem evidência e retorna fonte, URL, hash e data das evidências. A proximidade no grafo não implica causalidade nem irregularidade.

## O que ainda não está implementado

O NEXO ainda não possui cobertura integral de todos os cargos públicos, servidores, assessores, suplentes, terceirizados ou vínculos funcionais de todos os entes federativos. A camada atual estrutura entidades e relações, mas não realiza resolução automática de identidade. O cadastro e a revisão de alertas existem, porém a primeira regra PNCP é apenas descritiva e depende do recorte já coletado. Ainda faltam outras regras validadas, expansão de fontes e implantação de produção. Os arquivos arquivados atualmente são representações JSON canônicas dos registros selecionados, não cópias byte a byte das respostas HTTP ou documentos originais. Essas capacidades exigem fontes específicas, modelagem, validação jurídica, testes e infraestrutura.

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
- [Implantação de produção](docs/DEPLOYMENT.md)
- [Agendamento de coletas](docs/COLLECTION_SCHEDULING.md)

## Segurança, privacidade e uso responsável

Use apenas dados legitimamente acessíveis, respeitando finalidade, necessidade, proporcionalidade, LGPD, termos e limites das fontes. Não acessar dados sigilosos, comunicações privadas, credenciais ou bases vazadas. Não tentar reidentificar identificadores mascarados. PEP, cargo público, contrato, vínculo societário ou alerta analítico não constituem, isoladamente, indício de crime.

O hash SHA-256 é calculado sobre a representação JSON canônica do registro selecionado pelo coletor e também verificado no arquivo arquivado. Isso permite detectar alterações nessa representação, mas não comprova autoria, veracidade ou integridade dos bytes HTTP originais.

## Interface

A pasta `web/` contém a interface autenticada, com dashboard, investigações, explorador de dados e grafo de relacionamentos documentados. Os indicadores refletem o banco local e não significam consulta em tempo real a todas as fontes externas. A cobertura analítica depende das coletas executadas e dos relacionamentos efetivamente documentados.


## Publicação da interface

A publicação automática no GitHub Pages é opt-in: configure o Pages do repositório para usar GitHub Actions e defina a variável de repositório `NEXO_ENABLE_GITHUB_PAGES=true`. O workflow permanece desativado por padrão para não publicar a interface sem uma decisão explícita de hospedagem/visibilidade. A API Django ainda precisa de hospedagem própria, HTTPS, banco persistente e configuração CORS compatível; GitHub Pages publica apenas os arquivos estáticos.
