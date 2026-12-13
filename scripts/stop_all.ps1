$ErrorActionPreference = "Continue"
Write-Host "Stopping local non-Docker ClaimAI processes on ports 8001 and 5173..." -ForegroundColor Cyan
foreach ($port in @(8001, 5173)) {
    $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    foreach ($c in $conns) {
        if ($c.OwningProcess -gt 0) {
            $proc = Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue
            if ($proc -and $proc.ProcessName -notmatch "docker|vpnkit") {
                Write-Host "Stopping local process $($proc.ProcessName) (PID $($c.OwningProcess)) on port $port"
                Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue
            }
        }
    }
}
