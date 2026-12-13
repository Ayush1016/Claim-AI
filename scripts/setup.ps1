<#
.SYNOPSIS
    Sets up ClaimAI local development environment on Windows.
    Does not silently install system-level software.
#>
param(
    [switch]$InstallDev,
    [switch]$SeedDemo
)

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
Set-Location $RootDir

Write-Host "=== ClaimAI Local Setup ===" -ForegroundColor Cyan
& "$PSScriptRoot\check_environment.ps1"

$venvDir = Join-Path $RootDir ".venv"
$venvPy = Join-Path $venvDir "Scripts\python.exe"
$venvPip = Join-Path $venvDir "Scripts\pip.exe"

if (-not (Test-Path $venvPy)) {
    Write-Host "Creating Python virtual environment at $venvDir..." -ForegroundColor Cyan
    python -m venv $venvDir
}

Write-Host "Upgrading pip..." -ForegroundColor Cyan
& $venvPy -m pip install --upgrade pip

$reqFile = Join-Path $RootDir "backend\requirements.txt"
if ($InstallDev) {
    $reqFile = Join-Path $RootDir "backend\requirements-dev.txt"
}
Write-Host "Installing backend dependencies from $reqFile..." -ForegroundColor Cyan
& $venvPip install -r $reqFile

if (-not (Test-Path (Join-Path $RootDir ".env"))) {
    Copy-Item (Join-Path $RootDir ".env.example") (Join-Path $RootDir ".env")
    Write-Host "Created .env from .env.example. Please review and add OPENROUTER_API_KEY." -ForegroundColor Yellow
}

$dataDocs = Join-Path $RootDir "data\documents"
if (-not (Test-Path $dataDocs)) {
    New-Item -ItemType Directory -Path $dataDocs -Force | Out-Null
}

$frontendPkg = Join-Path $RootDir "frontend\package.json"
if (Test-Path $frontendPkg) {
    Write-Host "Installing frontend dependencies..." -ForegroundColor Cyan
    Push-Location (Join-Path $RootDir "frontend")
    npm install
    Pop-Location
}

Write-Host "Setup complete. Next steps:" -ForegroundColor Green
Write-Host "  1. Ensure PostgreSQL (+ pgvector) and Redis are running."
Write-Host "  2. Run .\scripts\migrate.ps1"
Write-Host "  3. Run .\scripts\start_all.ps1"
