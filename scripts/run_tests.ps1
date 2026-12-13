$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
$VenvPy = Join-Path $RootDir ".venv\Scripts\python.exe"
Push-Location (Join-Path $RootDir "backend")
try {
    & $VenvPy -m pytest -c pyproject.toml -v --cov=app --cov-report=term-missing
} finally {
    Pop-Location
}
