$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Python = "E:\app\miniforge3\envs\diting\python.exe"
$RuntimeDir = Join-Path $ProjectRoot "data\web_runtime"
$RuntimeFile = Join-Path $RuntimeDir "runtime.json"
$LogFile = Join-Path $RuntimeDir "web.log"

New-Item -ItemType Directory -Force -Path $RuntimeDir | Out-Null

if (Test-Path $RuntimeFile) {
    Remove-Item $RuntimeFile -Force
}

$env:PYTHONPATH = "src"

$arguments = @(
    "-m"
    "myelin"
    "web"
    "--host"
    "127.0.0.1"
    "--port"
    "8765"
    "--runtime-file"
    $RuntimeFile
)

$process = Start-Process `
    -FilePath $Python `
    -ArgumentList $arguments `
    -WorkingDirectory $ProjectRoot `
    -RedirectStandardOutput $LogFile `
    -RedirectStandardError $LogFile `
    -WindowStyle Hidden `
    -PassThru

Write-Host "Started Myelin Web UI"
Write-Host "PID: $($process.Id)"
Write-Host "Runtime file: $RuntimeFile"
Write-Host "Log file: $LogFile"
Write-Host "URL: http://127.0.0.1:8765"
