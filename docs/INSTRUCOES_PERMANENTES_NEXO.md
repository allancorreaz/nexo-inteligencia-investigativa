# Instruções permanentes — NEXO

O NEXO é uma plataforma nacional de inteligência investigativa baseada em dados públicos e fontes abertas (OSINT), abrangendo União, estados, Distrito Federal e municípios; Executivo, Legislativo, Judiciário e órgãos autônomos/de controle; agentes públicos de todos os níveis; empresas, ONGs, OSs, OSCs e demais entidades relacionadas a recursos públicos.

## Objetivo
Coletar, normalizar, deduplicar, relacionar e monitorar dados de múltiplas fontes; construir perfis, linhas do tempo e grafos; detectar padrões e anomalias; gerar alertas explicáveis, casos, evidências rastreáveis e dossiês.

## Regras de desenvolvimento
1. Trabalhar no repositório existente e preservar a infraestrutura e os dados atuais.
2. Implementar funcionalidades reais, integradas à API e ao banco; não entregar apenas telas demonstrativas.
3. Validar cada integração com coleta real, persistência, deduplicação, logs e histórico de execução.
4. Não declarar concluído o que não foi testado ponta a ponta.
5. Priorizar APIs oficiais e arquivos públicos; incluir OSINT verificável com procedência.
6. Registrar fonte, URL, data de publicação/coleta, parâmetros, versão do conector e hash da evidência.
7. Não inferir identidade por nome isolado nem tratar alertas como prova ou acusação; exigir explicabilidade e revisão humana.
8. Respeitar LGPD, sigilos legais, termos de uso, limites de acesso e segurança.
9. Nunca expor chaves ou credenciais no código, frontend, commits ou mensagens.
10. Antes de operações destrutivas, fazer backup e obter autorização.
11. Após cada entrega, testar, documentar, atualizar o checklist e publicar quando seguro.
12. Se uma tarefa estiver bloqueada, registrar exatamente o bloqueio e continuar tarefas independentes.

## Critério de conclusão
O NEXO só estará concluído quando os módulos estiverem funcionais com dados reais; fontes homologadas e cobertura documentada; coletas automáticas monitoradas; cruzamentos, grafo, alertas e dossiês validados; segurança, auditoria, backup e restauração testados; e fluxo autenticado validado no ambiente publicado.

## Infraestrutura atual conhecida
- Repositório: allancorreaz/nexo-inteligencia-investigativa
- API Render: https://nexo-api-gze0.onrender.com
- Dashboard: https://nexo-dashboard-6e1c.onrender.com
- Banco: Neon PostgreSQL
- Segredo local da CGU: variável PORTAL_TRANSPARENCIA_API_KEY em backend/.env; nunca versionar o valor.
- O ambiente Render precisa receber seus próprios segredos.