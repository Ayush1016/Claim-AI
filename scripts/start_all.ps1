$ErrorActionPreference = "Continue"
$RootDir = Split-Path -Parent $PSScriptRoot
Write-Host "Starting ClaimAI local services..." -ForegroundColor Cyan

Start-Process powershell -ArgumentList "-NoExit", "-File", "`"$PSScriptRoot\start_backend.ps1`""
Start-Process powershell -ArgumentList "-NoExit", "-File", "`"$PSScriptRoot\start_frontend.ps1`""
Write-Host "Backend (http://127.0.0.1:8001) and Frontend (http://localhost:5173) launched." -ForegroundColor Green
Write-Host "Optional: Run .\scripts\start_worker.ps1 and .\scripts\start_scheduler.ps1 if Redis is running." -ForegroundColor Yellow
