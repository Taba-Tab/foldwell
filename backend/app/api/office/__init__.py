"""Everything that needs a person from the office. The owner may do more, and says so in each route."""

from fastapi import APIRouter

from app.api.office import inbox, orders, returns, stock, today, trucks

router = APIRouter(prefix="/office", tags=["Office"])
for part in (today, inbox, orders, returns, stock, trucks):
    router.include_router(part.router)
