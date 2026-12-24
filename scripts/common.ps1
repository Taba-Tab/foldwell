# Shared by all scripts: paths and the values from .env
$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
$Data = Join-Path $Root '.postgres'
$EnvFile = Join-Path $Root '.env'
$Bin = if ($env:FOLDWELL_PG_BIN) { $env:FOLDWELL_PG_BIN } else { 'C:\Program Files\PostgreSQL\17\bin' }
$Python = Join-Path $Root 'backend\.venv\Scripts\python.exe'
if (-not (Get-Command node -ErrorAction SilentlyContinue)) { $env:Path = "C:\Program Files\nodejs;$env:Path" }

function Read-EnvValue([string]$Name) {
    $line = Get-Content $EnvFile | Where-Object { $_ -match "^$Name=" } | Select-Object -First 1
    if ($line) { $line.Substring($Name.Length + 1) }
}

function New-Secret([int]$Length = 24) {
    $bytes = New-Object byte[] $Length
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    -join ($bytes | ForEach-Object { $_.ToString('x2') })
}

# Runs a Python module of the backend and stops the script when it fails.
function Invoke-Backend {
    Push-Location (Join-Path $Root 'backend')
    try { & $Python -m @args; if ($LASTEXITCODE) { throw "python -m $args failed." } } finally { Pop-Location }
}
