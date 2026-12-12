[CmdletBinding()]
param(
    [string]$PythonExecutable = "",
    [string]$PncpStartDate = (Get-Date).AddDays(-1).ToString("yyyyMMdd"),
    [string]$PncpEndDate = (Get-Date).ToString("yyyyMMdd"),
    [int]$PncpMaxPages = 10,
    [int]$PncpPageSize = 100,
    [switch]$RunIBGE,
    [switch]$RunCGU,
    [switch]$RunFederalServers,
    [switch]$RunTSE,
    [switch]$RunTSEFinance,
    [switch]$RunCamara,
    [switch]$CamaraIncludeProposicoes,
    [string]$CamaraUF = "",
    [int]$CamaraYear = (Get-Date).Year,
    [int]$CamaraMaxDeputies = 0,
    [string]$TseFinanceArchive = "",
    [string]$TseFinanceUF = "",
    [int]$TseFinanceYear = (Get-Date).Year,
    [switch]$RunQSA,
    [string[]]$QsaArchives = @(),
    [string[]]$QsaCnpjBases = @(),
    [string]$QsaCompetencia = "",
    [int]$QsaMaxRecords = 0,
    [int]$TseFinanceLimit = 0,
    [int]$TseYear = (Get-Date).Year,
    [int]$TseLimit = 10000,
    [switch]$RunTCE,
    [switch]$TceExtended,
    [switch]$TceAllMunicipalities,
    [switch]$RunAnalysis,
    [string[]]$TceMunicipalities = @(),
    [int]$TceYear = (Get-Date).Year,
    [int]$TceMaxPages = 2,
    [int]$TcePageSize = 500,
    [string]$LogDirectory = ""
)

$ErrorActionPreference = "Stop"
$RepositoryRoot = Split-Path -Parent $PSScriptRoot
$BackendDirectory = Join-Path $RepositoryRoot "backend"

if ([string]::IsNullOrWhiteSpace($PythonExecutable)) {
    $Candidates = @(
        (Join-Path $RepositoryRoot ".venv\Scripts\python.exe"),
        (Join-Path $BackendDirectory ".venv\Scripts\python.exe")
    )
    $PythonExecutable = $Candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    if ([string]::IsNullOrWhiteSpace($PythonExecutable)) {
        $PythonExecutable = "python"
    }
}

if ($PncpStartDate -notmatch '^\d{8}$' -or $PncpEndDate -notmatch '^\d{8}$') {
    throw "Datas PNCP devem usar o formato AAAAMMDD."
}
if ($PncpStartDate -gt $PncpEndDate) {
    throw "A data inicial do PNCP não pode ser posterior à data final."
}
if ($PncpMaxPages -lt 1 -or $PncpMaxPages -gt 100 -or $PncpPageSize -lt 1 -or $PncpPageSize -gt 100) {
    throw "Limites PNCP inválidos. Páginas: 1–100; tamanho: 1–100."
}
if ($TceMaxPages -lt 1 -or $TceMaxPages -gt 100 -or $TcePageSize -lt 1 -or $TcePageSize -gt 1000) {
    throw "Limites TCE-RJ inválidos. Páginas: 1–100; tamanho: 1–1000."
}

if ([string]::IsNullOrWhiteSpace($LogDirectory)) {
    $LogDirectory = Join-Path $RepositoryRoot "logs\coletas"
}
if (-not [System.IO.Path]::IsPathRooted($LogDirectory)) {
    $LogDirectory = Join-Path $RepositoryRoot $LogDirectory
}
New-Item -ItemType Directory -Path $LogDirectory -Force | Out-Null
$LogPath = Join-Path $LogDirectory ("nexo-coletas-{0}.log" -f (Get-Date -Format "yyyyMMdd-HHmmss"))
$Failures = [System.Collections.Generic.List[string]]::new()

function Invoke-NexoCollector {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][string[]]$Arguments
    )

    Write-Host ""
    Write-Host ("===== {0} =====" -f $Name) -ForegroundColor Cyan
    Write-Host ("{0} manage.py {1}" -f $script:PythonExecutable, ($Arguments -join " "))

    & $script:PythonExecutable manage.py @Arguments
    $ExitCode = $LASTEXITCODE
    if ($ExitCode -ne 0) {
        $script:Failures.Add(("{0} terminou com código {1}" -f $Name, $ExitCode))
        Write-Warning ("Falha em {0}; as próximas coletas continuarão." -f $Name)
        return $false
    }
    return $true
}

