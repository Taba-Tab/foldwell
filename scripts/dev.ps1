# Development: the app on http://127.0.0.1:8055 with reload, its scripts and styles from Vite on port 5195 with hot updates.
. "$PSScriptRoot\common.ps1"
& "$PSScriptRoot\db-start.ps1"
$env:VITE_DEV_URL = 'http://127.0.0.1:5195'
$app = Start-Process $Python -ArgumentList '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8055', '--reload' -WorkingDirectory (Join-Path $Root 'backend') -PassThru -NoNewWindow
Push-Location (Join-Path $Root 'frontend')
try { npm run dev } finally { Pop-Location; Stop-Process -Id $app.Id -ErrorAction SilentlyContinue; $env:VITE_DEV_URL = $null }
