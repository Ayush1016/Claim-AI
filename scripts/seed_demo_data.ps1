$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
$VenvPy = Join-Path $RootDir ".venv\Scripts\python.exe"
& $VenvPy (Join-Path $RootDir "scripts\seed_staff_accounts.py")
