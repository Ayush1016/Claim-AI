# Windows-compatible Celery worker execution using --pool=solo
$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
$VenvPy = Join-Path $RootDir ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPy)) { throw "Virtual environment not found. Run .\scripts\setup.ps1 first." }

Push-Location (Join-Path $RootDir "backend")
try {
    & $VenvPy -m celery -A app.workers.celery_app:celery_app worker --loglevel=info --pool=solo -Q default,documents,ai
} finally {
    Pop-Location
}
