# Creates a private PostgreSQL server for this project in the folder .postgres.
# It does not touch the PostgreSQL service of this computer and needs no administrator password.
. "$PSScriptRoot\common.ps1"

if (Test-Path $Data) { Write-Host 'The folder .postgres already exists. Nothing to do.'; exit 0 }
if (-not (Test-Path "$Bin\initdb.exe")) { throw "initdb.exe was not found in $Bin. Set FOLDWELL_PG_BIN to the bin folder of PostgreSQL." }

$port = 5452
while (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) { $port++ }

$admin = New-Secret
$owner = New-Secret
$passwordFile = Join-Path $Root '.pg-password.tmp'
[IO.File]::WriteAllText($passwordFile, $admin)
try {
    & "$Bin\initdb.exe" -D $Data -U foldwell_admin -A scram-sha-256 --pwfile=$passwordFile -E UTF8 --locale=C | Out-Null
    if ($LASTEXITCODE) { throw 'initdb failed.' }
} finally { Remove-Item $passwordFile -Force }

Add-Content (Join-Path $Data 'postgresql.conf') "`nport = $port`nlisten_addresses = '127.0.0.1'`nmax_connections = 300`n"

$place = "127.0.0.1:$port/foldwell"
@(
    '# Written by scripts\db-create.ps1. Never commit this file.'
    "DATABASE_OWNER_URL=postgresql+psycopg://foldwell_owner:$owner@$place"
    "DATABASE_APP_URL=postgresql+psycopg://foldwell_app:$(New-Secret)@$place"
    "DATABASE_PORTAL_URL=postgresql+psycopg://foldwell_portal:$(New-Secret)@$place"
    "DATABASE_CLEANER_URL=postgresql+psycopg://foldwell_cleaner:$(New-Secret)@$place"
    "SECRET_KEY=$(New-Secret 32)"
    "FOLDWELL_PG_PORT=$port"
    "FOLDWELL_PG_ADMIN_PASSWORD=$admin"
) | Out-File $EnvFile -Encoding ascii

& "$PSScriptRoot\db-start.ps1"
$env:PGPASSWORD = $admin
$connect = '-h', '127.0.0.1', '-p', $port, '-U', 'foldwell_admin'
& "$Bin\psql.exe" @connect -d postgres -q -v ON_ERROR_STOP=1 -c "CREATE ROLE foldwell_owner LOGIN CREATEDB CREATEROLE PASSWORD '$owner'"
foreach ($name in 'foldwell', 'foldwell_test', 'foldwell_e2e') {
    & "$Bin\createdb.exe" @connect -O foldwell_owner $name
    if ($LASTEXITCODE) { throw "The database $name was not created." }
}
$env:PGPASSWORD = $null
Invoke-Backend scripts.create_roles
Write-Host "Ready: PostgreSQL runs on port $port with the databases foldwell, foldwell_test and foldwell_e2e."
