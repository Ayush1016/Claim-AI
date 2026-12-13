$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
$VenvPy = Join-Path $RootDir ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPy)) { throw "Virtual environment not found. Run .\scripts\setup.ps1 first." }

Push-Location (Join-Path $RootDir "backend")
try {
    & $VenvPy -m uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
} finally {
    Pop-Location
}
