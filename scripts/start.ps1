# Starts the application on http://127.0.0.1:8055. Stop it with Ctrl+C.
. "$PSScriptRoot\common.ps1"
& "$PSScriptRoot\db-start.ps1"
Invoke-Backend uvicorn app.main:app --host 127.0.0.1 --port 8055 --no-access-log
