"""Everything that needs a person from the office. The owner may do more, and says so in each route."""

from fastapi import APIRouter

from app.api.office import (
    activity,
    assistant,
    catalog,
    customers,
    exports,
    guide,
    imports,
    inbox,
    orders,
    outbox,
    returns,
    stock,
    today,
    trucks,
    uploads,
    website,
)

router = APIRouter(prefix="/office", tags=["Office"])
for part in (today, inbox, orders, returns, stock, trucks, catalog, customers, guide, outbox, imports, exports, website, activity, assistant, uploads):
    router.include_router(part.router)
