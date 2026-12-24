"""The first screen of the office."""

from typing import Any

from fastapi import APIRouter

from app.api.deps import OfficeRead, OfficeWrite
from app.schemas.orders import SolvedIn
from app.services.office_orders import solve_point
from app.services.today import today

router = APIRouter()


@router.get("/today")
def read_today(ctx: OfficeRead) -> dict[str, Any]:
    """What needs a person now, and the trucks of today."""
    return today(ctx)


@router.post("/points/{point_id}/solve")
def solve(point_id: int, wish: SolvedIn, ctx: OfficeWrite) -> dict[str, Any]:
    """A problem of the crew is solved, with a few words about how."""
    return {"order_id": solve_point(ctx, point_id, wish.text)}
