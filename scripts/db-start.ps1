# Starts the private PostgreSQL server of this project.
. "$PSScriptRoot\common.ps1"
if (-not (Test-Path $Data)) { throw 'There is no database server yet. Run .\scripts\setup.ps1 first.' }
& "$Bin\pg_ctl.exe" status -D $Data | Out-Null
if ($LASTEXITCODE -eq 0) { Write-Host 'PostgreSQL is already running.'; exit 0 }
# The output of "pg_ctl start" must never be piped: the server keeps the pipe open and the command would never return.
# Start-Process keeps the server independent from this window. Its own -Wait would also wait for the server itself.
$log = Join-Path $Data 'server.log'
Start-Process -FilePath "$Bin\pg_ctl.exe" -ArgumentList 'start', '-D', "`"$Data`"", '-l', "`"$log`"", '-w' -WindowStyle Hidden -PassThru | ForEach-Object { $null = $_.WaitForExit(60000) }
& "$Bin\pg_ctl.exe" status -D $Data | Out-Null
if ($LASTEXITCODE) { throw 'PostgreSQL did not start. See .postgres\server.log.' }
Write-Host 'PostgreSQL is running.'
