"""The people of a run and their events. They go the way of every customer: through the pages of the app, as far as they need to."""

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from uuid import uuid4

from sqlalchemy import select

from app.adapters.payments.simulator import pay_silently, signed
from app.core.clock import at_local, first_saturday, utc_now
from app.core.errors import not_found
from app.domain.planning.rules import EventKind
from app.models import Payment, PaymentState, Stop, StopKind
from app.schemas.plans import Answers, PlanDocument
from app.services.context import Actor, Context, work_in
from app.services.orders import order_by_code
from app.services.plans import draw_event, look_at
from app.services.proof.stage import Answer, Person, Stage
from app.services.stand_in import scribble
from app.services.stops import stops_of
from app.services.tour import put_on_a_truck
from app.services.trucks import crew_of
from app.services.workspaces import move_clock

FIRST, SECOND = "Paloma Quintero", "Ravi Menon"
SIMULATOR = "/payments/messages/simulator"


@dataclass(slots=True)
class Event:
    """An event with a signed contract and an open payment page."""

    person: Person
    document: PlanDocument
    code: str
    order_id: int
    total: Decimal
    due: Decimal
    payment_id: int = 0
    reference: str = ""
    held_until: str = ""
    # The two messages that the payment provider has written about the payment, not sent yet
    expired: bytes = b""
    paid: bytes = b""


def free_event(ctx: Context, guests: int, kind: EventKind) -> PlanDocument:
    """An event in about six months, on the first Saturday when everything for it is free."""
    for week in range(40):
        day = first_saturday(ctx.today) + timedelta(weeks=week)
        document = draw_event(ctx, Answers(kind=kind, guests=guests, event_date=day))
        if look_at(ctx, document, ways=False).availability.free:
            return document
    raise not_found("free Saturday")


def book_event(stage: Stage, name: str, document: PlanDocument) -> Event:
    """Saves the plan, books it, fills in the details, signs, and opens the payment page. Nothing is paid."""
    person = stage.person(name)
    plan = person.post("/plans", {"document": document.stored(), "name": ""})
    booked = person.post("/bookings", {"plan": plan["code"]})
    total, due = Decimal(booked["plan"]["total"]), Decimal(booked["due"]["amount"])
    event = Event(person, document, booked["code"], booked["id"], total, due, held_until=booked["held_until"])
    email = f"{name.lower().replace(' ', '.')}@example.com"
    details = {"name": name, "email": email, "phone": "(619) 555-0117", "address": "1840 Kite Tail Lane, Encinitas", "ground": "grass"}
    person.post(f"/bookings/{event.code}/details", details)
    person.post(f"/bookings/{event.code}/sign", {"name": name, "signature": scribble(name), "accepted": True})
    event.reference = person.post(f"/bookings/{event.code}/pay")["url"].rsplit("/", 1)[1]
    with work_in(stage.company) as ctx:
        event.payment_id = ctx.db.scalars(select(Payment.id).where(Payment.order_id == event.order_id, Payment.state == PaymentState.OPEN)).one()
    return event


def small_event(stage: Stage, name: str) -> Event:
    """A birthday for 40 guests, ready to be paid."""
    with work_in(stage.company) as ctx:
        document = free_event(ctx, 40, EventKind.BACKYARD_BIRTHDAY)
    return book_event(stage, name, document)


def pay(event: Event) -> None:
    """The customer pays on the test payment page. The messages about it are written, but still under way."""
    event.expired, event.paid = pay_silently(event.reference)


def message(stage: Stage, who: str, body: bytes, signature: str = "") -> Any:
    return stage.outside(who, SIMULATOR, body, {"stripe-signature": signature or signed(body)})


def arrive(stage: Stage, who: str, body: bytes) -> Answer:
    """One message arrives, and its work is done before anything else happens."""
    answer = stage.together([message(stage, who, body)])[0]
    stage.finish_jobs()
    return answer


@dataclass(slots=True)
class Delivery:
    """A booked event on a truck, on the morning of its delivery."""

    event: Event
    stop: Stop
    crew: Person
    day: date
    actions: list[dict[str, Any]] = field(default_factory=list)


def on_the_road(stage: Stage, event: Event) -> Delivery:
    """Pays for the event, puts it on a truck and moves the clock of this copy to the day of the delivery."""
    pay(event)
    arrive(stage, "Payment", event.paid)
    with work_in(stage.company) as ctx:
        stop = stops_of(ctx, order_by_code(ctx, event.code).id)[StopKind.DELIVERY]
        put_on_a_truck(ctx, stop)
        driver = crew_of(ctx, [stop.trip_id or 0])[stop.trip_id or 0][0]
        crew = Actor(driver.name, driver.id, driver.role)
    stage.company = move_clock(stage.company, int((at_local(stop.day, 11 * 60) - utc_now()).total_seconds()))
    delivery = Delivery(event, stop, stage.person(crew.name, member_id=crew.member_id), stop.day)
    delivery.actions = what_the_phone_has_kept(delivery)
    return delivery


def what_the_phone_has_kept(delivery: Delivery) -> list[dict[str, Any]]:
    """The work of one morning without a signal, as the phone writes it down: every action with its own number."""
    times = {"loaded": 480, "leave": 495, "arrive": 530, "work_done": 640, "sign": 648}
    signature = {"name": delivery.event.person.name, "signature": scribble(delivery.event.person.name)}
    return [
        {"key": str(uuid4()), "stop_id": delivery.stop.id, "kind": kind, "at": at_local(delivery.day, minute).isoformat(), "revision": delivery.stop.revision}
        | (signature if kind == "sign" else {})
        for kind, minute in times.items()
    ]
