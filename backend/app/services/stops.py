"""The delivery and the pickup of an order, with their time windows. They exist as soon as the order is booked."""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import select

from app.models import Order, Stop, StopKind, StopState
from app.services.context import Context

MORNING, AFTERNOON, NIGHT = (480, 720), (720, 1020), (1320, 1440)


@dataclass(frozen=True, slots=True)
class Window:
    day: date
    start: int
    end: int
    is_exact: bool = False


def windows(order: Order) -> dict[StopKind, Window]:
    """Morning or afternoon, an exact hour if the customer has booked it, or late at night after the event."""
    place, options = order.place, order.options
    start, end = AFTERNOON if place.get("delivery_part") == "afternoon" else MORNING
    exact = bool(options.get("exact_window"))
    if exact:
        start = int(place.get("exact_hour") or 9) * 60
        end = start + 60
    pickup = NIGHT if options.get("late_pickup") else AFTERNOON if place.get("pickup_part") == "afternoon" else MORNING
    return {StopKind.DELIVERY: Window(order.delivery_day, start, end, exact), StopKind.PICKUP: Window(order.pickup_day, *pickup)}


def stops_of(ctx: Context, order_id: int) -> dict[StopKind, Stop]:
    return {stop.kind: stop for stop in ctx.db.scalars(select(Stop).where(Stop.order_id == order_id))}


def plan_stops(ctx: Context, order: Order) -> None:
    """Creates both stops, or brings them up to date after a change. The crew sees that a list has changed by its revision."""
    known = stops_of(ctx, order.id)
    for kind, window in windows(order).items():
        stop = known.get(kind)
        if stop is None:
            ctx.db.add(
                Stop(
                    workspace_id=ctx.workspace_id, order_id=order.id, kind=kind, day=window.day, window_start=window.start, window_end=window.end,
                    is_exact=window.is_exact, state=StopState.PLANNED,
                )
            )  # fmt: skip
        elif stop.state != StopState.DONE:
            if stop.day != window.day:
                # Another day means another trip. The office has to put it on a truck again.
                stop.trip_id, stop.position = None, 0
            stop.day, stop.window_start, stop.window_end, stop.is_exact = window.day, window.start, window.end, window.is_exact
            stop.revision += 1
    ctx.db.flush()


def cancel_stops(ctx: Context, order_id: int) -> None:
    """The rows stay. A phone without a signal may still have this stop on its list, and it should learn that it is off."""
    for stop in stops_of(ctx, order_id).values():
        if stop.state != StopState.DONE:
            stop.state, stop.revision = StopState.CANCELLED, stop.revision + 1
    ctx.db.flush()
