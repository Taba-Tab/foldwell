"""The words of every email. Short, exact, and always with the next step."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from app.core.clock import clock_text, day_text
from app.core.settings import get_settings
from app.domain.prices import dollars
from app.domain.reading.reply import day_words
from app.models import Order, Stop
from app.services.ledger import Money


@dataclass(frozen=True, slots=True)
class Letter:
    subject: str
    paragraphs: list[str]
    facts: list[tuple[str, str]] = field(default_factory=list)
    button: tuple[str, str] | None = None
    closing: str = "Until then"
    language: str = "en"


def link(path: str) -> str:
    return get_settings().site_url.rstrip("/") + path


def order_facts(order: Order, total: Decimal, money: Money | None = None) -> list[tuple[str, str]]:
    """The title block of the plan, as a table in the email."""
    facts = [("Order", f"F-{order.number}"), ("Event", order.title), ("Date", day_text(order.event_date, year=True)), ("Guests", str(order.guests))]
    facts.append(("Total", dollars(total)))
    if money:
        facts += [("Paid", dollars(money.paid_now)), ("Open", dollars(max(money.balance, Decimal(0))))]
    return facts


def sign_in(token: str) -> Letter:
    return Letter(
        "Your link to your events",
        [
            "Open this link to see your events, documents and payments. It works once and for 15 minutes.",
            "You did not ask for it? Then you can forget this email.",
        ],
        button=("Open my events", link(f"/portal/open#{token}")),
        closing="Best regards",
    )


def invitation(name: str, token: str) -> Letter:
    return Letter(
        "Your access to the office",
        [f"{name} has added you to the team. Choose a password, and you can start. The link works for 7 days."],
        button=("Choose a password", link(f"/office/invitation#{token}")),
        closing="Welcome",
    )


def new_password(name: str, token: str) -> Letter:
    return Letter(
        "Choose a new password",
        [f"{name} has sent you this link. Your old password works until you have chosen a new one. The link works for 7 days."],
        button=("Choose a password", link(f"/office/invitation#{token}")),
    )


def reply(subject: str, words: str, language: str) -> Letter:
    """An answer from the inbox. All of its words were read by a person."""
    first = "Re: " if not subject.lower().startswith("re:") else ""
    return Letter(f"{first}{subject}", _paragraphs(words), closing="Saludos cordiales" if language == "es" else "Best regards", language=language)


def quote(order: Order, total: Decimal, words: str = "", language: str = "en") -> Letter:
    """`words` is the reply that somebody in the office has written or checked. It comes first."""
    if language == "es":
        return _quote_in_spanish(order, total, words)
    until = day_text(order.quote_ends_on, year=True) if order.quote_ends_on else ""
    return Letter(
        f"Your plan for {day_text(order.event_date)}: {dollars(total)}",
        [
            *_paragraphs(words),
            "We have drawn your event to scale. Open the plan, look around, and see what everything costs.",
            f"The price is good until {until}. Nothing is held yet, so somebody else can still take the date.",
        ],
        order_facts(order, total),
        ("Open my plan", link(f"/quote/{order.code}")),
        "Tell us what you would like to change",
    )


def _quote_in_spanish(order: Order, total: Decimal, words: str) -> Letter:
    """Somebody who writes in Spanish gets the quote in Spanish. The pages behind the button are in English, and the email says so."""
    until = day_words(order.quote_ends_on.isoformat(), "es") if order.quote_ends_on else ""
    event_day = day_words(order.event_date.isoformat(), "es")
    return Letter(
        f"Su plano para el {event_day}: {dollars(total)}",
        [
            *_paragraphs(words),
            "Hemos dibujado su evento a escala. Abra el plano, mírelo con calma y vea cuánto cuesta cada cosa. La página está en inglés.",
            f"El precio vale hasta el {until}. Todavía no hay nada reservado, así que otra persona puede tomar la fecha.",
        ],
        [("Pedido", f"F-{order.number}"), ("Evento", order.title), ("Fecha", event_day), ("Personas", str(order.guests)), ("Total", dollars(total))],
        ("Abrir mi plano", link(f"/quote/{order.code}")),
        "Díganos qué le gustaría cambiar",
        language="es",
    )


def confirmation(order: Order, total: Decimal, money: Money, due: date) -> Letter:
    rest = f"The rest of {dollars(money.balance)} is due on {day_text(due, year=True)}." if money.balance > 0 else "Everything is paid."
    return Letter(
        f"Booked: {order.title} on {day_text(order.event_date)}",
        [f"Your date is safe. We deliver on {day_text(order.delivery_day)} and pick up on {day_text(order.pickup_day)}.", rest],
        order_facts(order, total, money),
        ("See my event", link(f"/portal/events/{order.id}")),
    )


def receipt(order: Order, amount: Decimal, money: Money) -> Letter:
    rest = f"{dollars(money.balance)} are still open." if money.balance > 0 else "Everything is paid."
    return Letter(
        f"We have your {dollars(amount)}",
        [f"Your payment for order F-{order.number} has arrived. {rest}"],
        button=("See my payments", link(f"/portal/events/{order.id}")),
        closing="Thank you",
    )


def reminder(order: Order, total: Decimal, money: Money, due: date, is_late: bool) -> Letter:
    when = f"was due on {day_text(due)}" if is_late else f"is due on {day_text(due)}"
    return Letter(
        f"{dollars(money.balance)} open for {day_text(order.event_date)}",
        [f"The rest for your event {when}. You can pay it online in a minute.", "Already done? Then our emails have crossed, and you can forget this one."],
        order_facts(order, total, money),
        ("Pay the rest", link(f"/portal/events/{order.id}")),
        "Thank you",
    )


def on_the_way(order: Order, stop: Stop) -> Letter:
    what = "with everything on your plan" if stop.kind == "delivery" else "to pick everything up"
    return Letter(
        "Our truck is on the way",
        [f"We have just left {what}. Your time window is {clock_text(stop.window_start)} to {clock_text(stop.window_end)}.", "Please keep the gate open."],
        button=("See where we are", link(f"/portal/events/{order.id}")),
        closing="See you soon",
    )


def change_answer(order: Order, accepted: bool, answer: str, total: Decimal) -> Letter:
    first = "Your new plan is booked." if accepted else "We could not make this change. Your booking stays as it was."
    return Letter(
        f"Your change for {day_text(order.event_date)}",
        [first, *([answer] if answer else [])],
        order_facts(order, total),
        ("See my event", link(f"/portal/events/{order.id}")),
    )


def cancelled(order: Order, refund: Decimal, reason: str) -> Letter:
    money = f"{dollars(refund)} go back to your card. That takes a few days." if refund > 0 else "Nothing is paid back."
    return Letter(
        f"Cancelled: {order.title} on {day_text(order.event_date)}", ["Your order is cancelled.", reason, money], closing="We hope to see you another time"
    )


def refund_sent(order: Order, amount: Decimal) -> Letter:
    return Letter(
        f"{dollars(amount)} are on the way back to you",
        [f"We have sent back {dollars(amount)} for order F-{order.number}. Your bank needs a few days to show it."],
        button=("See my payments", link(f"/portal/events/{order.id}")),
        closing="Best regards",
    )


def paid_too_late(order: Order, amount: Decimal, missing: str) -> Letter:
    return Letter(
        "We have your payment, but not everything is free any more",
        [
            f"Your payment of {dollars(amount)} has arrived, but after the time we could hold your plan.",
            f"In the meantime somebody else has booked this: {missing}.",
            "Your money is safe. We will call you today. You choose: other pieces, another day, or all of your money back.",
        ],
        button=("See my event", link(f"/portal/events/{order.id}")),
        closing="We are sorry about this",
    )


def damage(order: Order, text: str, amount: Decimal) -> Letter:
    return Letter(
        "Something came back damaged",
        [
            f"After your event we found this: {text}. Repairing it costs {dollars(amount)}.",
            "Have a look at the photo. If you see it differently, tell us before we charge anything.",
        ],
        button=("Look at it and answer", link(f"/portal/events/{order.id}")),
        closing="Best regards",
    )


def new_message(order: Order) -> Letter:
    return Letter(
        f"A message about {order.title} on {day_text(order.event_date)}",
        ["We have written to you about your event."],
        button=("Read and answer", link(f"/portal/events/{order.id}")),
        closing="Best regards",
    )


def thank_you(order: Order, money: Money) -> Letter:
    last = (
        "Everything is paid, and your final invoice is ready."
        if money.balance <= 0
        else f"Your final invoice is ready. {dollars(money.balance)} are still open."
    )
    return Letter(
        "Everything is back in the warehouse",
        ["Thank you for a good event. We have counted everything, down to the last chair.", last],
        button=("Open the final invoice", link(f"/portal/events/{order.id}")),
        closing="Come again",
    )


def to_sign(order: Order, total: Decimal) -> Letter:
    return Letter(
        f"Please sign your new plan for {day_text(order.event_date)}",
        ["Your plan has changed, and your date stays booked. Please read the new version and sign it. That takes a minute."],
        order_facts(order, total),
        ("Read and sign", link(f"/portal/events/{order.id}")),
        "Thank you",
    )


def plain(subject: str, text: str) -> Letter:
    """A reply that somebody in the office wrote or checked."""
    return Letter(subject, _paragraphs(text), closing="Best regards")


def _paragraphs(text: str) -> list[str]:
    return [part.strip() for part in text.split("\n\n") if part.strip()]
