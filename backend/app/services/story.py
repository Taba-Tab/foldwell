"""Plays the story of the demo company through the same services that real customers, the office and the crew use.

Every step has its moment. The clock of the new company jumps from one moment to the next, from about eight months ago to
last midnight. So prices, stock, ledger, history and emails come out as if all of it had really happened.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from heapq import heappop, heappush
from itertools import count
from math import cos, pi, sin
from pathlib import Path
from random import Random
from typing import Any, ClassVar
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import func, select

from app.adapters.payments.simulator import Button, press
from app.core.clock import at_local, first_saturday, local, local_day, utc_now
from app.core.security import new_code
from app.data.messages import MESSAGES, Written
from app.data.people import PLANNER, Person
from app.data.places import PLACES
from app.data.story import AROUND_TODAY, FULL_SATURDAY, VENUES, Case, Turn
from app.data.usual import QUIET, all_cases, event_day
from app.domain.orders import balance_due_on
from app.domain.planning.pieces import walls_for
from app.domain.reading.evidence import check
from app.domain.reading.hide import Hidden
from app.domain.reading.reply import quote_words
from app.jobs.queue import run_all
from app.models import Customer, Member, Order, OrderState, Plan, StockDay, Stop, StopKind, StopState, Trip, Truck
from app.schemas.plans import Answers, Ground, PlanDocument
from app.services import office_orders as office
from app.services.booking import Details, book_plan, book_quote, cancel, save_details
from app.services.catalog import load_catalog
from app.services.context import SYSTEM, Actor, CompanyFacts, Context, work_in
from app.services.contracts import sign
from app.services.crew import Report, add_photo, take_report
from app.services.drafts import SAMPLE, draft_of, known, save_draft, shop_of, text_of
from app.services.inbox import close, get_inquiry, receive, send_reply
from app.services.ledger import money_of
from app.services.orders import NotFree, document_of, lock_order, order_by_code, version_of
from app.services.payments import start_payment
from app.services.plans import draw_event, new_guests
from app.services.portal import ask_for_change, open_change, write_message
from app.services.returns import (
    LATER,
    Counted,
    answer_damage,
    ask_customer,
    charge_damage,
    close_order,
    count_everything_back,
    damages_of,
    save_counts,
    sent_pieces,
)
from app.services.stock_changes import add_partner_pieces, send_to_repair, set_owned
from app.services.stops import stops_of
from app.services.trucks import crew_of, fits, put_stop, set_trip, stop_facts, trip_plan
from app.services.upkeep import look_after
from app.services.workspaces import move_clock

VISITOR, CUSTOMER = Actor("Visitor"), Actor("Customer")
PHOTOS = Path(__file__).parent.parent / "data" / "photos"
FIRST_DAY = -215
PAIRS: dict[str, tuple[str, ...]] = {"Crease": ("Dele Okoro", "Marisol Vega"), "Pleat": ("Kai Nakamura", "Jonah Whitfield")}
GROUNDS = {"la-jolla": "concrete", "carlsbad": "asphalt", "ramona": "gravel", "chula-vista": "concrete"}
WORDS = "Thank you for your message. We have drawn your event to scale. Have a look at the plan, and tell us what should move."


@dataclass
class Course:
    """One order on its way through the story."""

    case: Case
    event: date
    code: str = ""
    order_id: int = 0
    tries: int = 0
    inquiry_id: int = 0


class Story:
    def __init__(self, company: CompanyFacts, today: date) -> None:
        self.company, self.today = company, today
        self.agenda: list[tuple[datetime, int, Callable[[], None]]] = []
        self.numbers = count()
        self.dice = Random(20261224)  # noqa: S311, a story and not a secret
        self.courses: dict[int, Course] = {}
        with work_in(company) as ctx:
            self.people = {member.name: member for member in ctx.db.scalars(select(Member))}
            self.trucks = {truck.name: truck.id for truck in ctx.db.scalars(select(Truck).order_by(Truck.position))}
        self.owner = self.staff("Ingrid Solano")
        self.clerks = [self.staff("Priya Raman"), self.staff("Tomás Beltrán")]

    def staff(self, name: str) -> Actor:
        member = self.people[name]
        return Actor(member.name, member.id, member.role)

    # ------------------------------------------------------------ time

    def on(self, day: date, minute: int, action: Callable[[], None]) -> None:
        heappush(self.agenda, (at_local(day, minute), next(self.numbers), action))

    def at(self, day: int, minute: int, action: Callable[[], None]) -> None:
        self.on(self.today + timedelta(days=day), minute, action)

    def clock(self, moment: datetime) -> None:
        self.company = move_clock(self.company, int((moment - utc_now()).total_seconds()))

    def wait(self, minutes: int) -> None:
        self.company = move_clock(self.company, self.company.clock_shift + 60 * minutes)

    @property
    def now_day(self) -> date:
        return local_day(utc_now() + timedelta(seconds=self.company.clock_shift))

    @contextmanager
    def work(self, actor: Actor = SYSTEM) -> Iterator[Context]:
        with work_in(self.company, actor) as ctx:
            yield ctx

    def play(self) -> CompanyFacts:
        """Everything until last midnight, one step after the other. What is planned for later has not happened yet."""
        for case in all_cases(self.today, self.dice):
            self.begin_later(case)
        self.plan_messages()
        self.plan_stock_changes()
        self.plan_refusals()
        for day in range(FIRST_DAY, 0):
            self.at(day, 480, lambda: look_after(self.company))
            self.at(day, 1439, lambda day=day: self.drive(self.today + timedelta(days=day)))  # type: ignore[misc]
        self.at(-1, 1000, self.fill_the_roster)
        end = at_local(self.today, 0)
        while self.agenda and self.agenda[0][0] < end:
            moment, _, action = heappop(self.agenda)
            self.clock(moment)
            action()
            run_all(self.company.id)
        self.company = move_clock(self.company, 86400 * (self.today - local_day(utc_now())).days)
        return self.company

    # ------------------------------------------------------------ booking

    def begin_later(self, case: Case) -> None:
        course = Course(case, event_day(case, self.today))
        minute = case.minute or 520 + sum(map(ord, case.key)) % 700
        if message := next((message for message in MESSAGES if message.case == case.key), None):
            self.at(-case.booked, minute - 95, lambda: self.receive(message, course))
        self.at(-case.booked, minute, lambda: self.quote(course) if case.by_office else self.book(course))

    def clerk(self, course: Course) -> Actor:
        return self.clerks[len(course.case.title) % 2]

    def customer(self, course: Course) -> Actor:
        return CUSTOMER if course.order_id else VISITOR

    def answers(self, course: Course) -> Answers:
        case, person = course.case, course.case.person
        town = case.town or person.town
        zips = next(place.zips for place in PLACES if place.slug == town)
        ground = {"ground": GROUNDS.get(town, "grass"), "zip": zips[len(case.title) % len(zips)]}
        return Answers.model_validate({"kind": case.kind, "guests": case.guests, "event_date": course.event} | ground | case.answers)

    def quote(self, course: Course) -> None:
        case, person = course.case, course.case.person
        contact = {"name": person.name, "email": person.email, "phone": person.phone, "company_name": person.company}
        with self.work(self.clerk(course)) as ctx:
            percent, reason = case.discount
            inquiry = get_inquiry(ctx, course.inquiry_id, lock=True) if course.inquiry_id else None
            words = quote_words(known(inquiry, draft_of(ctx, inquiry)), shop_of(ctx)) if inquiry else WORDS
            order = office.make_quote(ctx, draw_event(ctx, self.answers(course)), contact, Decimal(percent), reason, words, inquiry)
            order.title = case.title
            course.code, course.order_id = order.code, order.id
            self.know(ctx, order, person)
        self.courses[course.order_id] = course
        if case.ends not in ("quote", "held"):
            self.on(self.now_day + timedelta(days=min(case.booked - 1, 1 + len(case.title) % 5)), 1130, lambda: self.accept(course))
        else:
            self.plan_turns(course)

    # ------------------------------------------------------------ messages

    def plan_messages(self) -> None:
        for message in MESSAGES:
            if not message.case:
                self.at(message.day, message.minute, lambda message=message: self.receive(message))  # type: ignore[misc]

    def receive(self, message: Written, course: Course | None = None) -> None:
        """A message comes in, together with the reading that was written for it."""
        event = course.event if course else self.today + timedelta(days=message.event) if message.event else first_saturday(self.today)
        subject, text, reading, answers = message.for_day(event)
        sender = course.case.person if course else message
        with self.work(VISITOR) as ctx:
            inquiry = receive(ctx, message.source, text, sender.name, sender.email, sender.phone, subject, answers, is_read=False)
            hidden = Hidden(text_of(inquiry))
            checked = check(reading, hidden.text, ctx.today, shop_of(ctx))
            if checked.thrown:
                raise RuntimeError(f"A written sample says more than its message: {checked.thrown}")
            save_draft(ctx, inquiry, checked, hidden, "sample", SAMPLE)
            number = inquiry.id
        if course:
            course.inquiry_id = number
        elif message.after:
            self.at(message.day, message.minute + message.after, lambda: self.settle_message(message, number))

    def settle_message(self, message: Written, inquiry_id: int) -> None:
        with self.work(self.clerks[len(message.name) % 2]) as ctx:
            inquiry = get_inquiry(ctx, inquiry_id, lock=True)
            if message.is_closed:
                close(ctx, inquiry)
            else:
                send_reply(ctx, inquiry, message.reply)

    # ------------------------------------------------------------ from the quote to the payment

    def accept(self, course: Course) -> None:
        try:
            book_quote(self.company, VISITOR, course.code)
        except NotFree:
            return  # Somebody was faster. The quote ends by itself.
        self.finish_booking(course)

    def save_plan(self, answers: Answers, name: str) -> str:
        with self.work(VISITOR) as ctx:
            plan, code = draw_event(ctx, answers), new_code()
            ctx.db.add(Plan(workspace_id=ctx.workspace_id, code=code, name=name, document=plan.stored(), created_at=ctx.now, updated_at=ctx.now))
            return code

    def book(self, course: Course) -> None:
        plan_code = self.save_plan(self.answers(course), course.case.title)
        try:
            course.code = book_plan(self.company, VISITOR, plan_code)
        except NotFree:
            self.try_another_week(course)
            return
        self.finish_booking(course)

    def try_another_week(self, course: Course) -> None:
        """What a customer does when something is not free: the same party, one week later."""
        if course.case in (*AROUND_TODAY, *FULL_SATURDAY):
            raise RuntimeError(f"The story does not fit: nothing is free for {course.case.key}.")
        course.event, course.tries = course.event + timedelta(days=7), course.tries + 1
        if course.tries < 5 and (course.event - self.today).days not in QUIET:
            self.wait(4)
            self.book(course)

    def finish_booking(self, course: Course) -> None:
        """Details, contract and payment, some minutes after each other."""
        case, person = course.case, course.case.person
        town, answers = case.town or person.town, self.answers(course)
        address = case.address or (VENUES[town][len(case.title) % 2] if person.kind == PLANNER else person.address)
        self.wait(6)
        with self.work(VISITOR) as ctx:
            order = order_by_code(ctx, course.code, lock=True)
            place = person.place | case.place
            details = Details(person.name, person.email, person.phone, address, Ground(answers.ground), person.company, case.title, place)
            save_details(ctx, order, details)
            course.order_id = order.id
            self.know(ctx, order, person)
        self.courses[course.order_id] = course
        self.wait(4)
        self.sign(course)
        if case.ends == "unpaid":
            return
        self.wait(2)
        url = start_payment(self.company, self.customer(course), course.code)
        if case.ends in ("too late", "paid late"):
            self.on(self.now_day, self.minute_now() + 58, lambda: self.press_and_go_on(course, url))
        else:
            self.press_and_go_on(course, url)

    def minute_now(self) -> int:
        now = local(utc_now() + timedelta(seconds=self.company.clock_shift))
        return now.hour * 60 + now.minute

    def know(self, ctx: Context, order: Order, person: Person) -> None:
        """What the office has written about a customer."""
        customer = ctx.db.get_one(Customer, (ctx.workspace_id, order.customer_id))
        customer.kind, customer.language, customer.note = person.kind, person.language, person.note

    def sign(self, course: Course) -> None:
        with self.work(self.customer(course)) as ctx:
            name = course.case.person.name
            sign(ctx, order_by_code(ctx, course.code, lock=True), name, scribble(name))

    def press_and_go_on(self, course: Course, url: str) -> None:
        press(url.rsplit("/", 1)[1], Button.PAY)
        run_all(self.company.id)
        with self.work() as ctx:
            order = order_by_code(ctx, course.code)
            if order.state != OrderState.BOOKED:
                return
            delivery, pickup, balance = order.delivery_day, order.pickup_day, money_of(ctx, order.id).balance
        tomorrow, case = self.now_day + timedelta(days=1), course.case
        if balance > 0 and case.ends != "rest open":
            due = balance_due_on(delivery, 7) - timedelta(days=len(case.title + case.person.name) % 9)
            self.on(max(due, tomorrow), 560 + len(case.person.name) * 23, lambda: self.pay(course))
        for kind, day in ((StopKind.DELIVERY, delivery), (StopKind.PICKUP, pickup)):
            if case.truck != "none" or kind == StopKind.PICKUP:
                self.on(max(day - timedelta(days=8), tomorrow), 970, lambda kind=kind: self.put_on_truck(course, kind))  # type: ignore[misc]
        if case.ends != "not counted":
            self.on(pickup + timedelta(days=1), 580, lambda: self.count(course))
        self.plan_turns(course)

    def pay(self, course: Course) -> None:
        with self.work() as ctx:
            if money_of(ctx, course.order_id).balance <= 0 or ctx.db.get_one(Order, (ctx.workspace_id, course.order_id)).state == OrderState.CANCELLED:
                return
        press(start_payment(self.company, self.customer(course), course.code).rsplit("/", 1)[1], Button.PAY)

    # ------------------------------------------------------------ trucks and crew

    def put_on_truck(self, course: Course, kind: StopKind) -> None:
        with self.work(self.clerk(course)) as ctx:
            stop = stops_of(ctx, course.order_id).get(kind)
            if stop is None or stop.trip_id or stop.state != StopState.PLANNED:
                return
            ways = fits(ctx, stop)
            named = [way for way in ways if way["name"] == course.case.truck]
            way = (named or sorted(ways, key=lambda way: (len(way["warnings"]), not way["stops"], self.trucks[way["name"]])))[0]
            put_stop(ctx, stop.id, way["truck_id"], position=way["position"])
            self.set_crews(ctx, stop.day)

    def set_crews(self, ctx: Context, day: date) -> None:
        """Two people per truck. When all three trucks are on the road, the small one takes one person of the second team."""
        trips = {trip.truck_id: trip for trip in ctx.db.scalars(select(Trip).where(Trip.day == day))}
        used, crews = {name for name, truck_id in self.trucks.items() if truck_id in trips}, dict(PAIRS)
        if "Gusset" in used:
            free = [name for name in ("Pleat", "Crease") if name not in used]
            crews["Gusset"] = PAIRS[free[0]] if free else PAIRS["Pleat"][1:]
            if not free:
                crews["Pleat"] = PAIRS["Pleat"][:1]
        now = crew_of(ctx, [trip.id for trip in trips.values()])
        for name in sorted(used):
            wanted = sorted(self.people[person].id for person in crews[name])
            if [member.id for member in now.get(trips[self.trucks[name]].id, [])] != wanted:
                set_trip(ctx, self.trucks[name], day, wanted, None)

    def fill_the_roster(self) -> None:
        """For the week from today on it is known who drives which truck, also when nothing is on it yet."""
        with self.work(self.clerks[0]) as ctx:
            for day in (self.today + timedelta(days=i) for i in range(7)):
                for name, pair in PAIRS.items():
                    trip = ctx.db.scalar(select(Trip).where(Trip.truck_id == self.trucks[name], Trip.day == day))
                    if trip is None or not crew_of(ctx, [trip.id]):
                        set_trip(ctx, self.trucks[name], day, [self.people[person].id for person in pair], None)

    def drive(self, day: date) -> None:
        """The day of every truck, with the reports that the phones of the crew have sent."""
        with self.work() as ctx:
            for trip, truck in ctx.db.execute(select(Trip, Truck).join(Truck, Truck.id == Trip.truck_id).where(Trip.day == day).order_by(Trip.id)):
                crew = [Actor(member.name, member.id, member.role) for member in crew_of(ctx, [trip.id]).get(trip.id, [])]
                on_it = select(Stop).where(Stop.trip_id == trip.id, Stop.state != StopState.CANCELLED).order_by(Stop.position, Stop.id)
                stops = stop_facts(ctx, ctx.db.scalars(on_it))
                plan = trip_plan(ctx, truck, trip, stops, len(crew))
                for facts, arrival in zip(stops, plan.arrivals, strict=True):
                    phone = Phone(ctx, facts.stop, facts.order, crew, day)
                    phone.work(self.courses[facts.order.id].case, facts.counts, plan.leaves_at, (arrival.start, arrival.leave, arrival.drive))

    def load(self, course: Course) -> None:
        """The evening before: everything for tomorrow is on the truck."""
        with self.work() as ctx:
            stop = stops_of(ctx, course.order_id)[StopKind.DELIVERY]
            facts = stop_facts(ctx, [stop])[0]
            crew = [Actor(member.name, member.id, member.role) for member in crew_of(ctx, [stop.trip_id or 0]).get(stop.trip_id or 0, [])]
            Phone(ctx, stop, facts.order, crew, self.now_day).load(facts.counts, 1040)

    # ------------------------------------------------------------ after the event

    def count(self, course: Course) -> None:
        with self.work(self.clerk(course)) as ctx:
            order = lock_order(ctx, course.order_id)
            if order.state != OrderState.PICKED_UP:
                return
            if course.case.returned is None:
                count_everything_back(ctx, order)
                close_order(ctx, order)
                return
            code, missing, damaged, note = course.case.returned
            item = load_catalog(ctx).items[code]
            sent = sent_pieces(ctx, order)
            rows = [Counted(item_id, number) for item_id, number in sent.items() if item_id != item.id]
            save_counts(ctx, order, [*rows, Counted(item.id, sent[item.id] - missing, damaged, note)])

    # ------------------------------------------------------------ special turns

    def plan_turns(self, course: Course) -> None:
        for number, turn in enumerate(course.case.turns):
            if turn.do != "problem":
                self.at(turn.day, 640 + 25 * number + (400 if turn.do == "load" else 0), lambda turn=turn: self.turn(course, turn))  # type: ignore[misc]

    def turn(self, course: Course, turn: Turn) -> None:
        if turn.do == "pay":
            return self.pay(course)
        if turn.do == "sign":
            return self.sign(course)
        if turn.do == "load":
            return self.load(course)
        by_customer = turn.do in ("message", "wish", "reply")
        with self.work(self.customer(course) if by_customer else self.clerk(course)) as ctx:
            order = lock_order(ctx, course.order_id)
            if order.state != OrderState.CANCELLED:
                self.turns[turn.do](self, ctx, order, turn)

    def message(self, ctx: Context, order: Order, turn: Turn) -> None:
        write_message(ctx, order, "customer", turn.text)

    def answer(self, ctx: Context, order: Order, turn: Turn) -> None:
        office.write_to_customer(ctx, order, turn.text)

    def walls(self, ctx: Context, order: Order, turn: Turn) -> None:
        plan = document_of(version_of(ctx, order))
        pieces = [piece.model_copy(update={"walls": walls_for(piece.size, 3)}) if piece.kind == "tent" else piece for piece in plan.pieces]
        office.change_by_office(ctx, order, plan.model_copy(update={"pieces": pieces}), turn.text, None, "")

    def change(self, ctx: Context, order: Order, turn: Turn) -> None:
        office.change_by_office(ctx, order, self.with_guests(ctx, order, turn.facts["guests"]), turn.text, None, "")

    def wish(self, ctx: Context, order: Order, turn: Turn) -> None:
        ask_for_change(ctx, order, self.with_guests(ctx, order, turn.facts["guests"]), turn.text)

    def with_guests(self, ctx: Context, order: Order, guests: int) -> PlanDocument:
        plan = document_of(version_of(ctx, order))
        return new_guests(ctx, plan, plan.answers.model_copy(update={"guests": guests}), keep=False)

    def yes(self, ctx: Context, order: Order, turn: Turn) -> None:
        wish = open_change(ctx, order.id)
        if wish:
            office.answer_change(ctx, order, wish.id, True, turn.text)

    def cancel(self, ctx: Context, order: Order, turn: Turn) -> None:
        cancel(ctx, order, turn.text)

    def hold(self, ctx: Context, order: Order, turn: Turn) -> None:
        office.hold_quote(ctx, order, turn.facts["days"], turn.text)

    def remind(self, ctx: Context, order: Order, turn: Turn) -> None:
        office.remind(ctx, order)

    def ask(self, ctx: Context, order: Order, turn: Turn) -> None:
        damage = damages_of(ctx, order.id)[0]
        ask_customer(ctx, order, damage, Decimal(turn.facts["amount"]), turn.text, turn.facts["days"], LATER)

    def reply(self, ctx: Context, order: Order, turn: Turn) -> None:
        answer_damage(ctx, order, damages_of(ctx, order.id)[0], turn.facts["agrees"], turn.text)

    def charge(self, ctx: Context, order: Order, turn: Turn) -> None:
        charge_damage(ctx, order, damages_of(ctx, order.id)[0])

    def close(self, ctx: Context, order: Order, turn: Turn) -> None:
        close_order(ctx, order)

    turns: ClassVar[dict[str, Callable[..., None]]] = {
        "message": message, "answer": answer, "walls": walls, "change": change, "wish": wish, "yes": yes, "cancel": cancel, "hold": hold, "remind": remind,
        "ask": ask, "reply": reply, "charge": charge, "close": close,
    }  # fmt: skip

    # ------------------------------------------------------------ what could not be rented out

    def plan_refusals(self) -> None:
        """Some visitors want a day on which the large tents are gone. The reports show the owner what was missing."""
        for number, day in enumerate(range(-172, 0, 11)):
            self.at(day, 1090 + 17 * number, lambda number=number: self.ask_in_vain(number))  # type: ignore[misc]

    def ask_in_vain(self, number: int) -> None:
        with self.work(VISITOR) as ctx:
            tents = {load_catalog(ctx).items[code].id: guests for code, guests in (("tent-40x60", 220), ("tent-40x80", 280))}
            is_saturday = func.extract("isodow", StockDay.day) == 6
            taken = select(StockDay.item_id, StockDay.day).where(StockDay.item_id.in_(tents), StockDay.booked > 0, is_saturday)
            days = ctx.db.execute(taken.where(StockDay.day > ctx.today + timedelta(days=14)).order_by(StockDay.day, StockDay.item_id).limit(5)).all()
        if days:
            item_id, day = days[number % len(days)]
            kind = ("garden-wedding", "evening-gala")[number % 2]
            plan_code = self.save_plan(Answers.model_validate({"kind": kind, "guests": tents[item_id], "event_date": day}), "")
            with suppress(NotFree):
                book_plan(self.company, VISITOR, plan_code)

    # ------------------------------------------------------------ the warehouse

    def plan_stock_changes(self) -> None:
        with self.work() as ctx:
            load_catalog(ctx).items["chair-chiavari"].owned -= 60
        self.at(-140, 600, self.buy_chairs)
        self.at(-26, 640, lambda: self.repair("generator", 1, -26, -21, "New carburetor"))
        self.at(-6, 640, lambda: self.repair("uplight", 6, -6, 9, "New cables"))
        self.at(-14, 700, self.rent_chairs)
        self.at(-2, 1010, self.paint_chairs)

    def buy_chairs(self) -> None:
        with self.work(self.owner) as ctx:
            item = load_catalog(ctx).items["chair-chiavari"]
            set_owned(ctx, item.id, item.owned + 60, "Bought from a hotel that renovates", LATER)

    def repair(self, code: str, count: int, first: int, last: int, reason: str) -> None:
        with self.work(self.clerks[1]) as ctx:
            days = self.today + timedelta(days=first), self.today + timedelta(days=last)
            send_to_repair(ctx, load_catalog(ctx).items[code].id, count, *days, reason, LATER)

    def rent_chairs(self) -> None:
        """For the full Saturday some chairs come from another company."""
        day = event_day(FULL_SATURDAY[0], self.today)
        with self.work(self.clerks[0]) as ctx:
            item = load_catalog(ctx).items["chair-chiavari"]
            add_partner_pieces(ctx, item.id, 60, day - timedelta(days=1), day + timedelta(days=2), "Rented from a colleague in Temecula")

    def paint_chairs(self) -> None:
        """More chairs are at the painter than the coming weeks allow. This is the line "no longer enough" on the Today page."""
        with self.work(self.clerks[1]) as ctx:
            item = load_catalog(ctx).items["chair-chiavari"]
            soon = StockDay.day.between(self.today + timedelta(days=12), self.today + timedelta(days=50))
            free = StockDay.owned + StockDay.partner - StockDay.booked - StockDay.held
            fullest = ctx.db.execute(select(StockDay.day, free).where(StockDay.item_id == item.id, soon).order_by(free, StockDay.day).limit(1)).first()
            if fullest:
                days = self.today + timedelta(days=10), fullest[0] + timedelta(days=1)
                send_to_repair(ctx, item.id, fullest[1] + 20, *days, "At the painter, the gold comes off", LATER)


class Phone:
    """What the phone of the crew reports at one stop."""

    def __init__(self, ctx: Context, stop: Stop, order: Order, crew: list[Actor], day: date) -> None:
        self.ctx, self.stop, self.order, self.crew, self.day = ctx, stop, order, crew, day

    def tell(self, minute: int, what: str, by: int = 0, **data: Any) -> None:
        """One report, saved at the moment when it happened."""
        moment = at_local(self.day, minute)
        then = Context(self.ctx.db, self.ctx.company, self.crew[by % len(self.crew)], moment)
        then.terms = self.ctx.terms
        take_report(then, Report(self.number(what), self.stop.id, what, moment, self.stop.revision, data))

    def number(self, what: str) -> UUID:
        return uuid5(NAMESPACE_URL, f"foldwell {self.order.number} {self.stop.kind} {what}")

    def load(self, counts: dict[str, int], minute: int) -> None:
        self.tell(minute - 25, "check", by=1, items=counts)
        self.tell(minute, "loaded")

    def work(self, case: Case, counts: dict[str, int], start: int, times: tuple[int, int, int]) -> None:
        arrive, leave, drive = times
        is_pickup = self.stop.kind == StopKind.PICKUP
        if not is_pickup:
            self.load(counts, start - 10)
        self.tell(arrive - drive, "leave")
        self.tell(arrive, "arrive")
        if is_pickup:
            code, missing, damaged, _ = case.returned or ("", 0, 0, "")
            back = {item: {"back": count - (missing if item == code else 0), "damaged": damaged if item == code else 0} for item, count in counts.items()}
            self.tell(leave - 14, "count", by=1, items=back)
        self.tell(leave - 9, "work_done")
        for turn in case.turns:
            if turn.do == "problem" and not is_pickup:
                self.tell(leave - 7, "problem", kind=turn.facts["kind"], text=turn.text)
        if case.key != "usual" and not is_pickup:
            self.photo(leave - 5)
        name = case.person.name
        self.tell(leave - 3, "sign", name=name, lines=scribble(name))

    def photo(self, minute: int) -> None:
        picture = PHOTOS / "setup.webp"
        if picture.exists():
            then = Context(self.ctx.db, self.ctx.company, self.crew[0], at_local(self.day, minute))
            add_photo(then, self.number("setup"), self.order.id, self.stop.id, "setup", picture.read_bytes(), "Everything stands")


def scribble(name: str) -> list[list[list[float]]]:
    """A signature that nobody has ever written. The same name always gives the same lines."""
    dice = Random(name)  # noqa: S311
    loops = 5 + len(name.split()[-1]) % 4
    sizes = [0.3] + [dice.choice((0.07, 0.09, 0.12, 0.24)) for _ in range(loops)]
    line = []
    for i in range(loops * 14 + 1):
        turn, part = divmod(i / 14, 1)
        size = sizes[int(turn)] * (1 - part) + sizes[min(int(turn) + 1, loops)] * part
        along = 0.1 + 0.74 * i / (loops * 14)
        line.append([round(along + 0.035 * sin(2 * pi * part), 4), round(0.62 - size * (1 - cos(2 * pi * part)), 4)])
    end = [[round(0.2 + 0.6 * i / 8, 4), round(0.78 - 0.05 * sin(pi * i / 8), 4)] for i in range(9)]
    return [line, end] if dice.random() < 0.6 else [line]


def play_story(company: CompanyFacts, today: date) -> CompanyFacts:
    return Story(company, today).play()
