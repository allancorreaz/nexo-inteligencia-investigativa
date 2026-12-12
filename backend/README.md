# NEXO API e coletores

Backend em Django REST Framework para catálogo de fontes, execuções de ingestão, evidências e território nacional.

## Requisitos

- Python 3.12
- Acesso à internet para executar coletores
- SQLite para desenvolvimento; PostgreSQL recomendado para ambiente compartilhado
- Chave da API do Portal da Transparência da CGU para os coletores PEP, servidores federais, CEIS, CNEP e CEAF

## Instalação local (PowerShell)

Na raiz do repositório:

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

Edite `.env` e configure `PORTAL_TRANSPARENCIA_API_KEY` somente se for executar o coletor da CGU. Nunca envie esse arquivo ao Git.

## Executar a API e criar o primeiro administrador

```powershell
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 8001
```

Em outro terminal, na raiz do repositório, sirva a interface estática:

```powershell
python -m http.server 8080 --directory web
```

Abra `http://127.0.0.1:8080`. A interface usa a API em `http://127.0.0.1:8001/api` por padrão. Se mudar a origem da interface, inclua a origem exata em `NEXO_CORS_ALLOWED_ORIGINS` no `.env` e reinicie o backend.

Não existe cadastro público de usuários. Crie contas pelo comando `createsuperuser` ou pelo Django Admin. A autenticação da interface deve usar `Authorization: Token <token>`; o token deve ser mantido apenas em sessão segura do cliente e transmitido exclusivamente por HTTPS em produção. Os tokens têm validade padrão de 12 horas (`NEXO_TOKEN_TTL_SECONDS`) e são revogados no logout ou quando expiram.

- `GET /api/health/` — health check técnico, público.
- `GET /api/pncp/contracts/?page=1&page_size=20` — consulta somente evidências de contratos PNCP já coletadas; público e somente leitura.
- `POST /api/auth/token/` — autentica usuário/senha e retorna token de acesso.
- `GET /api/auth/me/` — retorna o usuário autenticado e seu nível administrativo.
- `POST /api/auth/logout/` — revoga o token apresentado.
- `GET /api/dashboard/` — indicadores agregados do banco; exige autenticação por token ou sessão.
- `/api/sources/`, `/api/ingestion-runs/`, `/api/evidence/`, `/api/entities/`, `/api/entity-identifiers/`, `/api/relationships/`, `/api/public-roles/`, `/api/entity-resolution-candidates/`, `/api/alerts/`, `/api/cases/` — coleções protegidas por autenticação.
- `GET /api/evidence/{id}/download/` — download autenticado do arquivo JSON canônico, após nova verificação SHA-256; resposta privada e sem cache.
- `GET /api/cases/{id}/report/` — exporta dossiê PDF autenticado do caso, com entidades, identificadores públicos, cargos/vínculos, relações, alertas, evidências, notas e trilha de auditoria; casos restritos exigem staff.
- `GET /api/entities/{id}/profile/` — perfil autenticado com identificadores, vínculos, relações, alertas e evidências associadas.
- `GET /api/entities/{id}/graph/?depth=2&max_nodes=50` — grafo autenticado de relacionamentos documentados, bidirecional e limitado; inclui evidências associadas às arestas e exclui relações rejeitadas ou sem evidência. Escritas em fontes/casos e revisão de alertas exigem usuário administrador.
- Coleções usam paginação `page` e `page_size` (padrão 25, máximo 100). Endpoints com busca aceitam `?search=termo`.

## Catálogo de fontes públicas

Antes de explorar a saúde das fontes no painel, registre os conectores implementados:

```powershell
python manage.py registrar_fontes_publicas
```

O comando cadastra as fontes em preparação sem sobrescrever status, revisão de termos ou data da última coleta de fontes já existentes. Uma fonte só passa a ativa após uma coleta bem-sucedida.

## Coletores disponíveis

### Território IBGE

```powershell
python manage.py coletar_ibge
```

