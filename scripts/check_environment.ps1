<#
.SYNOPSIS
    Checks local prerequisites for ClaimAI on Windows 10/11.
#>
$ErrorActionPreference = "Continue"

Write-Host "=== ClaimAI Environment Check ===" -ForegroundColor Cyan

function Check-Command($Name, $Command, $InstallHint) {
    $found = Get-Command $Command -ErrorAction SilentlyContinue
    if ($found) {
        $ver = & $Command --version 2>&1 | Select-Object -First 1
        Write-Host "[OK]   $Name : $ver ($($found.Source))" -ForegroundColor Green
        return $true
    } else {
        Write-Host "[MISS] $Name : Not found on PATH. $InstallHint" -ForegroundColor Yellow
        return $false
    }
}

$pyOk = Check-Command "Python" "python" "Install Python 3.11+ from https://www.python.org/downloads/"
$nodeOk = Check-Command "Node.js" "node" "Install Node.js LTS from https://nodejs.org/"
$npmOk = Check-Command "npm" "npm" "Included with Node.js"
$psqlOk = Check-Command "PostgreSQL (psql)" "psql" "Install PostgreSQL 16+ and pgvector extension"
$tessOk = Check-Command "Tesseract OCR" "tesseract" "Install Tesseract OCR for Windows (UB Mannheim)"

# Check Redis locally or via WSL2
$redisFound = Get-Command "redis-cli" -ErrorAction SilentlyContinue
if ($redisFound) {
    $ping = & redis-cli ping 2>&1
    if ($ping -match "PONG") {
        Write-Host "[OK]   Redis : Running (PONG)" -ForegroundColor Green
    } else {
        Write-Host "[WARN] Redis : redis-cli found, but server not responding ($ping)" -ForegroundColor Yellow
    }
} else {
    Write-Host "[MISS] Redis : redis-cli not on PATH. Use WSL2 Redis (wsl sudo service redis-server start) or Memurai for Windows." -ForegroundColor Yellow
}

# Check .venv
$venvPy = Join-Path $PSScriptRoot "..\.venv\Scripts\python.exe"
if (Test-Path $venvPy) {
    Write-Host "[OK]   VirtualEnv : $venvPy" -ForegroundColor Green
} else {
    Write-Host "[MISS] VirtualEnv : Run .\scripts\setup.ps1 to create .venv" -ForegroundColor Yellow
}

# Check .env
$envFile = Join-Path $PSScriptRoot "..\.env"
if (Test-Path $envFile) {
    Write-Host "[OK]   .env file : Present" -ForegroundColor Green
} else {
    Write-Host "[WARN] .env file : Missing. Copy .env.example to .env" -ForegroundColor Yellow
}

# Check ports 8000 and 5173
foreach ($port in @(8000, 5173)) {
    $conn = Get-NetTCPConnection -LocalPort $port -ErrorAction SilentlyContinue
    if ($conn) {
        Write-Host "[WARN] Port $port is currently in use (PID: $($conn[0].OwningProcess))" -ForegroundColor Yellow
    } else {
        Write-Host "[OK]   Port $port is available" -ForegroundColor Green
    }
}
