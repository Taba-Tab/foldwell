# Installs everything a new computer needs: Python packages, Node packages, database and demo company.
. "$PSScriptRoot\common.ps1"
if (-not (Test-Path $Python)) { py -m venv (Join-Path $Root 'backend\.venv') }
& $Python -m pip install --disable-pip-version-check -q -r (Join-Path $Root 'backend\requirements-dev.txt')
if ($LASTEXITCODE) { throw 'pip failed.' }
Push-Location (Join-Path $Root 'frontend')
try { npm ci --no-fund --no-audit; if ($LASTEXITCODE) { throw 'npm failed.' }; npm run build; if ($LASTEXITCODE) { throw 'The build failed.' } } finally { Pop-Location }
if (Test-Path $Data) { & "$PSScriptRoot\db-start.ps1" } else { & "$PSScriptRoot\db-create.ps1" }
Invoke-Backend alembic upgrade head
Invoke-Backend scripts.build_demo
Write-Host 'Done. Start the application with .\scripts\start.ps1'