Importa as 27 unidades da federação e os municípios publicados pelo serviço oficial do IBGE, relacionando cada município à sua UF por código IBGE. A execução é idempotente: atualiza os cadastros e não duplica evidências com o mesmo hash.

### Contratos PNCP

```powershell
python manage.py coletar_pncp --help
```

Exemplo de coleta limitada (datas no formato AAAAMMDD):

```powershell
python manage.py coletar_pncp --data-inicial 20261201 --data-final 20261202 --pagina-inicial 1 --max-paginas 1 --tamanho-pagina 10
```

### Pessoas Expostas Politicamente — CGU

Obtenha a chave por meio do Portal da Transparência e configure-a no `.env`. É possível consultar uma função específica ou percorrer toda a paginação sem filtro:

```powershell
# Recorte de teste
python manage.py coletar_peps_cgu --descricao-funcao "Presidente" --max-paginas 1

# Consulta sem filtro, até a API retornar página vazia
python manage.py coletar_peps_cgu --todos
```

O coletor exclui CPF dos campos armazenados. A base PEP não equivale a uma relação completa de todos os servidores ou ocupantes de cargos públicos.

## Evidências e integridade

Cada evidência dos coletores PNCP, IBGE, PEP, CEIS/CNEP/CEAF, servidores federais e TSE também possui um arquivo JSON canônico endereçado pelo conteúdo em `MEDIA_ROOT/evidence/`. O caminho relativo fica em `Evidence.storage_key`; o SHA-256 do arquivo é conferido antes de gravar e a gravação é idempotente. O conteúdo arquivado corresponde aos campos públicos normalizados selecionados pelo conector. **Não é uma cópia byte a byte da resposta HTTP, do ZIP/CSV original ou do documento publicado na origem**, e não comprova autoria ou veracidade. Em produção, `NEXO_MEDIA_ROOT` deve apontar para volume persistente com backup e controles de acesso; o diretório não é exposto como mídia pública pelo Django.

## Agendamento de coletas

Consulte [docs/COLLECTION_SCHEDULING.md](../docs/COLLECTION_SCHEDULING.md) para automatizar coletas recorrentes no Windows e registrar logs e falhas.

## Implantação de produção

Consulte [docs/DEPLOYMENT.md](../docs/DEPLOYMENT.md) para a composição Docker de produção, PostgreSQL, Gunicorn, Nginx, volume privado de evidências, HTTPS e backups.

## Segurança

- Não versione `.env`, chaves ou credenciais.
- Não consulte endpoints restritos da CGU nem tente reidentificar documentos pessoais mascarados.
- Respeite termos, documentação, limites e disponibilidade das fontes.
- A API de contratos é pública e somente leitura; os demais endpoints exigem autenticação.
- Antes de publicar o serviço, configure `NEXO_SECRET_KEY`, `NEXO_DEBUG=0`, hosts, HTTPS, CORS, CSRF, banco gerenciado, backups, monitoramento e política de acesso.


### Servidores do Poder Executivo Federal

```powershell
# Um órgão SIAPE
python manage.py coletar_servidores_federais --orgao 26276 --vinculo ambos

# Até dez órgãos (limite padrão)
python manage.py coletar_servidores_federais --todos-orgaos --limite-orgaos 10
```

A coleta nacional completa pode ser longa e está sujeita aos limites da API. Para percorrer todos os órgãos, use `--limite-orgaos 0`. O conector não armazena CPF, matrícula ou remuneração.

### CEIS, CNEP e CEAF

```powershell
# Todos os três cadastros, com duas páginas por cadastro para ensaio
python manage.py coletar_sancoes_cgu --tipo todos --max-paginas 2

# Apenas CEAF
python manage.py coletar_sancoes_cgu --tipo ceaf
```

Os registros são evidências administrativas, não conclusões criminais. CPF e identificadores pessoais mascarados são descartados.

### Candidaturas e resultados eleitorais — TSE

```powershell
python manage.py coletar_candidaturas_tse --ano 2026 --limite-registros 1000
```

