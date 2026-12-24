"""Three attacks on the money: the same message three times, two messages in the wrong order, and a payment that comes too late."""

from decimal import Decimal

from sqlalchemy import func, select

from app.core.clock import day_text
from app.domain.orders import STATE_WORDS
from app.domain.prices import ZERO, dollars
from app.models import Email, EntryKind, Payment, PaymentMessage
from app.schemas.plans import Answers
from app.services.booking import cancel_terms
from app.services.context import Context, work_in
from app.services.ledger import entries, money_of
from app.services.orders import order_by_code
from app.services.plans import draw_event
from app.services.proof.bookings import leave_one_tent, tents_left, time_of
from app.services.proof.people import FIRST, SECOND, Event, arrive, book_event, message, pay, small_event
from app.services.proof.stage import WON, WRONG, Stage
from app.services.tour import office_member
from app.services.workspaces import move_clock

AFTER_THE_HOLD = 36 * 60


def payments_of(ctx: Context, event: Event) -> list[Decimal]:
    return [-entry.amount for entry in entries(ctx, event.order_id) if entry.kind == EntryKind.PAYMENT]


def emails(ctx: Context, event: Event, kind: str) -> list[Email]:
    return list(ctx.db.scalars(select(Email).where(Email.order_id == event.order_id, Email.kind == kind)))


def paid_twice(stage: Stage) -> None:
    event = small_event(stage, FIRST)
    pay(event)
    stage.begin(
        f"{FIRST} has booked a birthday for 40 guests, signed the contract and paid the deposit of {dollars(event.due)} on the test payment page. "
        "The message about it is still on its way."
    )
    stage.sent("The payment provider sends the same signed message three times at the same moment.")
    answers = stage.together(message(stage, f"Message {i + 1}", event.paid) for i in range(3))
    stage.draw(answers, lambda answer: ("received", WON) if answer.status == 200 else (f"answer {answer.status}", WRONG))
    stage.told("Each one is answered at once with “received”. The work comes later, in the background.", max(answer.end for answer in answers))
    stage.work("The work", "counted once")
    done = stage.now()
    with work_in(stage.company) as ctx:
        order, payments = order_by_code(ctx, event.code), payments_of(ctx, event)
        # Messages arrive before anybody knows the company, so this table has no wall. The query has to ask for the company itself.
        own = PaymentMessage.workspace_id == ctx.workspace_id
        kept = ctx.db.scalar(select(func.count()).select_from(PaymentMessage).where(own, PaymentMessage.payment_id == event.payment_id)) or 0
        stage.told(f"The database has kept {kept} of the 3 messages, because all of them carry the same number.", done)
        stage.told(f"The ledger shows {dollars(sum(payments, ZERO))}, and the order is {STATE_WORDS[order.state].lower()}.", done)
        stage.count("Messages kept", 1, kept)
        stage.count("Payments in the ledger", 1, len(payments))
        stage.count("Paid by the customer", dollars(event.due), dollars(money_of(ctx, order.id).paid))
        stage.count("Confirmations by email", 1, len(emails(ctx, event, "confirmation")))


def end_state(stage: Stage, event: Event) -> dict[str, str]:
    with work_in(stage.company) as ctx:
        order, money = order_by_code(ctx, event.code), money_of(ctx, event.order_id)
        payment = ctx.db.get_one(Payment, (ctx.workspace_id, event.payment_id))
        return {
            "Order": STATE_WORDS[order.state], "Payment": payment.state.capitalize(), "Payments in the ledger": str(len(payments_of(ctx, event))),
            "Paid": dollars(money.paid), "Still open": dollars(money.balance),
        }  # fmt: skip


def wrong_order(stage: Stage) -> None:
    right, wrong = small_event(stage, FIRST), small_event(stage, SECOND)
    for event in (right, wrong):
        pay(event)
    stage.begin(
        f"{FIRST} and {SECOND} have booked the same kind of event. About each payment page there are two messages, “expired” and “paid”. "
        "For one of them they arrive in the right order, for the other one they do not."
    )
    for event, words in ((right, ("expired", "paid")), (wrong, ("paid", "expired"))):
        name = event.person.name.split()[0]
        stage.sent(f"{name}: first “{words[0]}”, then “{words[1]}”.")
        for word in words:
            start = stage.now()
            answer = arrive(stage, name, event.paid if word == "paid" else event.expired)
            done = stage.now()
            state = end_state(stage, event)["Order"].lower()
            stage.lane(f"{name}: {word}", start, done, f"order {state}", WON if answer.status == 200 else WRONG)
        stage.told(f"The order of {name} is now “{state}”.", done)
    wanted, got = end_state(stage, right), end_state(stage, wrong)
    stage.count("Order after the right order", "Booked", wanted["Order"])
    stage.count("Order after the wrong order", wanted.pop("Order"), got["Order"])
    for name, value in wanted.items():
        stage.count(name, value, got[name])


def too_late(stage: Stage) -> None:
    with work_in(stage.company) as ctx:
        day, _ = leave_one_tent(ctx)
        document = draw_event(ctx, Answers(guests=120, event_date=day))
    event = book_event(stage, FIRST, document)
    pay(event)
    stage.begin(
        f"{FIRST} holds our last tent of 40 by 60 ft for {day_text(day)}, until {time_of(event.held_until)}. "
        f"The deposit of {dollars(event.due)} is paid, but the message about it gets stuck."
    )
    stage.company = move_clock(stage.company, stage.company.clock_shift + AFTER_THE_HOLD)
    stage.sent(f"36 minutes pass, and {SECOND} books the same tent. We move the clock of this copy, so nobody has to wait.")
    other = stage.person(SECOND)
    plan = other.post("/plans", {"document": document.stored(), "name": ""})["code"]
    booked = other.send("POST", "/bookings", {"plan": plan})
    stage.draw([booked], lambda answer: ("gets the tent", WON) if answer.status == 201 else (answer.message, WRONG))
    stage.told("The hold of 35 minutes is over, so the tent was free again.", booked.end)
    stage.sent(f"Now the message about the payment of {FIRST} arrives.")
    start = stage.now()
    arrive(stage, FIRST, event.paid)
    done = stage.now()
    stage.lane("Late payment", start, done, "written down", WON)
    clerk = stage.person("The office", member_id=office_member(stage.company).member_id)
    lines = [task for task in clerk.get("/office/today")["now"] if task["order_id"] == event.order_id and task["kind"] == "payment"]
    with work_in(stage.company) as ctx:
        letters = emails(ctx, event, "paid_too_late")
        if lines:
            stage.told(f"The app writes the money down and books nothing. The list of the office says: “{lines[0]['title']}”.", done)
        if letters:
            stage.protocol.letter = {"title": f"The email to {FIRST}", "subject": letters[0].subject, "text": letters[0].text_body.split("\n\nSee my event")[0]}
        stage.count("Money in the ledger", dollars(event.due), dollars(money_of(ctx, event.order_id).paid))
        stage.count("Can go back in full", dollars(event.due), dollars(cancel_terms(ctx, order_by_code(ctx, event.code)).refund))
        stage.count("Lines on the list of the office", 1, len(lines))
        stage.count("Honest emails", 1, len(letters))
        stage.count(f"Tents left for {day_text(day)}", 0, tents_left(ctx, day))
