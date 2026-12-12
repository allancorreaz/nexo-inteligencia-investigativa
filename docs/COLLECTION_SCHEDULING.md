# Agendamento de coletas

O NEXO disponibiliza scripts/run-nexo-collections.ps1 para executar uma rotina repetível no Windows. O script sempre coleta o intervalo PNCP informado (por padrão, de ontem até hoje) e permite habilitar outros conectores por parâmetros.

## Execução manual

Na raiz do repositório:

```powershell
.\scripts\run-nexo-collections.ps1
```

Exemplo com IBGE, CGU e TCE-RJ para Itaguaí:

```powershell
.\scripts\run-nexo-collections.ps1 -RunIBGE -RunCGU -RunTCE -TceAllMunicipalities -TceYear 2026 -TceMaxPages 2 -TceExtended -RunCamara -CamaraUF RJ -CamaraYear 2026 -CamaraIncludeProposicoes -RunTSEFinance -TseFinanceArchive D:\\Dados\\prestacao_de_contas_eleitorais_candidatos_2026.zip -TseFinanceUF RJ -TseFinanceYear 2026 -RunAnalysis
```

O script procura automaticamente o ambiente virtual em .venv\Scripts\python.exe na raiz e em backend\.venv\Scripts\python.exe; se não encontrar, usa python do PATH. A chave CGU deve estar em backend/.env ou no ambiente do processo. O arquivo de ambiente não é copiado nem exibido pelo script.

Parâmetros relevantes:
- PncpStartDate e PncpEndDate: intervalo no formato AAAAMMDD.
- RunIBGE: atualiza estados e municípios.
- RunCGU: executa PEPs (até 20 páginas) e CEIS/CNEP/CEAF (até 10 páginas).
- RunFederalServers: coleta até dez órgãos SIAPE por execução.
- RunTSE: importa o conjunto eleitoral de candidaturas do ano indicado, com limite padrão de 10.000 registros.
- RunTSEFinance: importa receitas, despesas contratadas e despesas pagas do ZIP financeiro oficial do TSE. Exige TseFinanceArchive e TseFinanceUF para limitar a ingestão.
- RunQSA: importa QSA de um ou mais ZIPs oficiais da Receita Federal, limitado a CNPJ-base(s) informados. Exige QsaArchives, QsaCnpjBases e QsaCompetencia no formato AAAA-MM; QsaMaxRecords controla o limite de linhas correspondentes. Use caminhos absolutos para os ZIPs.
- RunCamara: coleta deputados federais, Cota Parlamentar e, opcionalmente, proposições. Pode limitar por CamaraUF e CamaraMaxDeputies.
- RunTCE: coleta endpoints estaduais básicos e, para cada município passado em TceMunicipalities, contratos, licitações, vencedores e situação funcional.
- TceExtended: habilita também os endpoints ampliados de compras, convênios, obras, receitas, despesas, educação, saúde, pessoal e transparência e penalidades/ressarcimento; é uma rotina mais longa e deve ser ativada de forma deliberada.
- TceAllMunicipalities: consulta a lista oficial do IBGE e executa os endpoints municipais para os 92 municípios do RJ. Exige RunTCE e não pode ser combinado com TceMunicipalities manual. Com TceExtended, a rotina pode executar centenas de consultas.
- RunAnalysis: executa as análises de concentração PNCP, fornecedores em múltiplos órgãos, redes societárias QSA/PNCP, cruzamento da Cota Parlamentar com contratos PNCP e cruzamento do financiamento eleitoral TSE com contratos PNCP.
- TceMaxPages e TcePageSize: controlam volume TCE-RJ.

Cada coletor registra sua própria execução em IngestionRun. O script grava transcript em logs/coletas/, continua após falhas individuais e retorna código de saída 1 se alguma coleta falhar. Reexecuções são seguras para evidências com hash idêntico.

Exemplo de importação seletiva do QSA (ajuste arquivo, competência e CNPJ-base):

```powershell
.\scripts\run-nexo-collections.ps1 -RunQSA -QsaArchives "D:\Dados\Socios0.zip" -QsaCnpjBases "12345678" -QsaCompetencia "2026-11"
```

## Agendar no Windows

1. Abra o Agendador de Tarefas do Windows e crie uma tarefa com a conta de serviço que tenha acesso ao repositório e às credenciais.
2. Configure um gatilho diário, por exemplo às 03:00, quando as fontes estiverem menos concorridas.
3. Em "Ação", use:
   - Programa: powershell.exe
   - Argumentos:

```text
-NoProfile -ExecutionPolicy Bypass -File "C:\Projetos\nexo-inteligencia-investigativa\scripts\run-nexo-collections.ps1" -RunCGU -RunTCE -TceMunicipalities itaguai
```

   - Iniciar em: C:\Projetos\nexo-inteligencia-investigativa
4. Em configurações, habilite execução sob demanda e registre o histórico da tarefa.
5. Verifique o transcript em logs/coletas/ e o histórico de IngestionRun no NEXO.

Use uma rotina semanal separada para RunIBGE se não houver necessidade de atualizar a malha territorial diariamente. Ajuste os municípios TCE-RJ conforme a cobertura pretendida; o script não presume cobertura de todos os municípios.

## Operação e limites

- A coleta PNCP usa uma janela de datas e limite de páginas; planeje sobreposição de datas entre execuções para capturar atualizações tardias. A deduplicação por hash evita duplicação idêntica, mas alterações publicadas podem gerar nova evidência.
- CGU e servidores federais dependem da chave da API e dos limites vigentes.
- TSE depende da publicação do conjunto do ano e pode ser uma operação demorada.
- TCE-RJ cobre somente os endpoints e municípios solicitados. O próprio Tribunal informa que a completude depende das unidades jurisdicionadas que alimentam a base.
- Não execute coletas concorrentes para o mesmo endpoint sem avaliar limites e capacidade do banco.
- Rotinas de coleta não substituem backups, monitoramento ou verificação de falhas.
