# Fontes do NEXO — status, ativação e ordem recomendada

O dashboard mostra **fontes ativas / total do catálogo**. Uma fonte só fica
**ativa** depois de uma coleta concluída com sucesso (padrão único em
`backend/core/source_activation.py`: sucesso → `status=active` +
`last_success_at`, inclusive sucesso vazio, pois a fonte respondeu e o
conector funcionou). Fonte cadastrada e nunca coletada aparece
como "em preparação" — não é erro, é coleta pendente.

Catálogo atual: **18 fontes** (`registrar_fontes_publicas`).

## Tabela de fontes

| # | Fonte | Comando de coleta | Pré-requisito | Cadência sugerida |
|---|-------|-------------------|---------------|-------------------|
| 1 | IBGE — Divisão territorial | `coletar_ibge` | nenhum | mensal |
| 2 | PNCP — contratos | `coletar_pncp --data-inicial AAAAMMDD --data-final AAAAMMDD --max-paginas 5` | certificado da fonte válido (ver abaixo) | diário, janela curta |
| 3 | CGU — PEPs | `coletar_peps_cgu --max-paginas 2` | `PORTAL_TRANSPARENCIA_API_KEY` | semanal |
| 4 | CGU — Servidores federais | `coletar_servidores_federais --limite-orgaos 5` | `PORTAL_TRANSPARENCIA_API_KEY` | semanal, por órgão |
| 5 | CGU — CEIS | `coletar_sancoes_cgu --tipo ceis` | `PORTAL_TRANSPARENCIA_API_KEY` | semanal |
| 6 | CGU — CNEP | `coletar_sancoes_cgu --tipo cnep` | `PORTAL_TRANSPARENCIA_API_KEY` | semanal |
| 7 | CGU — CEAF | `coletar_sancoes_cgu --tipo ceaf` | `PORTAL_TRANSPARENCIA_API_KEY` | semanal |
| 8 | Receita Federal — QSA (sócios) | `importar_qsa_rfb --arquivo <zip/csv> --cnpj-base <8 dígitos> --competencia AAAA-MM` | baixar arquivo bulk da RFB; importação seletiva | mensal, sob demanda |
| 9 | TCE-RJ — Dados Abertos | `coletar_tcerj --endpoint contratos_estado --max-paginas 5` | nenhum | semanal (pesado) |
| 10 | Câmara — Parlamentares e mandatos | `coletar_camara_deputados --ano AAAA` | nenhum | semanal |
| 11 | Câmara — Cota Parlamentar | idem (mesmo comando, despesas) ou `coletar_camara_bulk --ano AAAA` | nenhum | semanal |
| 12 | Câmara — Proposições | `coletar_camara_deputados --ano AAAA --include-proposicoes` ou bulk | nenhum | semanal |
| 13 | TSE — Receitas eleitorais | `importar_financas_tse --ano AAAA --familia receitas --download` | arquivo bulk TSE (download automático) | por eleição |
| 14 | TSE — Despesas contratadas | `importar_financas_tse --ano AAAA --familia despesas-contratadas --download` | idem | por eleição |
| 15 | TSE — Despesas pagas | `importar_financas_tse --ano AAAA --familia despesas-pagas --download` | idem | por eleição |
| 16 | TSE — Candidaturas | `coletar_candidaturas_tse --ano AAAA` | nenhum | por eleição |
| 17 | **Senado Federal — Senadores em exercício** | `coletar_senado` (opcional `--uf RJ`) | nenhum (API aberta) | semanal |
| 18 | **Tesouro Nacional — SICONFI (entes)** | `coletar_siconfi --uf RJ` | nenhum (API aberta) | mensal |

## Pré-requisitos e bloqueios conhecidos

- **Chave CGU**: PEPs, servidores e sanções exigem `PORTAL_TRANSPARENCIA_API_KEY`
  (gratuita, no Portal da Transparência). Sem ela, o workflow pula a CGU.
- **PNCP**: em 2026-12-19 o servidor do PNCP apresentou certificado SSL
  inválido para `pncp.gov.br` e o coletor recusou a conexão (correto: não
  desligamos verificação de certificado). Quando o governo corrigir, a coleta
  volta sozinha e a fonte ativa.
- **Bulk TSE/QSA**: arquivos grandes; importar seletivo (UF, CNPJ-base,
  limite de registros) para caber no Prisma free (2 GB, 200 mil operações/mês).
- **Câmara/TCE-RJ**: coletas pesadas (milhares de evidências); rodar uma por
  vez, fora do horário de uso, com limites de páginas.

## Ordem recomendada para ativar todas (infra gratuita)

1. **Leves, sem chave** (minutos): `coletar_ibge`, `coletar_senado`,
   `coletar_siconfi --uf RJ`.
2. **CGU com chave** (amostras): PEPs, sanções (`--tipo todos`), servidores
   com `--limite-orgaos` pequeno.
3. **Câmara** (uma UF ou legislatura por vez): parlamentares + cota +
   proposições ativam 3 fontes de uma vez.
4. **TCE-RJ** semanal, endpoints principais primeiro.
5. **TSE** por eleição, família por família, com `--uf` quando possível.
6. **QSA** sob demanda, só CNPJ-base de interesse investigativo.
7. **PNCP** diário em janela curta, assim que o certificado da fonte voltar.

## Novas fontes candidatas (ainda não implementadas)

- Compras.gov.br (dados abertos de compras federais), TCU (acórdãos/dados
  abertos), STF (processos públicos), outros TCEs, Diários Oficiais.
  Entram no catálogo somente com conector real e teste, nunca como promessa.

## Cartão corporativo (CPGF)

- Comando: `python manage.py coletar_cartao_corporativo --mes-inicio MM/AAAA --mes-fim MM/AAAA`
- Requer chave gratuita do Portal da Transparência em `NEXO_CGU_API_KEY`.
- CPF do portador é preservado mascarado, exatamente como publicado. Despesa documentada não é indício de irregularidade.

## Executivo federal, STF e partidos (cadastros oficiais)

- `coletar_executivo_federal`: Presidente, Vice e Ministros da página
  oficial do Planalto (gov.br, sem chave; HTML parseado defensivamente,
  falha clara se o layout mudar). Sem API JSON estável conhecida.
- `coletar_stf`: ministros em exercício. O portal do STF bloqueia acesso
  automatizado (HTTP 403, confirmado em 2026-12-19); cadastro oficial
  revisado manualmente com URL e data de revisão no código.
- `coletar_partidos_tse`: 30 partidos registrados (sigla, nome,
  deferimento, presidente nacional, número de legenda). O portal do TSE
  também bloqueia acesso automatizado (403) e os Dados Abertos (CKAN)
  não têm dataset estável dessa lista; cadastro oficial revisado.
- Cadastros revisados exigem conferência mensal e atualização a cada
  nomeação, posse, aposentadoria, registro ou fusão. Cargo documentado
  não é indício de irregularidade.
