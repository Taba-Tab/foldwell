# Creates all tables again and fills them with the demo company. Everything in the normal database is lost.
. "$PSScriptRoot\common.ps1"
Invoke-Backend alembic downgrade base
Invoke-Backend alembic upgrade head
Invoke-Backend scripts.build_demo