O coletor importa o arquivo ZIP oficial, preserva campos eleitorais selecionados e exclui CPF/data de nascimento. Candidatura, resultado eleitoral, suplência, posse e exercício de mandato são conceitos distintos.

### Câmara dos Deputados — parlamentares, cota e proposições

```powershell
# Deputados da legislatura atual e despesas da cota parlamentar de 2026
python manage.py coletar_camara_deputados --ano 2026

# Limitar a deputados do RJ e coletar proposições de autoria
python manage.py coletar_camara_deputados --ano 2026 --uf RJ --include-proposicoes

# Ensaio limitado
python manage.py coletar_camara_deputados --ano 2026 --max-deputados 5 --max-paginas-despesas 1
```

O conector descobre a legislatura atual na API oficial, registra deputados por identificador oficial, cria PublicRole de mandato eletivo e importa despesas da Cota Parlamentar. CNPJ de fornecedor PJ é preservado para cruzamento com PNCP; CPF de fornecedor PF é descartado e a pessoa não é consolidada por nome. A coleta opcional de proposições cria entidades legislativas e relações de autoria. O período individual do mandato não é inferido a partir das datas gerais da legislatura. Votações nominais e dados do Senado ainda não fazem parte deste conector.

### Prestação de contas eleitorais — receitas e despesas do TSE

O importador lê o ZIP oficial do TSE em streaming, sem extrair o CSV inteiro para memória. É possível fornecer o arquivo local ou solicitar download explícito. Selecione uma UF ou IDs de candidaturas para limitar o volume.

```powershell
python manage.py importar_financas_tse --ano 2026 --familia receitas --arquivo D:\Dados\prestacao_de_contas_eleitorais_candidatos_2026.zip --uf RJ --max-registros 50000
python manage.py importar_financas_tse --ano 2026 --familia despesas-contratadas --arquivo D:\Dados\prestacao_de_contas_eleitorais_candidatos_2026.zip --uf RJ
python manage.py importar_financas_tse --ano 2026 --familia despesas-pagas --arquivo D:\Dados\prestacao_de_contas_eleitorais_candidatos_2026.zip --uf RJ
```

Famílias suportadas: receitas, despesas-contratadas e despesas-pagas. Para baixar o ZIP diretamente do CDN oficial, substitua --arquivo pelo parâmetro --download; os arquivos podem ser muito grandes. A importação nacional irrestrita exige --todos-registros. O identificador de candidatura é associado ao registro TSE existente por ano e SQ_CANDIDATO. Empresas são relacionadas por CNPJ; CPFs, dados de gênero/raça, endereços, contatos e dados bancários são descartados. Pessoas físicas não são consolidadas por nome.

A análise cruzada com contratos públicos é executada separadamente:

```powershell
python manage.py analisar_financiamento_pncp --ano-eleitoral 2026 --minimo-movimentacoes 1 --minimo-contratos 1
```

A presença de uma empresa em registros de doação e contratos públicos é apenas uma conexão documental, não uma conclusão de influência ou irregularidade.

### Receita Federal — Quadro de Sócios e Administradores (QSA)

O importador processa arquivos ZIP oficiais Socios*.zip, mas exige CNPJ-base para limitar a operação a empresas de interesse. Baixe os arquivos da competência desejada no repositório de dados abertos da Receita Federal e informe os arquivos necessários (a competência é um retrato mensal).

```powershell
python manage.py importar_qsa_rfb --arquivo D:\Dados\Socios0.zip --arquivo D:\Dados\Socios1.zip --cnpj-base 12345678 --competencia 2026-10 --source-url https://www.gov.br/receitafederal/dados
```

O comando pode receber vários --arquivo e vários --cnpj-base. Para cada registro importado, cria relações societárias sustentadas por evidência. CNPJ de sócio PJ é preservado; CPF de sócio PF, CPF e nome de representante legal e faixa etária são descartados. Sócios PF não são consolidados por nome, pois homônimos não são identificadores confiáveis. A data de entrada na sociedade é registrada como início declarado, mas a relação não é considerada vigente sem confirmação atualizada.

