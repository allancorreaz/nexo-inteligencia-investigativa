# NEXO — Inteligência Investigativa

Plataforma que coleta dados públicos oficiais do Brasil, preserva cada registro como evidência com hash SHA-256, cruza entidades e gera **alertas para revisão humana**. Um alerta é um sinal a ser verificado, nunca prova de irregularidade.

![Visão geral do NEXO](img/nexo-visao-geral.png)

## O problema

Contratos, gastos parlamentares, candidaturas e sanções estão espalhados em portais diferentes, com formatos diferentes. Sem cruzamento e sem rastreabilidade da origem, fica difícil perceber padrões que merecem uma conferência.

## Números reais (snapshot de 25/12/2026)

| Item | Quantidade |
|---|---|
| Fontes cadastradas / ativas | 23 / 15 |
| Evidências preservadas | 43.975 |
| Entidades (pessoas, empresas, órgãos, cargos) | 25.673 |
| Relacionamentos | 35.769 |
| Alertas para revisão humana | 65 |

Principais fontes: Câmara dos Deputados (proposições, Cota Parlamentar, mandatos), IBGE, TSE (candidaturas e partidos), PNCP (contratos e obras), SICONFI, Senado, STF, Planalto e Portal da Transparência (CEIS, CEAF, PEP).

![Fontes de dados](img/nexo-fontes.png)

## Como funciona

```
Fontes oficiais ──► GitHub Actions (coleta diária) ──► SQLite (.sqlite3.gz + SHA-256)
                                                          │  release "snapshot-latest"
                                                          ▼
                                        Render baixa, confere o hash e inicia a API
                                                          ▼
                                     API Django/DRF (somente leitura) ──► Painel web
```

1. **Coleta:** o workflow `build-snapshot` roda os coletores (cada um isolado, com falha tolerada), executa as análises e gera um banco SQLite.
2. **Verificação:** o banco passa por `integrity_check`, tem usuários e sessões removidos e é publicado com um arquivo de hash.
3. **Publicação:** a API baixa o snapshot na inicialização, confere o SHA-256 e o usa como banco local efêmero.
4. **Consulta:** o painel mostra visão geral, alertas, entidades, relacionamentos, grafo, fontes e evidências, tudo atrás de login.

### Por que SQLite em vez de banco hospedado

O desenho anterior guardava JSON bruto no Postgres hospedado. Isso estourou a cota gratuita de transferência (10 GB contra um limite de 5 GB) duas vezes, em provedores diferentes. Como o painel é de consulta, o banco passou a ser um artefato gerado e verificado, sem custo e sem dependência de cota.

**Consequência assumida:** gravações feitas no servidor (investigações, notas) não sobrevivem a reinícios. Para salvar investigações será preciso um banco persistente.

## Stack

- **Backend:** Python 3.12, Django 5.2, Django REST Framework 3.18
- **Dados:** SQLite (modo WAL na API), 15 coletores de fontes oficiais
- **Frontend:** HTML, CSS e JavaScript puro, com grafo navegável e exportação de dossiês em PDF
- **Infra:** GitHub Actions (coleta), GitHub Releases (snapshot), Render (API), Cloudflare (interface estática)
- **Opcional:** assistente local com Ollama

## Segurança e rigor

- Dados atrás de autenticação; admin com token de configuração inicial de uso único.
- Varredura do histórico completo do repositório sem segredos; `check --deploy` do Django limpo, salvo avisos de HSTS preload.
- `pip-audit` aplicado; cinco vulnerabilidades do DRF corrigidas. Uma do Pillow (via reportlab) ainda não tem versão corrigida publicada.
- CPFs descartados ou minimizados na coleta; presunção de inocência em toda a interface.
- Testes automatizados (SQLite e PostgreSQL) cobrindo coletores, snapshot e API.

## Limitações conhecidas

- O TCE-RJ ainda não gerou evidências; a cobertura de PNCP é amostral (1.000 contratos).
- A cobertura nacional não é integral e depende de novos conectores.
- Um teste de cartão corporativo falha desde antes desta versão e está pendente.

## Aprendizados

Foi dos dados, não do código, que veio o maior problema: um marcador do TSE (`#NULO`) foi gravado como nome em quase 5 mil pessoas. Foi encontrado ao olhar o painel com dados reais e corrigido no coletor, com teste. Moral: validar com dados reais, não só com testes.
