$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
$VenvPy = Join-Path $RootDir ".venv\Scripts\python.exe"

$env:ENABLE_MOCK_LLM = "true"
$env:LLM_PROVIDER = "mock"

$backendProc = $null
$frontendProc = $null
$backendLogOut = Join-Path $env:TEMP "claimai_e2e_backend.out.log"
$backendLogErr = Join-Path $env:TEMP "claimai_e2e_backend.err.log"
$frontendLogOut = Join-Path $env:TEMP "claimai_e2e_frontend.out.log"
$frontendLogErr = Join-Path $env:TEMP "claimai_e2e_frontend.err.log"

try {
    # 1. Check if backend is already live on 127.0.0.1:8001
    $backendAlreadyUp = $false
    try {
        $live = Invoke-RestMethod -Uri "http://127.0.0.1:8001/api/v1/health/live" -TimeoutSec 2
        if ($live.status -eq "alive") {
            $backendAlreadyUp = $true
            Write-Host "[INFO] Reusing running backend on http://127.0.0.1:8001"
        }
    } catch {
        $backendAlreadyUp = $false
    }

    if (-not $backendAlreadyUp) {
        Write-Host "[INFO] Starting backend on http://127.0.0.1:8001..."
        $backendProc = Start-Process -FilePath $VenvPy `
            -ArgumentList @("-B", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8001") `
            -WorkingDirectory (Join-Path $RootDir "backend") `
            -RedirectStandardOutput $backendLogOut `
            -RedirectStandardError $backendLogErr `
            -WindowStyle Hidden `
            -PassThru
    }

    # 2. Start frontend on port 5175
    Write-Host "[INFO] Starting Vite frontend on http://localhost:5175..."
    $frontendProc = Start-Process -FilePath "npx.cmd" `
        -ArgumentList @("vite", "--port", "5175", "--strictPort") `
        -WorkingDirectory (Join-Path $RootDir "frontend") `
        -RedirectStandardOutput $frontendLogOut `
        -RedirectStandardError $frontendLogErr `
        -WindowStyle Hidden `
        -PassThru

    # 3. Poll readiness up to 60s
    $readyBackend = $false
    $readyFrontend = $false
    for ($i = 0; $i -lt 60; $i++) {
        if (-not $readyBackend) {
            try {
                $r = Invoke-RestMethod -Uri "http://127.0.0.1:8001/api/v1/health/live" -TimeoutSec 2
                if ($r.status -eq "alive") { $readyBackend = $true }
            } catch {}
        }
        if (-not $readyFrontend) {
            try {
                $f = Invoke-WebRequest -Uri "http://localhost:5175" -UseBasicParsing -TimeoutSec 2
                if ($f.StatusCode -eq 200) { $readyFrontend = $true }
            } catch {}
        }
        if ($readyBackend -and $readyFrontend) { break }
        Start-Sleep -Seconds 1
    }

    if (-not $readyBackend) { throw "Backend failed to become ready on 127.0.0.1:8001. Check $backendLogErr" }
    if (-not $readyFrontend) { throw "Frontend failed to become ready on localhost:5175. Check $frontendLogErr" }

    # 4. Run full Playwright E2E journey
    Write-Host "[INFO] Running Playwright full-site E2E verification..."
    & $VenvPy -B (Join-Path $RootDir "tests\e2e\test_playwright_full_site.py") "http://localhost:5175"
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
} finally {
    if ($frontendProc -and -not $frontendProc.HasExited) {
        & taskkill.exe /PID $frontendProc.Id /T /F 2>&1 | Out-Null
    }
    if ($backendProc -and -not $backendProc.HasExited) {
        & taskkill.exe /PID $backendProc.Id /T /F 2>&1 | Out-Null
    }
}
