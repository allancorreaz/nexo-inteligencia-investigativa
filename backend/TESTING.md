# Verificação do backend

## Pipeline automatizado

O workflow **NEXO backend checks** executa em Python 3.12 e, na execução #222, commit `35d6356575891ed46b6f698b04cadc9ca19fa429`, concluiu as etapas abaixo. Essa validação ocorreu antes dos últimos ajustes da PR #61; a revisão final precisa de uma nova execução CI:

1. validação de sintaxe do script PowerShell de coleta;
2. validação de sintaxe dos módulos JavaScript do frontend;
3. instalação das dependências Python;
4. `python manage.py check`;
5. `python manage.py makemigrations --check --dry-run`;
6. aplicação de todas as migrações em banco SQLite descartável;
7. compilação de todos os módulos Python com `compileall`;
8. verificação de segurança de produção com `python manage.py check --deploy`, usando configuração de CI;
9. execução de **135 testes automatizados** na revisão validada; a suíte atual contém **136 testes** após adicionar uma regressão para o health check sem throttling., concluídos em aproximadamente 9 segundos.

## Cobertura exercitada

A suíte cobre, entre outros fluxos:

- health check e disponibilidade da conexão com o banco;
- autenticação e proteção dos endpoints;
- integridade e deduplicação de evidências;
- catálogo de fontes e território IBGE;
- ingestão simulada de PNCP, CGU, TSE, Portal da Transparência e Câmara;
- minimização de dados pessoais em registros importados;
- idempotência de importações;
- regras analíticas de concentração, redes societárias e cruzamentos;
- alertas e revisão administrativa justificada;
- gestão de casos e trilha de auditoria;
- cargos e vínculos públicos;
- resolução de entidades com identificadores oficiais e revisão humana.

Os testes de conectores usam respostas controladas/mocks; não representam uma coleta real nem atestam a disponibilidade atual das APIs externas.

## Smoke tests com fontes oficiais reais

O workflow `.github/workflows/live-public-sources.yml` executa diariamente e pode ser iniciado manualmente pela aba Actions. Ele consulta a API oficial do IBGE, valida as 27 UFs e pelo menos 5.000 municípios, e coleta uma amostra recente da API do PNCP, exigindo registros e evidências persistidos. Diferentemente dos testes unitários, esse workflow depende da disponibilidade das fontes externas e pode falhar por indisponibilidade, mudança de API ou ausência de dados no período. A homologação deve considerar o histórico de execuções reais; a simples existência do workflow não comprova que ele já passou.

## Limites da validação

O workflow adicional **NEXO production container checks** valida a configuração Docker Compose, constrói a imagem de backend, sobe o stack real com PostgreSQL 16, cria uma evidência de teste, executa backup do banco e do volume de mídia, restaura ambos e confirma que o registro e o arquivo continuam acessíveis. Também verifica a sintaxe dos scripts e a configuração do Nginx. Ele é acionado por mudanças em qualquer arquivo do backend. O CI não executa coletas reais, não precisa de chave CGU e não comprova:

- cobertura nacional integral ou completude das bases de terceiros;
- correção de todos os mapeamentos de campos em cada endpoint externo;
- segurança de uma implantação pública já configurada;
- disponibilidade contínua, capacidade ou desempenho sob carga;
- backup e restauração efetivamente testados em infraestrutura real.

Antes de ampliar a ingestão, valide cada conector em ambiente controlado, com recortes pequenos, revisão das evidências e respeito aos limites publicados pelas fontes. Testes automatizados verdes são necessários, mas não substituem validação operacional e revisão humana.
