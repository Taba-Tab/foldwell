# Stops the private PostgreSQL server of this project. Other servers are not affected.
. "$PSScriptRoot\common.ps1"
& "$Bin\pg_ctl.exe" stop -D $Data -m fast
