# NEXO v0.2.1

## Melhorias e correções

- Health check retorna HTTP 503 quando o PostgreSQL está indisponível, permitindo detecção correta de degradação pelo Docker.
- Coleta PNCP bem-sucedida marca a fonte como ativa e atualiza a data da última coleta.
- Rotina PowerShell inclui análise de financiamento eleitoral TSE/PNCP e importação seletiva do QSA por ZIP, CNPJ-base e competência.
- Rotina TCE-RJ ampliada percorre os 40 endpoints configurados, incluindo penalidades e ressarcimento.
- Interface adota identidade visual grafite e sálvia.
- Documentação de arquitetura, cobertura, execução local, agendamento e operação foi atualizada.

## Qualidade e operação

- 124 testes automatizados aprovados em SQLite.
- Os mesmos 124 testes aprovados em PostgreSQL 16.
- Verificação Django de produção (check --deploy) aprovada.
- Compilação de todos os módulos Python e validação de sintaxe JavaScript/PowerShell aprovadas.
- Imagem Docker de produção construída com sucesso.
- Stack de produção executado em CI com PostgreSQL 16.
- Backup e restauração do banco e do volume de evidências exercitados; registro e arquivo foram confirmados após a restauração.
- Configuração Nginx validada.
- Workflow diário de smoke tests reais para IBGE e PNCP adicionado; primeira execução ainda pendente de homologação.

## Limitações conhecidas

- O NEXO ainda não foi implantado em servidor real.
- A cobertura nacional não é integral; o TCE-RJ tem 40 endpoints, mas os mapeamentos de campos e relações precisam de validação individual.
- Os arquivos preservados são JSON canônicos dos registros selecionados, não cópias byte a byte das respostas HTTP ou documentos originais.
- Os testes dos conectores usam respostas controladas; não comprovam disponibilidade atual nem completude das fontes externas.
- Os alertas são análises descritivas para revisão humana, não conclusões de irregularidade.
