# Puts a backup into a new database and a new folder, and compares every number. Nothing that exists is overwritten.
# .\scripts\restore.ps1 .backups\2026-12-25_120000 foldwell_restored .files-restored
param([Parameter(Mandatory)][string]$Backup, [Parameter(Mandatory)][string]$Database, [Parameter(Mandatory)][string]$Files)
. "$PSScriptRoot\common.ps1"
$env:FOLDWELL_PG_BIN = $Bin
$places = $Backup, $Files | ForEach-Object { $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($_) }
Invoke-Backend scripts.restore $places[0] $Database $places[1]
