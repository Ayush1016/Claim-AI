$ErrorActionPreference = "Continue"
Write-Host "Checking ClaimAI health endpoints..." -ForegroundColor Cyan
try {
    $live = Invoke-RestMethod -Uri "http://127.0.0.1:8001/api/v1/health/live" -TimeoutSec 5
    Write-Host "[OK] Liveness: $($live | ConvertTo-Json -Compress)" -ForegroundColor Green
} catch {
    Write-Host "[FAIL] Liveness endpoint unreachable: $_" -ForegroundColor Red
}
try {
    $ready = Invoke-RestMethod -Uri "http://127.0.0.1:8001/api/v1/health/ready" -TimeoutSec 5
    Write-Host "[OK] Readiness: $($ready | ConvertTo-Json -Compress)" -ForegroundColor Green
} catch {
    Write-Host "[WARN] Readiness endpoint returned error or unreachable: $_" -ForegroundColor Yellow
}
