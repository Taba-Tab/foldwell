"""Numbers for the owner."""

from typing import Annotated, Any

from fastapi import APIRouter, Query

from app.api.deps import OwnerRead
from app.services import reports

router = APIRouter(prefix="/reports")


@router.get("")
def report(ctx: OwnerRead, months: Annotated[int, Query(ge=1, le=12)] = 6) -> dict[str, Any]:
    """Money per month, open balances, how busy every item is, and what had to be refused."""
    return reports.report(ctx, months)
