$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$RuntimeFile = Join-Path $ProjectRoot "data\web_runtime\runtime.json"

if (-not (Test-Path $RuntimeFile)) {
    Write-Host "Runtime file not found: $RuntimeFile"
    exit 0
}

$runtime = Get-Content $RuntimeFile -Encoding UTF8 | ConvertFrom-Json
$pidValue = [int]$runtime.pid

$process = Get-Process -Id $pidValue -ErrorAction SilentlyContinue
if ($null -ne $process) {
    Stop-Process -Id $pidValue -Force
    Write-Host "Stopped Myelin Web UI PID $pidValue"
} else {
    Write-Host "Process already stopped: $pidValue"
}

if (Test-Path $RuntimeFile) {
    Remove-Item $RuntimeFile -Force
}
