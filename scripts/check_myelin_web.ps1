$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$RuntimeFile = Join-Path $ProjectRoot "data\web_runtime\runtime.json"

if (-not (Test-Path $RuntimeFile)) {
    Write-Host "Runtime file not found: $RuntimeFile"
    exit 1
}

$runtime = Get-Content $RuntimeFile -Encoding UTF8 | ConvertFrom-Json
Write-Host "PID: $($runtime.pid)"
Write-Host "URL: $($runtime.url)"
Write-Host "DB: $($runtime.db_dir)"
Write-Host "Ready: $($runtime.url)/api/ready"