Consulte o layout oficial da RFB e a documentação de cobertura antes de importar uma competência.

### TCE-RJ — contratos, licitações e dados funcionais estaduais/municipais

A API oficial do TCE-RJ oferece 40 endpoints de prestação de contas, compras, contratos, convênios, licitações, obras, pessoal, receitas, despesas, empenhos, dotações, penalidades e transparência estadual/municipal. O conector preserva cada registro como evidência JSON canônica, incluindo endpoint, parâmetros, URL, licença ODbL e limitações de completude. Ele não cria vínculos de pessoas/empresas automaticamente até que os campos específicos de cada endpoint sejam mapeados e validados.

Exemplos:

```powershell
python manage.py coletar_tcerj --endpoint contratos_municipio --ano 2025 --municipio itaguai --limite-pagina 500 --max-paginas 2
python manage.py coletar_tcerj --endpoint licitacoes --ano 2025 --municipio itaguai --jsonfull
python manage.py coletar_tcerj --endpoint compras_diretas_municipio --ano 2025 --municipio itaguai
python manage.py coletar_tcerj --endpoint empenho_municipio --ano 2025 --municipio itaguai
python manage.py coletar_tcerj --endpoint contrato_estadual --ano 2025
python manage.py coletar_tcerj --endpoint receitas_estado --ano 2025
python manage.py coletar_tcerj --endpoint situacao_funcional --ano 2025 --municipio itaguai
python manage.py coletar_tcerj --endpoint terceirizados_tce
python manage.py coletar_tcerj --endpoint cargos_efetivos_tce
python manage.py coletar_tcerj --endpoint penalidades_ressarcimento_municipio --tipo multa
```

Consulte o comando coletar_tcerj com --help para todos os parâmetros. --max-paginas é limitado a 100 por execução e o tamanho de página a 1000; parâmetros de paginação são ignorados com segurança em endpoints sem suporte. A API informa que a completude e a consistência dos dados são responsabilidade das unidades jurisdicionadas que os cadastram.

### Análise descritiva PNCP

```powershell
python manage.py analisar_concentracao_pncp --minimo-contratos 3
```

Agrupa contratos distintos por fornecedor PJ e órgão. O resultado é informativo e não constitui indício autônomo de irregularidade.


## Resolução de identidade

A rotina `propor_resolucao_entidades` identifica candidatos a correspondência usando identificadores públicos exatos (CNPJ, identificador eleitoral, IBGE e identificador oficial). O padrão é não comparar nomes isoladamente:

```powershell
# Simular sem gravar candidatos
python manage.py propor_resolucao_entidades --dry-run

# Gerar candidatos de CNPJ
python manage.py propor_resolucao_entidades --tipo cnpj

# Gerar candidatos de todos os identificadores suportados
python manage.py propor_resolucao_entidades
```

Os candidatos ficam em `/api/entity-resolution-candidates/`. Administradores podem registrar uma decisão justificada em `POST /api/entity-resolution-candidates/{id}/review/`. A decisão registra se os registros representam a mesma entidade ou entidades distintas, com trilha de auditoria. **Nenhuma decisão mescla ou exclui entidades automaticamente.** Uma consolidação futura exigirá procedimento separado, reversível e auditável.

## Cargos e vínculos públicos

O endpoint autenticado `/api/public-roles/` organiza vínculos por pessoa, órgão (quando identificado), categoria, função/cargo, período, situação de revisão e evidências. A taxonomia distingue mandato eletivo, cargo político, comissionado, efetivo/de carreira, temporário, militar, função pública, terceirização publicada, candidatura, resultado de eleição, suplência, PEP, gestor/fiscal de contrato, ordenador de despesa e membro de conselho.

Cada registro exige uma evidência primária e mantém referências adicionais. O modelo não infere exercício atual apenas pelo nome do cargo ou pelo resultado eleitoral: datas e natureza do registro devem ser verificadas na fonte. PEP é uma classificação distinta de vínculo funcional. A API é somente leitura; os coletores oficiais alimentam esses registros.
