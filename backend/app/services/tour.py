"""The two-minute tour: one order in five steps, through the eyes of five people.

Every step can be done by hand. When somebody jumps ahead, the steps before are done by the same services that customers,
the office and the crew use. Only the clicks are saved, nothing is prepared.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select

from app.adapters.payments import get_provider
from app.adapters.payments.simulator import Button, press
from app.core.clock import DAYS, at_local, day_text, utc_now
from app.core.errors import AppError, not_found
from app.domain.scribble import scribble
from app.models import Member, MemberRole, Order, OrderState, Payment, PaymentState, Stop, StopKind, StopState, Trip, TripCrew, Truck
from app.schemas.plans import Answers
from app.services.booking import book_plan, example_details, save_details
from app.services.context import Actor, CompanyFacts, Context, moment_of, work_in
from app.services.contracts import contract_of, sign
from app.services.holds import release_expired
from app.services.orders import NotFree, customer_of, order_by_code
from app.services.payments import check_payment, start_payment
from app.services.plans import draw_event, save_plan
from app.services.sessions import Browser, remember_booking, set_tour
from app.services.stand_in import drive
from app.services.stops import stops_of
from app.services.trucks import crew_members, crew_of, fits, put_stop, set_trip
from app.services.upkeep import look_after
from app.services.workspaces import move_clock

VISITOR, CUSTOMER = Actor("Visitor"), Actor("Customer")
# The tour takes an order that is delivered so soon. For a later event it makes a second order, because the clock should
# not jump over half a year.
NEAR = timedelta(days=2)
MORNING = 420  # 7 am
BOOKED = (OrderState.BOOKED, OrderState.DELIVERED, OrderState.PICKED_UP, OrderState.CLOSED)


@dataclass(frozen=True, slots=True)
class Step:
    name: str
    who: str
    # For the page /tour: what happens, and the button that opens this step
    story: str
    open: str
    # For the strip: what to do, what it says afterwards, and the button that leads to the next step
    task: str
    done: str
    button: str


STEPS = (
    Step(
        "Draw", "Visitor", "A party for 80 becomes one for 120. The tent grows, and price and stock follow the drawing.", "Draw the event",
        "Change 80 guests to 120 and watch the tent grow.", "Tent, price and stock have followed the drawing.", "Next: book it",
    ),
    Step(
        "Book", "Customer", "Contract, signature and a test payment. From this moment on the pieces are taken.", "Open the booking",
        "Fill in the example, sign, and pay on the test page. No money moves.", "{number} is booked and paid, and its pieces are taken.", "Next: the office",
    ),
    Step(
        "Truck", "Office", "The order is on the list of today, because it needs a truck. Two clicks, and it has one.", "Open the office",
        "{number} needs a truck. Find it in the list and put it on one.", "{number} is on {truck} for {day}.", "Next: the crew",
    ),
    Step(
        "Deliver", "Crew", "The signal is gone, and the work goes on. Later the office gets every report exactly once.", "Open the crew’s phone",
        "{weekday} morning. Signal off, deliver {number}, signal on again.",
        "The office has every report of the delivery, each one once.", "Next: back to the office",
    ),
    Step(
        "Look back", "Office", "The photo, the signature and every payment of the same order, on one page.", "Open the order",
        "Photo and signature are here, payments under “Money”. All from one drawing.", "", "Last: try to break it",
    ),
)  # fmt: skip
SECOND_ORDER = "Your own event is on {own_day}. For the tour there is also {number}, for {day}. Put that one on a truck."


@dataclass(frozen=True, slots=True)
class Found:
    """What the own copy knows about the orders of this browser."""

    newest: Order | None = None
    # The order that goes through the whole tour, with its delivery
    order: Order | None = None
    stop: Stop | None = None
    truck: str = ""

    @property
    def finished(self) -> int:
        """The last step whose work is done."""
        if self.order and self.stop and self.order.state in BOOKED and self.stop.trip_id:
            return 4 if self.stop.state == StopState.DONE else 3
        if self.newest:
            return 1 if self.newest.state == OrderState.HELD else 2
        return 0


def first_event(ctx: Context) -> Answers:
    """The event at the start of the tour. It is close, so that truck and crew can follow without a long jump of the clock."""
    return Answers(guests=80, event_date=ctx.today + NEAR)


def look(ctx: Context, codes: Sequence[str]) -> Found:
    if not codes:
        return Found()
    mine = select(Order).where(Order.code.in_(codes), Order.state.in_([OrderState.HELD, *BOOKED])).order_by(Order.id.desc())
    orders = list(ctx.db.scalars(mine))
    order = next((order for order in orders if order.delivery_day - ctx.today <= NEAR), None)
    stop = stops_of(ctx, order.id).get(StopKind.DELIVERY) if order else None
    on = select(Truck.name).join(Trip, Trip.truck_id == Truck.id).where(Trip.id == stop.trip_id) if stop else None
    return Found(orders[0] if orders else None, order, stop, (ctx.db.scalar(on) if on is not None else None) or "")


def strip(ctx: Context, browser: Browser, path: str = "") -> dict[str, Any] | None:
    """What the yellow strip below the bar shows, or None when nobody is on the tour."""
    if browser.session is None or not browser.tour or ctx.workspace_id != browser.company.id:
        return None
    if browser.tour == 1 and path.startswith("/booking/"):
        # "Book this plan" on the page itself leads to step 2 as well.
        set_tour(ctx.db, browser.session, 2)
    number, step, found = browser.tour, STEPS[browser.tour - 1], look(ctx, browser.bookings)
    order, own_day = found.order or found.newest, later_event(ctx, browser.bookings, found)
    words = {
        "number": f"F-{order.number}" if order else "Your order", "truck": found.truck, "weekday": DAYS[ctx.today.weekday()],
        "day": when(order.delivery_day, ctx.today) if order else "", "own_day": day_text(own_day) if own_day else "",
    }  # fmt: skip
    return {
        "step": number,
        "steps": [{"name": one.name, "is_done": i <= found.finished} for i, one in enumerate(STEPS, 1)],
        "task": (SECOND_ORDER if own_day and number == 3 else step.task).format(**words),
        "done": step.done.format(**words),
        # Step 1 is a change on the page. Only the browser knows when it has happened. The last step has nothing left to do.
        "is_done": 1 < number <= found.finished or not step.done,
        "button": step.button,
    }


def later_event(ctx: Context, codes: Sequence[str], found: Found) -> date | None:
    """The day of the own event, when the tour goes on with a second order."""
    if found.order is None:
        return None
    own = select(Order.event_date).where(Order.code.in_(codes), Order.state.in_(BOOKED), Order.delivery_day > found.order.delivery_day)
    return ctx.db.scalar(own.order_by(Order.id.desc()).limit(1))


def when(day: date, today: date) -> str:
    return {0: "today", 1: "tomorrow"}.get((day - today).days, DAYS[day.weekday()])


# ---------------------------------------------------------------- opening a step


@dataclass(frozen=True, slots=True)
class Goal:
    """The page that a step opens, and as whom."""

    path: str
    member_id: int | None = None
    customer_id: int | None = None


def open_step(browser: Browser, step: int) -> Goal:
    """Everything before this step becomes true. Work that the visitor has done already stays as it is."""
    company = browser.company
    if step == 1:
        return Goal("/")
    release_expired(company)
    with work_in(company) as ctx:
        found = look(ctx, browser.bookings)
    if step == 2:
        code = found.newest.code if found.newest else book_example(browser)
        return Goal(f"/booking/{code}", customer_id=found.newest.customer_id if found.newest else None)
    code = found.order.code if found.order else book_example(browser)
    finish_booking(company, code)
    clerk = office_member(company)
    if step == 3:
        # When it is on a truck already, the board shows it. Otherwise the list of today asks for one.
        return Goal(f"/office/trucks?day={found.stop.day}" if found.stop and found.stop.trip_id else "/office", clerk.member_id)
    stop = load_truck(company, clerk, code)
    company = move_to_morning(company, stop.day)
    if step == 4:
        return Goal(f"/crew/stops/{stop.id}", driver_of(company, stop))
    deliver(company, stop)
    return Goal(f"/office/orders/{stop.order_id}#road", clerk.member_id)


def book_example(browser: Browser) -> str:
    """The event of step 1 after the change. If the visitor has taken the last big tent, a smaller party will do."""
    company, refused = browser.company, None
    for guests in (120, 80, 60, 40, 20):
        with work_in(company, VISITOR) as ctx:
            plan = save_plan(ctx, draw_event(ctx, first_event(ctx).model_copy(update={"guests": guests})), "").code
        try:
            code = book_plan(company, VISITOR, plan)
        except NotFree as error:
            refused = error
            continue
        if browser.session:
            remember_booking(browser.session, code)
        return code
    raise refused or not_found("plan")


def finish_booking(company: CompanyFacts, code: str) -> None:
    """Details, signature and payment, as far as they are missing."""
    with work_in(company, CUSTOMER) as ctx:
        order = order_by_code(ctx, code, lock=True)
        if order.state != OrderState.HELD:
            return
        if get_provider().name != "simulator":
            raise AppError(409, "pay_first", "Please finish step 2 first, with a test card on the payment page. Nobody else can do that for you.")
        if order.customer_id is None:
            save_details(ctx, order, example_details(ctx, order))
        customer = customer_of(ctx, order)
        if contract_of(ctx, order) is None and customer:
            sign(ctx, order, customer.name, scribble(customer.name))
    reference = start_payment(company, CUSTOMER, code).rsplit("/", 1)[1]
    with work_in(company) as ctx:
        payment_id = ctx.db.scalars(select(Payment.id).where(Payment.order_id == order.id, Payment.state == PaymentState.OPEN)).one()
    press(reference, Button.PAY)
    check_payment(company, payment_id)


def office_member(company: CompanyFacts) -> Actor:
    with work_in(company) as ctx:
        member = ctx.db.scalars(select(Member).where(Member.role == MemberRole.OFFICE, Member.is_active).order_by(Member.id)).first()
        if member is None:
            raise not_found("person")
        return Actor(member.name, member.id, member.role)


def load_truck(company: CompanyFacts, clerk: Actor, code: str) -> Stop:
    with work_in(company, clerk) as ctx:
        stop = stops_of(ctx, order_by_code(ctx, code).id)[StopKind.DELIVERY]
        put_on_a_truck(ctx, stop)
        return stop


def put_on_a_truck(ctx: Context, stop: Stop) -> None:
    """The truck with the fewest warnings, preferably one that drives anyway. And two people, if nobody is on it."""
    if stop.trip_id is None:
        way = min(fits(ctx, stop), key=lambda way: (len(way["warnings"]), not way["stops"]))
        put_stop(ctx, stop.id, way["truck_id"], position=way["position"])
    trip = ctx.db.get_one(Trip, (ctx.workspace_id, stop.trip_id))
    if not crew_of(ctx, [trip.id]):
        busy = set(ctx.db.scalars(select(TripCrew.member_id).join(Trip, Trip.id == TripCrew.trip_id).where(Trip.day == trip.day)))
        people = sorted(crew_members(ctx), key=lambda member: (member.id in busy, member.id))
        set_trip(ctx, trip.truck_id, trip.day, [member.id for member in people[:2]], None)


def driver_of(company: CompanyFacts, stop: Stop) -> int:
    with work_in(company) as ctx:
        return ctx.db.scalars(select(TripCrew.member_id).where(TripCrew.trip_id == stop.trip_id).order_by(TripCrew.member_id)).first() or 0


def move_to_morning(company: CompanyFacts, day: date) -> CompanyFacts:
    """The clock of the own copy jumps to the day of the delivery. What the trucks have to do until then is done, as on any day."""
    goal = at_local(day, MORNING)
    if moment_of(company) >= goal:
        return company
    with work_in(company) as ctx:
        for passed in (ctx.today + timedelta(days=i) for i in range((day - ctx.today).days)):
            waiting = select(Stop).where(Stop.day == passed, Stop.trip_id.is_(None), Stop.state == StopState.PLANNED).order_by(Stop.id)
            for stop in ctx.db.scalars(waiting).all():
                put_on_a_truck(ctx, stop)
            drive(ctx, passed)
    company = move_clock(company, int((goal - utc_now()).total_seconds()))
    look_after(company)
    return company


def deliver(company: CompanyFacts, stop: Stop) -> None:
    """The crew does its work, and the clock moves to the moment after it."""
    with work_in(company) as ctx:
        drive(ctx, stop.day, until=stop)
        done_at = ctx.db.get_one(Stop, (ctx.workspace_id, stop.id), populate_existing=True).done_at
    if done_at and moment_of(company) < done_at:
        move_clock(company, int((done_at + timedelta(minutes=5) - utc_now()).total_seconds()))
