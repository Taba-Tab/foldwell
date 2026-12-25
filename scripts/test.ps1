# Runs all checks and all tests: style, types, backend, frontend, and the browser tests in Chrome.
. "$PSScriptRoot\common.ps1"
& "$PSScriptRoot\db-start.ps1"
Invoke-Backend ruff check .
Invoke-Backend ruff format --check .
Invoke-Backend mypy
Invoke-Backend pytest tests -q -n 8 --dist worksteal
Push-Location (Join-Path $Root 'frontend')
try {
    foreach ($step in 'types', 'lint', 'test', 'build', 'e2e') { npm run $step; if ($LASTEXITCODE) { throw "npm run $step failed." } }
} finally { Pop-Location }
