"""Everything that needs a person from the office. The owner may do more, and says so in each route."""

from fastapi import APIRouter

from app.api.office import activity, catalog, customers, exports, imports, inbox, orders, returns, stock, today, trucks, uploads, website

router = APIRouter(prefix="/office", tags=["Office"])
for part in (today, inbox, orders, returns, stock, trucks, catalog, customers, imports, exports, website, activity, uploads):
    router.include_router(part.router)
