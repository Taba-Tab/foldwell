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
    reports,
    returns,
    settings,
    stock,
    today,
    trucks,
    uploads,
    website,
)

router = APIRouter(prefix="/office", tags=["Office"])
DAILY = (today, inbox, orders, returns, stock, trucks, catalog, customers, guide, outbox)
COMPANY = (imports, exports, reports, website, settings, activity, assistant, uploads)
for part in DAILY + COMPANY:
    router.include_router(part.router)
