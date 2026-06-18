$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

$Exe = Get-ChildItem dist -Filter "*.exe" | Select-Object -First 1
if (-not $Exe) {
    throw "Run scripts/build-windows.ps1 first"
}

$Process = Start-Process $Exe.FullName -PassThru
Start-Sleep -Seconds 8
if ($Process.HasExited) {
    throw "Application exited during launch smoke test"
}

$Connections = Get-NetTCPConnection -OwningProcess $Process.Id -ErrorAction SilentlyContinue
if ($Connections) {
    Stop-Process -Id $Process.Id -Force
    throw "Application opened an unexpected network connection"
}

Stop-Process -Id $Process.Id
Write-Host "Launch and offline smoke tests passed"
