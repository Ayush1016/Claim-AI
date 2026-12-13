param([switch]$InstallDev)

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
Set-Location $RootDir

$venvDir = Join-Path $RootDir ".venv"
$venvPy = Join-Path $venvDir "Scripts\python.exe"
$venvPip = Join-Path $venvDir "Scripts\pip.exe"

if (-not (Test-Path $venvPy)) {
    python -m venv $venvDir
}

& $venvPy -m pip install --upgrade pip
$reqFile = if ($InstallDev) { "backend\requirements-dev.txt" } else { "backend\requirements.txt" }
& $venvPip install -r (Join-Path $RootDir $reqFile)

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
}

New-Item -ItemType Directory -Path (Join-Path $RootDir "data\documents") -Force | Out-Null

Push-Location (Join-Path $RootDir "frontend")
try {
    npm install
} finally {
    Pop-Location
}