Start-Transcript -Path $LogPath -Force | Out-Null
try {
    Push-Location $BackendDirectory

    Invoke-NexoCollector -Name "PNCP — contratos" -Arguments @(
        "coletar_pncp",
        "--data-inicial", $PncpStartDate,
        "--data-final", $PncpEndDate,
        "--pagina-inicial", "1",
        "--max-paginas", $PncpMaxPages.ToString(),
        "--tamanho-pagina", $PncpPageSize.ToString()
    ) | Out-Null

    if ($RunIBGE) {
        Invoke-NexoCollector -Name "IBGE — território" -Arguments @("coletar_ibge") | Out-Null
    }

    if ($RunCGU) {
        Invoke-NexoCollector -Name "CGU — PEPs" -Arguments @(
            "coletar_peps_cgu", "--todos", "--max-paginas", "20"
        ) | Out-Null
        Invoke-NexoCollector -Name "CGU — CEIS/CNEP/CEAF" -Arguments @(
            "coletar_sancoes_cgu", "--tipo", "todos", "--max-paginas", "10"
        ) | Out-Null
    }

    if ($RunFederalServers) {
        Invoke-NexoCollector -Name "CGU — servidores federais (amostra de órgãos)" -Arguments @(
            "coletar_servidores_federais", "--todos-orgaos", "--limite-orgaos", "10", "--vinculo", "ambos"
        ) | Out-Null
    }

    if ($RunTSE) {
        Invoke-NexoCollector -Name "TSE — candidaturas" -Arguments @(
            "coletar_candidaturas_tse", "--ano", $TseYear.ToString(),
            "--limite-registros", $TseLimit.ToString()
        ) | Out-Null
    }

    
if ($TceAllMunicipalities) {
    if (-not $RunTCE) {
        throw "-TceAllMunicipalities exige -RunTCE."
    }
    if ($TceMunicipalities.Count -gt 0) {
        throw "Use -TceAllMunicipalities ou informe -TceMunicipalities manualmente, não ambos."
    }
    try {
        $IbgeMunicipalities = Invoke-RestMethod -Uri "https://servicodados.ibge.gov.br/api/v1/localidades/estados/33/municipios" -Method Get
    }
    catch {
        throw "Não foi possível obter a lista oficial de municípios do RJ no IBGE: $($_.Exception.Message)"
    }
    $TceMunicipalities = @(
        foreach ($Municipality in $IbgeMunicipalities) {
            $Slug = $Municipality.nome.Normalize([System.Text.NormalizationForm]::FormD)
            $Slug = [regex]::Replace($Slug, '\p{Mn}', '')
            $Slug = [regex]::Replace($Slug.ToLowerInvariant(), '[^a-z0-9]+', '-').Trim('-')
            $Slug
        }
    )
    if ($TceMunicipalities.Count -ne 92) {
        throw "O IBGE retornou $($TceMunicipalities.Count) municípios do RJ; esperado 92. A coleta TCE-RJ foi cancelada para evitar cobertura incompleta."
    }
    Write-Host "TCE-RJ: coleta municipal habilitada para os 92 municípios do estado."
}

if ($RunTCE) {
        foreach ($Endpoint in @("contrato_estadual", "terceirizados_tce", "cargos_efetivos_tce")) {
            $EndpointArguments = @(
                "coletar_tcerj", "--endpoint", $Endpoint,
                "--max-paginas", $TceMaxPages.ToString(),
                "--limite-pagina", $TcePageSize.ToString()
            )
            if ($Endpoint -eq "contrato_estadual") {
                $EndpointArguments += @("--ano", $TceYear.ToString())
            }
            Invoke-NexoCollector -Name ("TCE-RJ — {0}" -f $Endpoint) -Arguments $EndpointArguments | Out-Null
        }

        foreach ($Municipality in $TceMunicipalities) {
            foreach ($Endpoint in @("contratos_municipio", "licitacoes", "licitante_vencedor_municipio", "situacao_funcional")) {
                Invoke-NexoCollector -Name ("TCE-RJ — {0} — {1}" -f $Endpoint, $Municipality) -Arguments @(
                    "coletar_tcerj", "--endpoint", $Endpoint,
                    "--ano", $TceYear.ToString(),
                    "--municipio", $Municipality,
                    "--max-paginas", $TceMaxPages.ToString(),
                    "--limite-pagina", $TcePageSize.ToString()
                ) | Out-Null
            }
        }

        if ($TceExtended) {
            $StateExtendedEndpoints = @(
                "prestacao_contas_estado", "compras_diretas_estado", "compras_covid_estado",
                "contratos_estado", "convenios_estado", "obras_paralisadas_estado",
                "situacao_funcional_estado", "receitas_estado", "empenho_estado", "dotacao_estado"
            )
            foreach ($Endpoint in $StateExtendedEndpoints) {
                $EndpointArguments = @(
                    "coletar_tcerj", "--endpoint", $Endpoint,
                    "--max-paginas", $TceMaxPages.ToString(),
                    "--limite-pagina", $TcePageSize.ToString()
                )
                if ($Endpoint -in @("receitas_estado", "empenho_estado", "dotacao_estado")) {
                    $EndpointArguments += @("--ano", $TceYear.ToString())
                }
                Invoke-NexoCollector -Name ("TCE-RJ — {0}" -f $Endpoint) -Arguments $EndpointArguments | Out-Null
            }

            $MunicipalGlobalEndpoints = @(
                "prestacao_contas_municipio", "concessoes_publicas", "convenios_municipio",
                "obras_paralisadas", "gastos_com_pessoal", "despesas_educacao",
                "indicadores_educacao", "despesas_saude", "indicadores_saude"
            )
            foreach ($Endpoint in $MunicipalGlobalEndpoints) {
                $EndpointArguments = @(
                    "coletar_tcerj", "--endpoint", $Endpoint,
                    "--max-paginas", $TceMaxPages.ToString(),
                    "--limite-pagina", $TcePageSize.ToString()
                )
                if ($Endpoint -eq "obras_paralisadas") {
                    $EndpointArguments += @("--ano", $TceYear.ToString())
                }
                Invoke-NexoCollector -Name ("TCE-RJ — {0}" -f $Endpoint) -Arguments $EndpointArguments | Out-Null
            }

            foreach ($Municipality in $TceMunicipalities) {
                foreach ($Endpoint in @(
                    "compras_diretas_municipio", "compras_covid_municipio",
                    "receitas_municipio", "receita_despesa", "dotacao_municipio",
                    "empenho_municipio", "licitante_perdedor_municipio"
                )) {
                    Invoke-NexoCollector -Name ("TCE-RJ — {0} — {1}" -f $Endpoint, $Municipality) -Arguments @(
                        "coletar_tcerj", "--endpoint", $Endpoint,
                        "--ano", $TceYear.ToString(),
                        "--municipio", $Municipality,
                        "--max-paginas", $TceMaxPages.ToString(),
                        "--limite-pagina", $TcePageSize.ToString()
                    ) | Out-Null
                }
            }

            foreach ($Endpoint in @("pagamento_convenio_tce", "despesa_total_tce", "duodecimo_tce")) {
                Invoke-NexoCollector -Name ("TCE-RJ — {0}" -f $Endpoint) -Arguments @(
                    "coletar_tcerj", "--endpoint", $Endpoint,
                    "--ano", $TceYear.ToString(),
                    "--max-paginas", $TceMaxPages.ToString(),
                    "--limite-pagina", $TcePageSize.ToString()
                ) | Out-Null
            }
            foreach ($Endpoint in @("diaria_complementar_tce", "estagiarios_tce")) {
                Invoke-NexoCollector -Name ("TCE-RJ — {0}" -f $Endpoint) -Arguments @(
                    "coletar_tcerj", "--endpoint", $Endpoint,
                    "--max-paginas", $TceMaxPages.ToString(),
                    "--limite-pagina", $TcePageSize.ToString()
                ) | Out-Null
            }
        }

        if ($TceMunicipalities.Count -eq 0) {
            Write-Warning "Nenhum município informado; endpoints municipais TCE-RJ foram ignorados."
        }
    }



    if ($RunQSA) {
        if ($QsaArchives.Count -eq 0) {
            throw "-RunQSA exige ao menos um caminho em -QsaArchives."
        }
        if ($QsaCnpjBases.Count -eq 0) {
            throw "-RunQSA exige ao menos um CNPJ-base em -QsaCnpjBases."
        }
        if ($QsaCompetencia -notmatch '^\d{4}-\d{2}$') {
            throw "-RunQSA exige -QsaCompetencia no formato AAAA-MM."
        }
        if ($QsaMaxRecords -lt 0) {
            throw "-QsaMaxRecords não pode ser negativo."
        }
        foreach ($Archive in $QsaArchives) {
            if (-not (Test-Path $Archive -PathType Leaf)) {
                throw "Arquivo QSA não encontrado: $Archive"
            }
        }
        $QsaArguments = @(
            "importar_qsa_rfb", "--competencia", $QsaCompetencia,
            "--max-registros", $QsaMaxRecords.ToString()
        )
        foreach ($Archive in $QsaArchives) {
            $QsaArguments += @("--arquivo", $Archive)
        }
        foreach ($Base in $QsaCnpjBases) {
            $QsaArguments += @("--cnpj-base", $Base)
        }
        Invoke-NexoCollector -Name "Receita Federal — QSA seletivo" -Arguments $QsaArguments | Out-Null
    }

    if ($RunTSEFinance) {
        if ([string]::IsNullOrWhiteSpace($TseFinanceArchive) -or -not (Test-Path $TseFinanceArchive)) {
            throw "Informe -TseFinanceArchive com o ZIP oficial de prestação de contas do TSE."
        }
        if ([string]::IsNullOrWhiteSpace($TseFinanceUF)) {
            throw "Informe -TseFinanceUF para limitar a coleta financeira a uma UF."
        }
        foreach ($Family in @("receitas", "despesas-contratadas", "despesas-pagas")) {
            Invoke-NexoCollector -Name ("TSE — prestação de contas — {0}" -f $Family) -Arguments @(
                "importar_financas_tse", "--ano", $TseFinanceYear.ToString(),
                "--familia", $Family, "--arquivo", $TseFinanceArchive,
                "--uf", $TseFinanceUF, "--max-registros", $TseFinanceLimit.ToString()
            ) | Out-Null
        }
    }


    if ($RunCamara) {
        $CamaraArguments = @(
            "coletar_camara_deputados", "--ano", $CamaraYear.ToString(),
            "--max-deputados", $CamaraMaxDeputies.ToString()
        )
        if (-not [string]::IsNullOrWhiteSpace($CamaraUF)) {
            $CamaraArguments += @("--uf", $CamaraUF)
        }
        if ($CamaraIncludeProposicoes) {
            $CamaraArguments += "--include-proposicoes"
        }
        Invoke-NexoCollector -Name "Câmara dos Deputados — mandatos, cota parlamentar e proposições" -Arguments $CamaraArguments | Out-Null
    }

    if ($RunAnalysis) {
        Invoke-NexoCollector -Name "Análise PNCP — concentração por órgão" -Arguments @(
            "analisar_concentracao_pncp", "--minimo-contratos", "3"
        ) | Out-Null
        Invoke-NexoCollector -Name "Análise PNCP — fornecedor em múltiplos órgãos" -Arguments @(
            "analisar_rede_fornecedores_pncp", "--minimo-orgaos", "2"
        ) | Out-Null
        Invoke-NexoCollector -Name "Análise societária — empresas fornecedoras conectadas" -Arguments @(
            "analisar_rede_societaria", "--minimo-fornecedores", "2"
        ) | Out-Null
        Invoke-NexoCollector -Name "Análise Cota Parlamentar — fornecedores com contratos PNCP" -Arguments @(
            "analisar_cota_pncp", "--minimo-despesas", "1", "--minimo-contratos", "1"
        ) | Out-Null
        Invoke-NexoCollector -Name "Análise TSE — financiamento de campanha e contratos PNCP" -Arguments @(
            "analisar_financiamento_pncp", "--minimo-movimentacoes", "1", "--minimo-contratos", "1"
        ) | Out-Null
    }

    Write-Host ""
    Write-Host "Resumo da rotina:"
    Write-Host ("Falhas: {0}" -f $Failures.Count)
    foreach ($Failure in $Failures) {
        Write-Host (" - {0}" -f $Failure) -ForegroundColor Red
    }
    Write-Host ("Log: {0}" -f $LogPath)
}
finally {
    if ((Get-Location).Path -eq $BackendDirectory) {
        Pop-Location
    }
    Stop-Transcript | Out-Null
}

