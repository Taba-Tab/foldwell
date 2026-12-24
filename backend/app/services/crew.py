"""The day of a crew member, and what the phone reports from the road.

A phone without a signal keeps its reports in a line and sends them later. So a report can arrive twice, late, in another
order than usual, or after the office has changed the stop. Every report has a number that the phone has given to it, and
the database accepts each number once.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.core.clock import day_text
from app.core.errors import AppError, not_found
from app.domain.crew import STEP_OF, furthest, pack_words, packs_of, step_words
from app.domain.orders import may_become
from app.models import CrewAction, OpenPoint, Order, OrderState, Photo, Stop, StopKind, StopState, Trip, TripCrew, Truck
from app.services import letters
from app.services.catalog import load_catalog
from app.services.context import Actor, CompanyFacts, Context, work_in
from app.services.emails import write
from app.services.files import store
from app.services.orders import customer_of, lock_order, set_state
from app.services.pictures import clean_picture
from app.services.trucks import StopFacts, crew_of, place_notes, stop_facts, trip_plan

SAVED, KNOWN, CONFLICT, REFUSED = "saved", "known", "conflict", "refused"
# When these reports come from an old list, somebody in the office has to compare
IMPORTANT = {"loaded", "work_done", "count", "sign", "nobody"}


# ---------------------------------------------------------------- the day on the phone


def day_of(ctx: Context, member_id: int) -> dict[str, Any]:
    """All stops of this person for yesterday, today and tomorrow. Never a price."""
    days = [ctx.today + timedelta(days=i) for i in (-1, 0, 1)]
    rows = ctx.db.execute(
        select(Trip, Truck).join(Truck, Truck.id == Trip.truck_id).join(TripCrew, TripCrew.trip_id == Trip.id)
        .where(TripCrew.member_id == member_id, Trip.day.in_(days)).order_by(Trip.day, Trip.start_minute, Trip.id)
    ).all()  # fmt: skip
    trips = [row.Trip for row in rows]
    stops = ctx.db.scalars(select(Stop).where(Stop.trip_id.in_([trip.id for trip in trips])).order_by(Stop.position, Stop.id))
    facts, crews = stop_facts(ctx, stops), crew_of(ctx, [trip.id for trip in trips])
    photos: dict[int, list[Photo]] = {}
    for photo in ctx.db.scalars(select(Photo).where(Photo.stop_id.in_([fact.stop.id for fact in facts])).order_by(Photo.id)):
        photos.setdefault(photo.stop_id or 0, []).append(photo)
    out = []
    for row in rows:
        mine = [fact for fact in facts if fact.stop.trip_id == row.Trip.id]
        plan = trip_plan(ctx, row.Truck, row.Trip, [fact for fact in mine if fact.stop.state != StopState.CANCELLED], len(crews.get(row.Trip.id, [])))
        arrivals = {arrival.id: arrival.arrive for arrival in plan.arrivals}
        out.append(
            {
                "id": row.Trip.id, "truck": row.Truck.name, "day": row.Trip.day.isoformat(), "start": row.Trip.start_minute,
                "crew": [member.name for member in crews.get(row.Trip.id, [])],
                "stops": [stop_out(ctx, fact, arrivals.get(fact.stop.id), photos.get(fact.stop.id, [])) for fact in mine],
            }
        )  # fmt: skip
    member = {"id": member_id, "name": ctx.actor.name}
    return {"member": member, "today": ctx.today.isoformat(), "days": [day.isoformat() for day in days], "trips": out, "read_at": ctx.now.isoformat()}


def stop_out(ctx: Context, facts: StopFacts, arrive: int | None, photos: Iterable[Photo]) -> dict[str, Any]:
    stop, order, customer, catalog = facts.stop, facts.order, facts.customer, load_catalog(ctx)
    ordered = sorted(facts.counts.items(), key=lambda pair: catalog.priced[pair[0]].position)
    return {
        "id": stop.id, "kind": stop.kind, "day": stop.day.isoformat(), "window": [stop.window_start, stop.window_end], "is_exact": stop.is_exact,
        "arrive": arrive, "state": stop.state, "state_words": step_words(stop.state, facts.is_pickup), "revision": stop.revision, "number": order.number,
        "title": order.title, "guests": order.guests, "customer": customer.name if customer else "", "phone": customer.phone if customer else "",
        "address": order.address, "place": facts.zone.name if facts.zone else "", "notes": place_notes(order.place), "ground": order.ground,
        "set_up_furniture": facts.document.answers.options.set_up_furniture, "volume": round(facts.load.volume), "weight": round(facts.load.weight),
        "document": facts.document.stored(), "checked": stop.checked, "signed_by": stop.signed_by,
        "items": [
            {"code": code, "name": catalog.names[code], "count": count, "packs": packs_of(code, count), "words": pack_words(code, count)}
            for code, count in ordered
        ],
        "photos": [{"id": photo.file_id, "purpose": photo.purpose, "key": str(photo.key)} for photo in photos],
    }  # fmt: skip


# ---------------------------------------------------------------- reports


@dataclass(frozen=True, slots=True)
class Report:
    """One thing that happened on the road, with the number the phone gave it."""

    key: UUID
    stop_id: int
    kind: str
    at: datetime
    revision: int = 0
    data: dict[str, Any] = field(default_factory=dict)


def take_reports(company: CompanyFacts, actor: Actor, reports: Iterable[Report]) -> list[dict[str, Any]]:
    """Every report has its own transaction. If one cannot be used, the others still count."""
    return [_take(company, actor, report) for report in reports]


def _take(company: CompanyFacts, actor: Actor, report: Report) -> dict[str, Any]:
    try:
        with work_in(company, actor) as ctx:
            return take_report(ctx, report)
    except AppError as refused:
        return {"key": str(report.key), "outcome": REFUSED, "message": refused.message, "state": None, "revision": None}


def take_report(ctx: Context, report: Report) -> dict[str, Any]:
    known = my_stop(ctx, report.stop_id)
    if known is None:
        raise not_found("stop")
    order = lock_order(ctx, known.order_id)
    stop = ctx.db.scalars(select(Stop).where(Stop.id == known.id).with_for_update().execution_options(populate_existing=True)).one()
    is_old = report.kind in IMPORTANT and (0 < report.revision < stop.revision or stop.state == StopState.CANCELLED)
    outcome = CONFLICT if is_old else SAVED
    row = {
        "workspace_id": ctx.workspace_id, "key": report.key, "stop_id": stop.id, "member_id": ctx.actor.member_id, "kind": report.kind, "data": report.data,
        "happened_at": min(report.at, ctx.now), "received_at": ctx.now, "outcome": outcome,
    }  # fmt: skip
    written = ctx.db.scalar(insert(CrewAction).values(**row).on_conflict_do_nothing(constraint="uq_crew_action_key").returning(CrewAction.id))
    if written is None:
        return _answer(report, stop, KNOWN, "This has already arrived.")
    use_report(ctx, order, stop, report)
    if is_old:
        note_conflict(ctx, order, stop, report)
        return _answer(report, stop, CONFLICT, "Saved. The office has changed this stop in the meantime and will look at it.")
    return _answer(report, stop, SAVED, "")


def _answer(report: Report, stop: Stop, outcome: str, message: str) -> dict[str, Any]:
    return {"key": str(report.key), "outcome": outcome, "message": message, "state": stop.state, "revision": stop.revision}


def may_report(ctx: Context, stop: Stop) -> bool:
    """The crew of the truck, and people who had the stop before the office moved it."""
    member_id = ctx.actor.member_id
    if member_id in stop.earlier_crew:
        return True
    return bool(ctx.db.scalar(select(TripCrew.id).where(TripCrew.trip_id == stop.trip_id, TripCrew.member_id == member_id)))


def my_stop(ctx: Context, stop_id: int) -> Stop | None:
    stop = ctx.db.get(Stop, (ctx.workspace_id, stop_id))
    return stop if stop and may_report(ctx, stop) else None


def may_see_file(ctx: Context, file_id: int) -> bool:
    """A photo of one of the own stops."""
    photo = ctx.db.scalar(select(Photo).where(Photo.file_id == file_id))
    return bool(photo and photo.stop_id and my_stop(ctx, photo.stop_id))


def use_report(ctx: Context, order: Order, stop: Stop, report: Report) -> None:
    data = report.data
    if report.kind == "problem":
        add_point(ctx, order, stop, str(data.get("kind") or "problem"), str(data.get("text") or "Something is wrong. No details."))
        return
    if report.kind in ("check", "count"):
        _keep_numbers(stop, report)
        return
    before = stop.state
    stop.state = StopState(furthest(stop.state, STEP_OF[report.kind]))
    if report.kind == "sign":
        stop.signed_by, stop.signature = str(data.get("name", ""))[:120], data.get("lines", [])
    if report.kind == "nobody":
        add_point(ctx, order, stop, "nobody", f"Nobody was there at the {_what(stop)}. {data.get('text', '')}".strip())
    if stop.state == before:
        return
    ctx.record("order", order.id, _what(stop), step_words(before, stop.kind == StopKind.PICKUP), step_words(stop.state, stop.kind == StopKind.PICKUP))
    if stop.state == StopState.ON_THE_WAY:
        _tell_customer(ctx, order, stop)
    if stop.state == StopState.DONE:
        stop.done_at = min(report.at, ctx.now)
        _finish(ctx, order, stop)


def _keep_numbers(stop: Stop, report: Report) -> None:
    """Counters of the load list and of the pickup. The newest number of an item counts, whatever arrives first."""
    checked, moment = dict(stop.checked), report.at.isoformat()
    part = dict(checked.get(report.kind, {}))
    for code, value in report.data.get("items", {}).items():
        if part.get(code, {}).get("at", "") <= moment:
            part[str(code)[:40]] = {"value": value, "at": moment}
    checked[report.kind] = part
    stop.checked = checked


def _what(stop: Stop) -> str:
    return "delivery" if stop.kind == StopKind.DELIVERY else "pickup"


def _tell_customer(ctx: Context, order: Order, stop: Stop) -> None:
    customer = customer_of(ctx, order)
    if customer and stop.day == ctx.today:
        write(ctx, "on_the_way", letters.on_the_way(order, stop), customer.name, customer.email, order)


def _finish(ctx: Context, order: Order, stop: Stop) -> None:
    """The order follows its stops. If the report of the delivery is still on its way, the pickup brings the order there too."""
    goals = [OrderState.DELIVERED] if stop.kind == StopKind.DELIVERY else [OrderState.DELIVERED, OrderState.PICKED_UP]
    for goal in goals:
        if may_become(order.state, goal):
            set_state(ctx, order, goal)


def add_point(ctx: Context, order: Order | None, stop: Stop | None, kind: str, text: str) -> None:
    point = OpenPoint(
        workspace_id=ctx.workspace_id, order_id=order.id if order else None, stop_id=stop.id if stop else None, kind=kind, text=text[:1000], created_at=ctx.now
    )
    ctx.db.add(point)
    ctx.db.flush()


def note_conflict(ctx: Context, order: Order, stop: Stop, report: Report) -> None:
    """Finished work is never thrown away. One open point per stop asks a person to compare."""
    known = select(OpenPoint.id).where(OpenPoint.stop_id == stop.id, OpenPoint.kind == "changed_meanwhile", OpenPoint.solved_at.is_(None))
    if ctx.db.scalar(known):
        return
    if stop.state == StopState.CANCELLED:
        text = f"{ctx.actor.name} has worked at the {_what(stop)} on {day_text(stop.day)}, but the office had cancelled it. The phone had no signal."
    else:
        text = f"{ctx.actor.name} has finished the {_what(stop)} with an older list. The office had changed it in the meantime. Please compare."
    add_point(ctx, order, stop, "changed_meanwhile", text)


# ---------------------------------------------------------------- photos

PURPOSES = ("setup", "problem", "nobody", "damage", "return")


def save_photo(ctx: Context, key: UUID, stop_id: int, purpose: str, data: bytes, caption: str = "") -> Photo:
    """The number of the phone makes a second sending harmless. A photo of the finished place may be seen by the customer."""
    known = ctx.db.scalar(select(Photo).where(Photo.key == key))
    if known:
        return known
    stop = my_stop(ctx, stop_id)
    if stop is None:
        raise not_found("stop")
    return add_photo(ctx, key, stop.order_id, stop.id, purpose, data, caption)


def add_photo(ctx: Context, key: UUID, order_id: int, stop_id: int | None, purpose: str, data: bytes, caption: str = "") -> Photo:
    if purpose not in PURPOSES:
        raise AppError(422, "wrong_purpose", "We do not know what this photo is for.")
    file = store(ctx, clean_picture(data), f"{purpose}.webp", "image/webp", "customer" if purpose == "setup" else "office", order_id)
    row = {
        "workspace_id": ctx.workspace_id, "key": key, "order_id": order_id, "stop_id": stop_id, "file_id": file.id, "purpose": purpose,
        "caption": caption[:200], "created_at": ctx.now,
    }  # fmt: skip
    new_id = ctx.db.scalar(insert(Photo).values(**row).on_conflict_do_nothing().returning(Photo.id))
    if new_id is None:
        # The same photo came through two lines at the same moment. The first one counts, and the second file is not kept.
        ctx.db.delete(file)
        ctx.db.flush()
        return ctx.db.scalars(select(Photo).where(Photo.key == key)).one()
    return ctx.db.get_one(Photo, (ctx.workspace_id, new_id))
