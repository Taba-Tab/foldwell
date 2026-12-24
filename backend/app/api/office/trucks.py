"""The truck board and its load lists."""

from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Response

from app.api.deps import OfficeRead, OfficeWrite
from app.api.files import send_file
from app.core.errors import not_found
from app.models import Stop
from app.schemas.orders import MoveStopIn, TripIn
from app.services import trucks
from app.services.load_lists import load_list_pdf

router = APIRouter(prefix="/trucks")


def monday_of(day: date) -> date:
    return day - timedelta(days=day.weekday())


@router.get("")
def board(ctx: OfficeRead, day: date | None = None) -> dict[str, Any]:
    """The week around a day: trips with their warnings, and stops without a truck."""
    return trucks.board(ctx, monday_of(day or ctx.today))


@router.post("/stops/{stop_id}")
def move_stop(stop_id: int, wish: MoveStopIn, ctx: OfficeWrite) -> dict[str, Any]:
    """Puts a stop on a truck, changes its place in the line, or takes it off. Answers with the new week."""
    stop = trucks.put_stop(ctx, stop_id, wish.truck_id, wish.day, wish.position)
    return trucks.board(ctx, monday_of(stop.day))


@router.get("/stops/{stop_id}/fits")
def fits(stop_id: int, ctx: OfficeRead) -> list[dict[str, Any]]:
    """What each truck would say to this stop."""
    stop = ctx.db.get(Stop, (ctx.workspace_id, stop_id))
    if stop is None:
        raise not_found("stop")
    return trucks.fits(ctx, stop)


@router.post("/trips")
def set_trip(wish: TripIn, ctx: OfficeWrite) -> dict[str, Any]:
    """Who is on the truck, and when it leaves."""
    trucks.set_trip(ctx, wish.truck_id, wish.day, wish.crew, wish.start)
    return trucks.board(ctx, monday_of(wish.day))


@router.get("/trips/{trip_id}/load-list.pdf")
def load_list(trip_id: int, ctx: OfficeRead) -> Response:
    return send_file(*load_list_pdf(ctx, trip_id))
