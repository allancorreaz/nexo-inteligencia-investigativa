# Critérios de aceite e pendências operacionais do NEXO

Este documento separa o que está implementado e validado em automação do que depende de execução em infraestrutura e homologação de fontes externas. Um item não é considerado concluído apenas porque existe código para ele.

## A. Qualidade de software — validado no GitHub Actions

- [x] Backend Django passa em `manage.py check`.
- [x] Migrações estão sincronizadas (`makemigrations --check --dry-run`) e são aplicadas em CI.
- [x] Módulos Python compilam com `compileall`.
- [x] Sintaxe JavaScript e PowerShell validada.
- [x] Verificação Django `check --deploy` aprovada com configuração de produção de CI.
- [x] Suíte de 124 testes aprovada em SQLite.
- [x] Suíte de 124 testes aprovada em PostgreSQL 16.
- [x] Imagem de produção construída.
- [x] Stack Docker com PostgreSQL inicia no CI.
- [x] Backup e restauração de banco e mídia exercitados no CI, com recuperação de evidência verificada.
- [x] Configuração Nginx validada.

## B. Implementação disponível no repositório

- [x] Catálogo inicial de fontes e comandos de coleta documentados.
- [x] Conectores PNCP, CGU (PEP/CEIS/CNEP/CEAF/servidores), IBGE, TCE-RJ, Receita Federal/QSA, TSE e Câmara.
- [x] Evidências JSON canônicas com SHA-256 e download autenticado com verificação.
- [x] Entidades, identificadores, relações e fila de resolução com revisão humana.
- [x] Regras analíticas descritivas, alertas e revisão auditável.
- [x] Casos, notas, eventos, perfis, grafo e dossiê PDF.
- [x] Interface autenticada e operação por scripts PowerShell.
- [x] Compose de produção, Nginx, backup e restauração documentados.

## C. Homologação de fontes externas — execução pendente

- [ ] Executar o workflow `NEXO live public-source smoke tests` e confirmar consulta real ao IBGE e PNCP.
- [ ] Executar amostras reais de cada conector CGU com chave válida, quando aplicável.
- [ ] Validar individualmente os 40 endpoints TCE-RJ: parâmetros aceitos, paginação, semântica dos campos, cobertura e datas.
- [ ] Validar amostras reais da Câmara e TSE, incluindo versões/competências e arquivos oficiais disponíveis.
- [ ] Validar importação seletiva do QSA com ZIP oficial e casos de teste de qualidade.
- [ ] Conferir evidências, hashes, identificadores externos, contagens e deduplicação em cada execução.
- [ ] Registrar limites, termos de uso, periodicidade e lacunas de cada fonte no catálogo.

## D. Implantação real — depende de infraestrutura autorizada

- [ ] Definir servidor/VPS ou ambiente institucional autorizado, responsável e região.
- [ ] Definir domínio e DNS.
- [ ] Configurar proxy TLS/certificado e exposição somente da porta pública do proxy.
- [ ] Gerar segredos exclusivos de produção e armazená-los fora do repositório.
- [ ] Configurar PostgreSQL e volumes persistentes com política de retenção.
- [ ] Implantar stack e criar primeiro administrador.
- [ ] Validar HTTPS, cookies, CSRF, CORS, hosts, login/logout e permissões em produção.
- [ ] Executar coleta real e fluxo de investigação ponta a ponta no ambiente publicado.
- [ ] Configurar backup externo criptografado e retenção.
- [ ] Fazer teste de restauração em ambiente isolado da infraestrutura escolhida.
- [ ] Configurar monitoramento de disponibilidade, disco, banco, erros e falhas de coleta.
- [ ] Configurar agendador persistente para os coletores, com limites, logs e alertas.
- [ ] Registrar aceite operacional e plano de resposta a incidentes.

## E. Limites de escopo conhecidos

- A cobertura de tribunais de contas e portais subnacionais não é nacional: há conector específico do TCE-RJ, não conectores equivalentes para todos os estados e municípios.
- O mapeamento dos endpoints TCE-RJ precisa de homologação individual; declarar 40 endpoints configurados não significa que todos foram validados em produção.
- QSA é importado seletivamente de arquivos oficiais; o download automático mensal ainda não está implementado.
- O arquivo de evidência atual é JSON canônico do registro selecionado, não captura byte a byte da resposta HTTP ou do documento original.
- A resolução de identidade é cautelosa e revisada por pessoa; não há fusão automática ou resolução probabilística de pessoas físicas.
- As regras analíticas são descritivas e não determinam irregularidade, fraude ou culpa.
- O NEXO não está implantado em servidor real. O CI não substitui homologação e operação em infraestrutura de produção.

## Definição de pronto

O NEXO poderá ser declarado **pronto para operação na infraestrutura escolhida** quando todos os itens das seções C e D aplicáveis ao escopo aprovado estiverem concluídos e documentados. A cobertura nacional ampliada deve ser tratada como uma expansão de produto separada, com inventário de fontes, critérios de inclusão, licenças, capacidade e cronograma próprios.
