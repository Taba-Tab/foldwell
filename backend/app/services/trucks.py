"""The truck board: which stop is on which truck, who drives, and what the day looks like."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlalchemy import delete, select

from app.core.clock import day_text
from app.core.errors import AppError, not_found
from app.domain.crew import step_words
from app.domain.orders import STATE_WORDS
from app.domain.planning.pieces import bill
from app.domain.trucks import DayPlan, Heavy, Load, TruckSize, Visit, load_of, plan_day, size_warnings, work_of
from app.models import Customer, Member, MemberRole, Order, OrderVersion, Stop, StopKind, StopState, Trip, TripCrew, Truck, Zone
from app.schemas.plans import PlanDocument
from app.services.catalog import WAREHOUSE, driving_times, load_catalog
from app.services.context import Context
from app.services.orders import Contact, contact_of

FIXED = (StopState.ON_THE_WAY, StopState.ARRIVED, StopState.WORK_DONE, StopState.DONE)


def heavy_items(ctx: Context) -> dict[str, Heavy]:
    return {
        code: Heavy(float(item.volume_cuft), float(item.weight_lb), float(item.setup_minutes), item.setup_included)
        for code, item in load_catalog(ctx).items.items()
    }


@dataclass(frozen=True, slots=True)
class StopFacts:
    """A stop with everything that the board and the crew need."""

    stop: Stop
    order: Order
    customer: Contact | None
    zone: Zone | None
    document: PlanDocument
    counts: dict[str, int]
    load: Load
    work: float

    @property
    def place(self) -> str:
        return self.zone.code if self.zone else WAREHOUSE

    @property
    def is_pickup(self) -> bool:
        return self.stop.kind == StopKind.PICKUP

    def visit(self) -> Visit:
        window = (self.stop.window_start, self.stop.window_end)
        return Visit(self.stop.id, self.order.title, self.place, self.is_pickup, window, self.work, self.load)


def stop_facts(ctx: Context, stops: Iterable[Stop]) -> list[StopFacts]:
    """Reads all orders, plans and customers of these stops with a few queries."""
    stops = list(stops)
    orders = {order.id: order for order in ctx.db.scalars(select(Order).where(Order.id.in_({stop.order_id for stop in stops})))}
    versions = {
        version.order_id: version
        for version in ctx.db.scalars(
            select(OrderVersion).join(Order, (Order.id == OrderVersion.order_id) & (Order.version == OrderVersion.number)).where(Order.id.in_(orders))
        )
    }
    customers = {row.id: row for row in ctx.db.scalars(select(Customer).where(Customer.id.in_({order.customer_id for order in orders.values()})))}
    zones = {zone.id: zone for zone in ctx.db.scalars(select(Zone))}
    items, found = heavy_items(ctx), []
    for stop in stops:
        order = orders[stop.order_id]
        document = PlanDocument.model_validate(versions[order.id].document)
        counts = {code: count for code, count in bill(document.drawing()).items() if code in items}
        furniture = document.answers.options.set_up_furniture
        found.append(
            StopFacts(
                stop, order, contact_of(order, customers.get(order.customer_id or 0)), zones.get(order.zone_id or 0), document, counts, load_of(counts, items),
                work_of(counts, items, furniture, stop.kind == StopKind.PICKUP),
            )
        )  # fmt: skip
    return found


# ---------------------------------------------------------------- one trip


def trip_plan(ctx: Context, truck: Truck, trip: Trip, stops: list[StopFacts], crew: int) -> DayPlan:
    ways, terms = driving_times(ctx), ctx.terms.trucks

    def drive(start: str, goal: str) -> int:
        return 12 if start == goal else ways.get((start, goal), 45)

    size = TruckSize(truck.name, truck.volume_cuft, truck.weight_lb)
    return plan_day([facts.visit() for facts in stops], size, trip.start_minute, crew or terms.usual_crew, drive, terms.minutes_per_stop, terms.work_minutes)


def crew_of(ctx: Context, trip_ids: Iterable[int]) -> dict[int, list[Member]]:
    rows = select(TripCrew.trip_id, Member).join(Member, Member.id == TripCrew.member_id).where(TripCrew.trip_id.in_(set(trip_ids))).order_by(Member.id)
    found: dict[int, list[Member]] = {}
    for trip_id, member in ctx.db.execute(rows):
        found.setdefault(trip_id, []).append(member)
    return found


def card(facts: StopFacts, plan: DayPlan | None = None) -> dict[str, Any]:
    """One stop on the board."""
    stop, order = facts.stop, facts.order
    arrival = next((arrival for arrival in plan.arrivals if arrival.id == stop.id), None) if plan else None
    return {
        "id": stop.id, "order_id": order.id, "number": order.number, "title": order.title, "kind": stop.kind, "day": stop.day.isoformat(),
        "window": [stop.window_start, stop.window_end], "is_exact": stop.is_exact, "place": facts.zone.name if facts.zone else "Unknown place",
        "customer": facts.customer.name if facts.customer else "", "guests": order.guests, "state": stop.state,
        "state_words": step_words(stop.state, facts.is_pickup), "order_state": STATE_WORDS[order.state], "volume": round(facts.load.volume),
        "weight": round(facts.load.weight), "pieces": facts.load.pieces, "trip_id": stop.trip_id, "position": stop.position,
        "late_pickup": stop.kind == StopKind.PICKUP and stop.window_start >= 1200, "can_move": stop.state not in FIXED,
        "arrive": arrival.start if arrival else None, "leave": arrival.leave if arrival else None, "is_late": bool(arrival and arrival.is_late),
    }  # fmt: skip


def board(ctx: Context, first: date, days: int = 7) -> dict[str, Any]:
    """The whole week: trips with their stops, and the stops that are not on a truck yet."""
    last = first + timedelta(days=days - 1)
    driven = select(Trip.truck_id).where(Trip.day.between(first, last))
    trucks = list(ctx.db.scalars(select(Truck).where(Truck.is_active | Truck.id.in_(driven)).order_by(Truck.position, Truck.id)))
    stops = ctx.db.scalars(
        select(Stop).where(Stop.day.between(first, last), Stop.state != StopState.CANCELLED).order_by(Stop.day, Stop.position, Stop.window_start, Stop.id)
    )
    facts = stop_facts(ctx, stops)
    trips = {(trip.truck_id, trip.day): trip for trip in ctx.db.scalars(select(Trip).where(Trip.day.between(first, last)))}
    crews = crew_of(ctx, [trip.id for trip in trips.values()])
    out = []
    for truck in trucks:
        for day in (first + timedelta(days=i) for i in range(days)):
            trip = trips.get((truck.id, day))
            mine = [fact for fact in facts if trip and fact.stop.trip_id == trip.id]
            if trip is None or not (mine or crews.get(trip.id)):
                continue
            out.append(trip_out(ctx, truck, trip, mine, crews.get(trip.id, [])))
    return {
        "first": first.isoformat(), "days": [(first + timedelta(days=i)).isoformat() for i in range(days)], "today": ctx.today.isoformat(),
        "trucks": [{"id": truck.id, "name": truck.name, "volume": truck.volume_cuft, "weight": truck.weight_lb} for truck in trucks],
        "trips": out,
        "waiting": [card(fact) for fact in facts if fact.stop.trip_id is None],
        "people": [{"id": member.id, "name": member.name} for member in crew_members(ctx)],
    }  # fmt: skip


def trip_out(ctx: Context, truck: Truck, trip: Trip, stops: list[StopFacts], crew: list[Member]) -> dict[str, Any]:
    plan = trip_plan(ctx, truck, trip, stops, len(crew))
    warnings = [{"code": warning.code, "text": warning.text, "stop_id": warning.stop_id} for warning in plan.warnings]
    if stops and not crew:
        warnings.append({"code": "nobody", "text": "Nobody is on this truck yet.", "stop_id": None})
    return {
        "id": trip.id, "truck_id": truck.id, "day": trip.day.isoformat(), "start": trip.start_minute, "leaves_at": plan.leaves_at,
        "ends_at": plan.ends_at, "work": plan.work, "volume": round(plan.most.volume), "weight": round(plan.most.weight),
        "stops": [card(fact, plan) for fact in stops],
        "crew": [{"id": member.id, "name": member.name} for member in crew], "warnings": warnings,
    }  # fmt: skip


def crew_members(ctx: Context) -> list[Member]:
    return list(ctx.db.scalars(select(Member).where(Member.role == MemberRole.CREW, Member.is_active).order_by(Member.id)))


# ---------------------------------------------------------------- moving stops


def get_trip(ctx: Context, truck_id: int, day: date) -> Trip:
    """The trip of a truck on a day. It is created when the first stop lands on it."""
    truck = ctx.db.scalar(select(Truck).where(Truck.id == truck_id, Truck.is_active).with_for_update())
    if truck is None:
        raise not_found("truck")
    trip = ctx.db.scalar(select(Trip).where(Trip.truck_id == truck_id, Trip.day == day))
    if trip is None:
        trip = Trip(workspace_id=ctx.workspace_id, truck_id=truck_id, day=day, start_minute=ctx.terms.trucks.start_minute)
        ctx.db.add(trip)
        ctx.db.flush()
    return trip


def put_stop(ctx: Context, stop_id: int, truck_id: int | None, day: date | None = None, position: int | None = None) -> Stop:
    """Puts a stop on a truck, or takes it off again. The day belongs to the agreement with the customer, so it does not move here."""
    # Every change of the board waits for the first truck. So two people cannot mix up the order of the stops.
    ctx.db.scalars(select(Truck.id).order_by(Truck.id).with_for_update()).all()
    stop = ctx.db.scalar(select(Stop).where(Stop.id == stop_id).with_for_update())
    if stop is None or stop.state == StopState.CANCELLED:
        raise not_found("stop")
    if stop.state in FIXED:
        raise AppError(409, "on_the_road", "The crew is already on its way with this stop. Call them if it has to change.")
    if day is not None and day != stop.day:
        what = "delivery" if stop.kind == StopKind.DELIVERY else "pickup"
        raise AppError(422, "other_day", f"The {what} is agreed for {day_text(stop.day)}. To move it, change the days of the order.")
    old, goal = _truck_name(ctx, stop.trip_id), get_trip(ctx, truck_id, stop.day) if truck_id else None
    if stop.trip_id and (goal is None or goal.id != stop.trip_id):
        _remember_crew(ctx, stop.trip_id, [stop])
    if goal is None:
        stop.trip_id, stop.position = None, 0
    else:
        trip = goal
        others = [other for other in _stops_of_trip(ctx, trip.id) if other.id != stop.id]
        place = len(others) if position is None else max(0, min(position, len(others)))
        others.insert(place, stop)
        stop.trip_id = trip.id
        for number, other in enumerate(others):
            other.position = number
    stop.revision += 1
    ctx.db.flush()
    new = _truck_name(ctx, stop.trip_id)
    if old != new:
        kind = "delivery" if stop.kind == StopKind.DELIVERY else "pickup"
        ctx.record("order", stop.order_id, f"truck of the {kind}", old, new)
    return stop


def _remember_crew(ctx: Context, trip_id: int, stops: Iterable[Stop]) -> None:
    """Before people lose a stop. If they have finished it without a signal, their report is still welcome."""
    before = [member.id for member in crew_of(ctx, [trip_id]).get(trip_id, [])]
    for stop in stops:
        stop.earlier_crew = sorted({*stop.earlier_crew, *before})


def _stops_of_trip(ctx: Context, trip_id: int) -> list[Stop]:
    return list(ctx.db.scalars(select(Stop).where(Stop.trip_id == trip_id, Stop.state != StopState.CANCELLED).order_by(Stop.position, Stop.id)))


def _truck_name(ctx: Context, trip_id: int | None) -> str:
    if trip_id is None:
        return "No truck"
    return ctx.db.scalars(select(Truck.name).join(Trip, Trip.truck_id == Truck.id).where(Trip.id == trip_id)).one()


def set_trip(ctx: Context, truck_id: int, day: date, member_ids: list[int] | None, start_minute: int | None) -> Trip:
    """Who is on the truck, and when it leaves."""
    trip = get_trip(ctx, truck_id, day)
    if start_minute is not None:
        if not 180 <= start_minute <= 1380:
            raise AppError(422, "wrong_time", "Please choose a time between 3 am and 11 pm.", {"start": "Between 3 am and 11 pm."})
        trip.start_minute = start_minute
    if member_ids is not None:
        known = {member.id for member in crew_members(ctx)}
        if not set(member_ids) <= known:
            raise not_found("person")
        _remember_crew(ctx, trip.id, _stops_of_trip(ctx, trip.id))
        ctx.db.execute(delete(TripCrew).where(TripCrew.trip_id == trip.id))
        ctx.db.add_all(TripCrew(workspace_id=ctx.workspace_id, trip_id=trip.id, member_id=member_id) for member_id in sorted(set(member_ids)))
    ctx.db.flush()
    return trip


def take_off_trucks(ctx: Context, member_id: int) -> int:
    """Somebody leaves the company. A truck that is already on its way keeps its people, all later days need somebody else."""
    ctx.db.flush()
    trips = ctx.db.scalars(select(Trip).join(TripCrew, TripCrew.trip_id == Trip.id).where(TripCrew.member_id == member_id, Trip.day >= ctx.today)).all()
    ahead = []
    for trip in trips:
        stops = _stops_of_trip(ctx, trip.id)
        if not any(stop.state in FIXED for stop in stops):
            _remember_crew(ctx, trip.id, stops)
            ahead.append(trip.id)
    ctx.db.execute(delete(TripCrew).where(TripCrew.trip_id.in_(ahead), TripCrew.member_id == member_id))
    return len(ahead)


# ---------------------------------------------------------------- a proposal for one stop


def fits(ctx: Context, stop: Stop) -> list[dict[str, Any]]:
    """For the buttons "Put it on a truck": what would each truck say to this stop?"""
    facts = stop_facts(ctx, [stop])[0]
    found = []
    for truck in ctx.db.scalars(select(Truck).where(Truck.is_active).order_by(Truck.position, Truck.id)):
        trip = ctx.db.scalar(select(Trip).where(Trip.truck_id == truck.id, Trip.day == stop.day))
        others = [other for other in _stops_of_trip(ctx, trip.id) if other.id != stop.id] if trip else []
        stops = sorted([*stop_facts(ctx, others), facts], key=lambda fact: (fact.stop.window_start, fact.stop.id))
        day = trip or Trip(truck_id=truck.id, day=stop.day, start_minute=ctx.terms.trucks.start_minute)
        crew = len(crew_of(ctx, [trip.id]).get(trip.id, [])) if trip else 0
        plan = trip_plan(ctx, truck, day, stops, crew)
        found.append(
            {
                "truck_id": truck.id, "name": truck.name, "stops": len(others), "position": stops.index(facts),
                "warnings": [warning.text for warning in plan.warnings],
            }
        )  # fmt: skip
    return found


def sizes_too_small(facts: StopFacts, trucks: Iterable[Truck]) -> bool:
    """No truck of ours can carry this order in one go."""
    return all(size_warnings(facts.load, TruckSize(truck.name, truck.volume_cuft, truck.weight_lb)) for truck in trucks)


def place_notes(place: Mapping[str, Any]) -> list[str]:
    """The answers of the customer about the place, in short sentences for the crew."""
    names = {"gate": "Gate: ", "steps": "Steps: ", "slope": "Slope: ", "power": "Power: ", "parking": "Parking: ", "note": ""}
    return [name + str(place[key]).strip() for key, name in names.items() if str(place.get(key) or "").strip()]
