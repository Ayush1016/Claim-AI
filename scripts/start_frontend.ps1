$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
$FrontendDir = Join-Path $RootDir "frontend"
if (-not (Test-Path (Join-Path $FrontendDir "package.json"))) { throw "Frontend not found at $FrontendDir" }

Push-Location $FrontendDir
try {
    npm run dev
} finally {
    Pop-Location
}
