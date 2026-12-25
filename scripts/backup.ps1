# Makes one backup of database and files in the folder .backups, or in the folder that you name. The app may go on running.
param([string]$Folder)
. "$PSScriptRoot\common.ps1"
$env:FOLDWELL_PG_BIN = $Bin
if ($Folder) { Invoke-Backend scripts.backup $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Folder) } else { Invoke-Backend scripts.backup }
