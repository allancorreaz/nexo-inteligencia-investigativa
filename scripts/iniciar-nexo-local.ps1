<#
.SYNOPSIS
  Sobe o NEXO local completo: backend (8010) com Ollama + frontend React (5173).

.EXAMPLE
  .\scripts\iniciar-nexo-local.ps1
  .\scripts\iniciar-nexo-local.ps1 -Coletar
#>
param(
    [switch]$Coletar,
    [string]$ModeloOllama = "llama3.1:8b"
)

$ErrorActionPreference = "Stop"
$Raiz = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Raiz "backend"
$Frontend = Join-Path $Raiz "frontend"

$Python = Join-Path $Backend ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { $Python = "python" }

Write-Host "[1/5] Dependencias do backend..." -ForegroundColor Cyan
& $Python -m pip install -r (Join-Path $Backend "requirements.txt") --quiet

Write-Host "[2/5] Migracoes e fontes..." -ForegroundColor Cyan
Push-Location $Backend
& $Python manage.py migrate --noinput
& $Python manage.py registrar_fontes_publicas
if ($Coletar) {
    Write-Host "Coletando dados reais (IBGE + Senado + Camara RJ)..." -ForegroundColor Cyan
    & $Python manage.py coletar_ibge
    & $Python manage.py coletar_senado
    & $Python manage.py coletar_camara_deputados --ano 2026 --uf RJ --max-deputados 46 --max-paginas-despesas 2 --include-proposicoes
}
Pop-Location

Write-Host "[3/5] Verificando Ollama..." -ForegroundColor Cyan
try {
    $tags = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -TimeoutSec 5
    $modelos = $tags.models | ForEach-Object { $_.name }
    if ($modelos -contains $ModeloOllama) {
        Write-Host "Ollama OK, modelo $ModeloOllama presente." -ForegroundColor Green
    } else {
        Write-Host "Baixe o modelo: ollama pull $ModeloOllama" -ForegroundColor Yellow
    }
    $env:NEXO_OLLAMA_ENABLED = "1"
    $env:NEXO_OLLAMA_MODEL = $ModeloOllama
} catch {
    Write-Host "Ollama nao respondeu em 127.0.0.1:11434; assistente ficara indisponivel." -ForegroundColor Yellow
    $env:NEXO_OLLAMA_ENABLED = "0"
}

Write-Host "[4/5] Dependencias do frontend..." -ForegroundColor Cyan
Push-Location $Frontend
if (-not (Test-Path "node_modules")) { npm install }
Pop-Location

Write-Host "[5/5] Subindo backend (8010) e frontend (5173)..." -ForegroundColor Green
$backendJob = Start-Job -ScriptBlock {
    param($Backend, $Python)
    Set-Location $Backend
    $env:NEXO_OLLAMA_ENABLED = "1"
    & $Python manage.py runserver 127.0.0.1:8010
} -ArgumentList $Backend, $Python

Write-Host "Abra http://127.0.0.1:5173 no navegador. Ctrl+C para parar o frontend." -ForegroundColor Green
try {
    Push-Location $Frontend
    $env:VITE_NEXO_API_BASE = "http://127.0.0.1:8010/api"
    npm run dev
} finally {
    Pop-Location
    Stop-Job $backendJob -ErrorAction SilentlyContinue
    Remove-Job $backendJob -ErrorAction SilentlyContinue
}
