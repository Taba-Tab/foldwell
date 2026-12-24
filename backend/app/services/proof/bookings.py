"""Two attacks on the booking: many customers want the last tent, and one browser wants to set its own price."""

from datetime import date, datetime, timedelta
from decimal import Decimal

from app.adapters.payments.signature import sign
from app.core.clock import clock_text, day_text, first_saturday, local
from app.domain.planning.rules import EventKind
from app.domain.prices import ZERO, dollars
from app.models import SimulatorPage
from app.schemas.plans import Answers
from app.services.catalog import load_catalog
from app.services.context import Context, work_in
from app.services.ledger import money_of
from app.services.plans import draw_event, save_plan
from app.services.proof.people import FIRST, book_event, free_event, message, pay
from app.services.proof.stage import REFUSED, WON, WORK, WRONG, Answer, Stage
from app.services.stock import stock_between
from app.services.stock_changes import send_to_repair

TENT = "tent-40x60"
CROWD = 20
GUESSED = "whsec_" + "0" * 64


def leave_one_tent(ctx: Context) -> tuple[date, int]:
    """The first Saturday with a free tent of 40 by 60 ft. If there are more, they go to repair for these days."""
    item = load_catalog(ctx).items[TENT]
    for week in range(40):
        day = first_saturday(ctx.today) + timedelta(weeks=week)
        first, last = day - timedelta(days=1), day + timedelta(days=1 + item.cleaning_days)
        free = min(row.free for row in stock_between(ctx, [item.id], first, last).values())
        if free > 1:
            send_to_repair(ctx, item.id, free - 1, first, last, "A run on the proof page")
        if free:
            return day, item.owned
    raise LookupError("No Saturday with a free tent")


def tents_left(ctx: Context, day: date) -> int:
    item = load_catalog(ctx).items[TENT]
    return stock_between(ctx, [item.id], day, day)[(item.id, day)].free


def time_of(moment: str) -> str:
    """3:12 pm, for a moment as the API sends it."""
    there = local(datetime.fromisoformat(moment))
    return clock_text(there.hour * 60 + there.minute)


def last_tent(stage: Stage) -> None:
    with work_in(stage.company) as ctx:
        day, owned = leave_one_tent(ctx)
        document = draw_event(ctx, Answers(guests=120, event_date=day))
        codes = [save_plan(ctx, document, "").code for _ in range(CROWD)]
    people = [stage.person(f"Customer {i + 1}") for i in range(CROWD)]
    stage.begin(
        f"Of our {owned} tents of 40 by 60 ft, one is still free on {day_text(day)}. "
        f"{CROWD} customers have drawn the same garden wedding for 120 guests, and every one of them needs this tent."
    )
    stage.sent(f"{CROWD} customers press “Book this plan” at the same moment.")
    answers = stage.together(person.ask("POST", "/bookings", {"plan": code}) for person, code in zip(people, codes, strict=True))
    booked = [answer for answer in answers if answer.status == 201]
    refused = [answer for answer in answers if answer.error["code"] == "not_free"]
    stage.draw(answers, lambda answer: ("gets the tent", WON) if answer in booked else ("taken", REFUSED) if answer in refused else ("broken", WRONG))
    for answer in booked:
        stage.told(f"{answer.who} gets the tent. It is held until {time_of(answer.body['held_until'])}.", answer.end)
    if refused:
        stage.told(f"{len(refused)} customers read: “{refused[0].message}”", max(answer.end for answer in refused))
    stage.sent("Their pages ask at once what else is possible.")
    others = [person for person, answer in zip(people, answers, strict=True) if answer in refused]
    looks = stage.together(person.ask("POST", "/plans/price", document.stored()) for person in others)
    stage.draw(looks, lambda look: ("sees other options", WORK) if ways_of(look) else ("no other option", WRONG))
    ways = [ways_of(look) for look in looks]
    if ways and ways[0]:
        first = ways[0][0]
        stage.told(f"Each of them gets {len(ways[0])} other options. The first one: “{first['text']}” It costs {dollars(Decimal(first['total']))}.")
    stage.count("Bookings", 1, len(booked))
    stage.count("Friendly refusals", CROWD - 1, len(refused))
    stage.count("Refusals with other options", CROWD - 1, sum(bool(found) for found in ways))
    with work_in(stage.company) as ctx:
        stage.count(f"Tents left for {day_text(day)}", 0, tents_left(ctx, day))


def ways_of(look: Answer) -> list[dict[str, str]]:
    return look.body["availability"]["ways"] if look.status == 200 else []


def one_dollar(stage: Stage) -> None:
    with work_in(stage.company) as ctx:
        document = free_event(ctx, 120, EventKind.GARDEN_WEDDING)
    person = stage.person(FIRST)
    plan = person.post("/plans", {"document": document.stored(), "name": ""})
    price = dollars(Decimal(plan["price"]["total"]))
    stage.begin(f"{FIRST} has drawn a garden wedding for 120 guests. It costs {price}. Now somebody changes the page in the browser, so that it asks for $1.")
    stage.sent("The browser books the plan and adds “total: 1.00”.")
    booking = person.send("POST", "/bookings", {"plan": plan["code"], "total": "1.00"})
    stage.sent("Then it hides the $1 inside of the drawing.")
    drawing = person.send("POST", "/plans", {"document": document.stored() | {"total": "1.00"}, "name": ""})
    stage.told(f"Both are refused. “{booking.message}”")
    start = stage.now()
    stage.sent("So it books in the normal way, signs, and then asks for a payment page over $1.")
    event = book_event(stage, FIRST, document)
    normal_way = stage.now()
    asked = event.person.send("POST", f"/bookings/{event.code}/pay", {"amount": "1.00"})
    with work_in(stage.company) as ctx:
        page = dollars(Decimal(ctx.db.get_one(SimulatorPage, event.reference).amount_cents) / 100)
    stage.told(f"The page opens and asks for {page}. That is the deposit of the real price.", asked.end)
    stage.sent("Last try: it writes the message “paid” itself and signs it with a guessed secret.")
    pay(event)
    forged = stage.together([message(stage, "Own message", event.paid, sign(event.paid, GUESSED))])[0]
    # If the app had believed it, the money would be counted in the background.
    stage.finish_jobs()
    stage.told(f"“{forged.message}” It is thrown away." if forged.message else "The app has believed it.", forged.end)
    refuse(stage, "Booking for $1", booking)
    refuse(stage, "Drawing for $1", drawing)
    stage.lane("The normal way", start, normal_way, "booked and signed", WON)
    stage.lane("Payment page", asked.start, asked.end, f"asks for {page}", WON)
    refuse(stage, "Own message", forged)
    with work_in(stage.company) as ctx:
        paid = money_of(ctx, event.order_id).paid
    stage.count("Refused requests with a price of their own", 2, sum(answer.status == 422 for answer in (booking, drawing)))
    stage.count("Price of the order", price, dollars(event.total))
    stage.count("The payment page asks for", dollars(event.due), page)
    stage.count("Counted for the self-made message", dollars(ZERO), dollars(paid))


def refuse(stage: Stage, name: str, answer: Answer) -> None:
    is_refused = answer.status in (400, 422)
    stage.lane(name, answer.start, answer.end, "refused" if is_refused else f"answer {answer.status}", REFUSED if is_refused else WRONG)
