$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Test-Path ".venv")) {
    py -3.11 -m venv .venv
}

& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -e ".[dev]"
& .\.venv\Scripts\python.exe -m pytest -v

Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue
& .\.venv\Scripts\pyinstaller.exe --clean --noconfirm packaging\duck_decoder.spec

$Exe = Get-ChildItem dist -Filter "*.exe" | Select-Object -First 1
if (-not $Exe) {
    throw "EXE was not produced"
}

$Hash = (Get-FileHash $Exe.FullName -Algorithm SHA256).Hash.ToLower()
"$Hash  $($Exe.Name)" | Set-Content -Encoding ascii "$($Exe.FullName).sha256"
Write-Host "Built $($Exe.FullName)"
Write-Host "SHA-256 $Hash"