if ($Failures.Count -gt 0) {
    exit 1
}
exit 0
) {
            throw "-RunQSA exige -QsaCompetencia no formato AAAA-MM."
        }
        if ($QsaMaxRecords -lt 0) {
            throw "-QsaMaxRecords não pode ser negativo."
        }
        foreach ($Archive in $QsaArchives) {
            if (-not (Test-Path $Archive -PathType Leaf)) {
                throw "Arquivo QSA não encontrado: $Archive"
            }
        }
        $QsaArguments = @(
            "importar_qsa_rfb", "--competencia", $QsaCompetencia,
            "--max-registros", $QsaMaxRecords.ToString()
        )
        foreach ($Archive in $QsaArchives) {
            $QsaArguments += @("--arquivo", $Archive)
        }
        foreach ($Base in $QsaCnpjBases) {
            $QsaArguments += @("--cnpj-base", $Base)
        }
        Invoke-NexoCollector -Name "Receita Federal — QSA seletivo" -Arguments $QsaArguments | Out-Null
    }

    if ($RunTSEFinance) {
        if ([string]::IsNullOrWhiteSpace($TseFinanceArchive) -or -not (Test-Path $TseFinanceArchive)) {
            throw "Informe -TseFinanceArchive com o ZIP oficial de prestação de contas do TSE."
        }
        if ([string]::IsNullOrWhiteSpace($TseFinanceUF)) {
            throw "Informe -TseFinanceUF para limitar a coleta financeira a uma UF."
        }
        foreach ($Family in @("receitas", "despesas-contratadas", "despesas-pagas")) {
            Invoke-NexoCollector -Name ("TSE — prestação de contas — {0}" -f $Family) -Arguments @(
                "importar_financas_tse", "--ano", $TseFinanceYear.ToString(),
                "--familia", $Family, "--arquivo", $TseFinanceArchive,
                "--uf", $TseFinanceUF, "--max-registros", $TseFinanceLimit.ToString()
            ) | Out-Null
        }
    }


    if ($RunCamara) {
        $CamaraArguments = @(
            "coletar_camara_deputados", "--ano", $CamaraYear.ToString(),
            "--max-deputados", $CamaraMaxDeputies.ToString()
        )
        if (-not [string]::IsNullOrWhiteSpace($CamaraUF)) {
            $CamaraArguments += @("--uf", $CamaraUF)
        }
        if ($CamaraIncludeProposicoes) {
            $CamaraArguments += "--include-proposicoes"
        }
        Invoke-NexoCollector -Name "Câmara dos Deputados — mandatos, cota parlamentar e proposições" -Arguments $CamaraArguments | Out-Null
    }

    if ($RunAnalysis) {
        Invoke-NexoCollector -Name "Análise PNCP — concentração por órgão" -Arguments @(
            "analisar_concentracao_pncp", "--minimo-contratos", "3"
        ) | Out-Null
        Invoke-NexoCollector -Name "Análise PNCP — fornecedor em múltiplos órgãos" -Arguments @(
            "analisar_rede_fornecedores_pncp", "--minimo-orgaos", "2"
        ) | Out-Null
        Invoke-NexoCollector -Name "Análise societária — empresas fornecedoras conectadas" -Arguments @(
            "analisar_rede_societaria", "--minimo-fornecedores", "2"
        ) | Out-Null
        Invoke-NexoCollector -Name "Análise Cota Parlamentar — fornecedores com contratos PNCP" -Arguments @(
            "analisar_cota_pncp", "--minimo-despesas", "1", "--minimo-contratos", "1"
        ) | Out-Null
        Invoke-NexoCollector -Name "Análise TSE — financiamento de campanha e contratos PNCP" -Arguments @(
            "analisar_financiamento_pncp", "--minimo-movimentacoes", "1", "--minimo-contratos", "1"
        ) | Out-Null
    }

    Write-Host ""
    Write-Host "Resumo da rotina:"
    Write-Host ("Falhas: {0}" -f $Failures.Count)
    foreach ($Failure in $Failures) {
        Write-Host (" - {0}" -f $Failure) -ForegroundColor Red
    }
    Write-Host ("Log: {0}" -f $LogPath)
}
finally {
    if ((Get-Location).Path -eq $BackendDirectory) {
        Pop-Location
    }
    Stop-Transcript | Out-Null
}

if ($Failures.Count -gt 0) {
    exit 1
}
exit 0
