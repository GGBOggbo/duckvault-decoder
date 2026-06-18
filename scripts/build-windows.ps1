$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

$PythonTag = $null
foreach ($Candidate in @("-3.11", "-3.10")) {
    & cmd.exe /d /c "py $Candidate -c ""import sys"" >nul 2>nul"
    if ($LASTEXITCODE -eq 0) {
        $PythonTag = $Candidate
        break
    }
}

if (-not $PythonTag) {
    throw "需要安装 Python 3.10 或 3.11（64 位）"
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Remove-Item -Recurse -Force .venv -ErrorAction SilentlyContinue
    & py $PythonTag -m venv .venv
}

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    throw "Python 虚拟环境创建失败"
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
