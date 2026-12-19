<#
.SYNOPSIS
  Sobe o NEXO local com dados reais e assistente Ollama, em um comando.

.EXAMPLE
  .\scripts\iniciar-nexo.ps1
  .\scripts\iniciar-nexo.ps1 -Coletar          # coleta IBGE + PNCP (ultimos 30 dias) antes de subir
  .\scripts\iniciar-nexo.ps1 -Coletar -SemOllama
#>
param(
    [switch]$Coletar,
    [switch]$SemOllama,
    [int]$Porta = 8000,
    [string]$ModeloOllama = "llama3.1:8b"
)

$ErrorActionPreference = "Stop"
$Raiz = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Raiz "backend"
Set-Location $Backend

# Python do venv, se existir; senao, o do sistema
$Python = Join-Path $Backend ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { $Python = "python" }
Write-Host "Python: $Python" -ForegroundColor Cyan

Write-Host "`n[1/5] Migracoes do banco..." -ForegroundColor Cyan
& $Python manage.py migrate --noinput

Write-Host "`n[2/5] Catalogo de fontes oficiais..." -ForegroundColor Cyan
& $Python manage.py registrar_fontes_publicas

if ($Coletar) {
    Write-Host "`n[3/5] Coletando dados reais (IBGE + PNCP ultimos 30 dias)..." -ForegroundColor Cyan
    & $Python manage.py coletar_ibge
    $Inicial = (Get-Date).AddDays(-30).ToString("yyyyMMdd")
    $Final = (Get-Date).ToString("yyyyMMdd")
    & $Python manage.py coletar_pncp --data-inicial $Inicial --data-final $Final --max-paginas 5 --tamanho-pagina 50
} else {
    Write-Host "`n[3/5] Coleta pulada (use -Coletar para buscar dados novos)." -ForegroundColor Yellow
}

if (-not $SemOllama) {
    Write-Host "`n[4/5] Verificando Ollama local..." -ForegroundColor Cyan
    try {
        $tags = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -TimeoutSec 5
        $modelos = $tags.models | ForEach-Object { $_.name }
        if ($modelos -contains $ModeloOllama) {
            Write-Host "Ollama OK, modelo $ModeloOllama presente." -ForegroundColor Green
        } else {
            Write-Host "Ollama no ar, mas o modelo $ModeloOllama nao esta baixado. Rode: ollama pull $ModeloOllama" -ForegroundColor Yellow
        }
        $env:NEXO_OLLAMA_ENABLED = "1"
        $env:NEXO_OLLAMA_MODEL = $ModeloOllama
    } catch {
        Write-Host "Ollama nao respondeu em 127.0.0.1:11434. O assistente ficara desligado; abra o Ollama e rode de novo." -ForegroundColor Yellow
        $env:NEXO_OLLAMA_ENABLED = "0"
    }
} else {
    $env:NEXO_OLLAMA_ENABLED = "0"
}

Write-Host "`n[5/5] Subindo o NEXO em http://127.0.0.1:$Porta (Ctrl+C para parar)" -ForegroundColor Green
& $Python manage.py runserver "127.0.0.1:$Porta"
