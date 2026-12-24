"""Messages from customers: how they arrive, what a person corrects, and how they are answered."""

import re
from collections.abc import Callable
from datetime import date
from typing import Any

from sqlalchemy import select

from app.core.errors import AppError, not_found
from app.domain.planning.rules import Cover, EventKind
from app.domain.reading.facts import Name, Shop
from app.domain.reading.hide import take_apart
from app.domain.reading.reply import prepared_reply
from app.models import Draft, Inquiry, InquiryState
from app.schemas.plans import Ground
from app.services import letters
from app.services.context import Context
from app.services.drafts import READY, ask_for_draft, draft_of, known, shop_of
from app.services.emails import write

BY_HAND = "Filled in by hand"


def get_inquiry(ctx: Context, inquiry_id: int, lock: bool = False) -> Inquiry:
    found = select(Inquiry).where(Inquiry.id == inquiry_id)
    inquiry = ctx.db.scalar(found.with_for_update() if lock else found)
    if inquiry is None:
        raise not_found("message")
    return inquiry


# ---------------------------------------------------------------- how a message arrives


def receive(
    ctx: Context, source: str, body: str, name: str = "", email: str = "", phone: str = "", subject: str = "", answers: dict[str, Any] | None = None,
    is_read: bool = True,
) -> Inquiry:  # fmt: skip
    """Saves the message and lets it be read in the background. The messages of the demo company bring their reading along."""
    inquiry = Inquiry(
        workspace_id=ctx.workspace_id,
        source=source,
        name=name,
        email=email.lower(),
        phone=phone,
        subject=subject,
        body=body,
        answers=answers or {},
        state=InquiryState.NEW,
        received_at=ctx.now,
    )
    ctx.db.add(inquiry)
    ctx.db.flush()
    if is_read:
        ask_for_draft(ctx, inquiry)
    return inquiry


def paste(ctx: Context, text: str) -> Inquiry:
    """An email that somebody has copied out of a mail program, with or without its first lines."""
    found = take_apart(text)
    inquiry = receive(ctx, "email", found.body, found.name, found.email, found.phone, found.subject)
    ctx.record("inquiry", inquiry.id, "message pasted")
    return inquiry


# ---------------------------------------------------------------- what a person corrects


def correct(ctx: Context, inquiry: Inquiry, name: Name, value: str | int | None) -> None:
    """The value of a person replaces the value that was read, and the reply and the drawing follow. The read value stays on record."""
    must_be_open(inquiry)
    shop = shop_of(ctx)
    draft = draft_of(ctx, inquiry) or _empty_draft(ctx, inquiry)
    old, new = known(inquiry, draft).value(name), right_value(name, value, shop)
    if new == draft.facts.get(name, {}).get("value"):
        draft.corrections = {key: found for key, found in draft.corrections.items() if key != name}
    else:
        draft.corrections = {**draft.corrections, name: new}
    draft.reply = prepared_reply(known(inquiry, draft), shop)
    inquiry.draft_state = READY
    if old != new:
        ctx.record("inquiry", inquiry.id, f"{name} corrected", "missing" if old is None else old, "missing" if new is None else new)


def read_again(ctx: Context, inquiry: Inquiry) -> None:
    """A new draft from the reader that is set up now. Corrections of the old one are not taken over."""
    must_be_open(inquiry)
    ask_for_draft(ctx, inquiry)


def must_be_open(inquiry: Inquiry) -> None:
    """Only one person answers a message. A second one learns who was quicker."""
    if inquiry.state != InquiryState.NEW:
        who = inquiry.answered_by or "Somebody"
        raise AppError(409, "already_answered", f"{who} has already dealt with this message. Nothing was changed or sent.")


def _empty_draft(ctx: Context, inquiry: Inquiry) -> Draft:
    draft = Draft(workspace_id=ctx.workspace_id, inquiry_id=inquiry.id, provider="person", label=BY_HAND, facts={}, corrections={}, created_at=ctx.now)
    draft.wishes, draft.unknown_wishes, draft.questions, draft.thrown_away = [], [], [], []
    ctx.db.add(draft)
    return draft


def right_value(name: Name, value: str | int | None, shop: Shop) -> str | int | None:
    """What a person has typed, checked. An empty field means that nobody knows it yet."""
    text = str(value).strip() if value is not None else ""
    if not text:
        return None
    try:
        return _RIGHT[name](text, shop)
    except ValueError:
        message = _HOW[name]
        raise AppError(422, "wrong_value", message, {name: message}) from None


def _guests(text: str, shop: Shop) -> int:
    number = int(text)
    if not 1 <= number <= 20_000:
        raise ValueError
    return number


def _time(text: str, shop: Shop) -> str:
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d(-([01]\d|2[0-4]):[0-5]\d)?", text):
        raise ValueError
    return text


def _place(text: str, shop: Shop) -> str:
    """A ZIP code, also one where we do not drive, or one of our towns."""
    town = next((town for town in shop.towns.values() if town.lower() == text.lower()), "")
    if not town and not re.fullmatch(r"\d{5}", text):
        raise ValueError
    return town or text


def _budget(text: str, shop: Shop) -> int:
    amount = int(text.replace(",", "").replace("$", ""))
    if not 0 < amount <= 1_000_000:
        raise ValueError
    return amount


_RIGHT: dict[Name, Callable[[str, Shop], str | int]] = {
    Name.KIND: lambda text, shop: EventKind(text),
    Name.GUESTS: _guests,
    Name.DATE: lambda text, shop: date.fromisoformat(text).isoformat(),
    Name.TIME: _time,
    Name.PLACE: _place,
    Name.GROUND: lambda text, shop: Ground(text),
    Name.COVER: lambda text, shop: Cover(text),
    Name.BUDGET: _budget,
}
_HOW = {
    Name.KIND: "Please choose one of the six kinds of events.",
    Name.GUESTS: "Please type the number of guests in figures.",
    Name.DATE: "Please choose a day.",
    Name.TIME: "Please choose when it starts and when it ends.",
    Name.PLACE: "Please type a ZIP code with five digits, or one of our towns.",
    Name.GROUND: "Please choose grass, gravel, asphalt or concrete.",
    Name.COVER: "Please choose a tent, the open sky or a hall.",
    Name.BUDGET: "Please type the amount in whole dollars.",
}


# ---------------------------------------------------------------- how it is answered


def mark_answered(ctx: Context, inquiry: Inquiry, state: InquiryState, words: str) -> None:
    must_be_open(inquiry)
    inquiry.state, inquiry.answered_at, inquiry.answer, inquiry.answered_by = state, ctx.now, words, ctx.actor.name


def send_reply(ctx: Context, inquiry: Inquiry, words: str, name: str = "", email: str = "") -> None:
    """Sends exactly the words that a person has read. It names no price, and it creates no order."""
    inquiry.name, inquiry.email = name or inquiry.name, (email or inquiry.email).lower()
    if not inquiry.email:
        message = "This message came without an email address. Please add it, or call."
        raise AppError(422, "no_email", message, {"email": "The address is missing."})
    subject = inquiry.subject or ("Su mensaje" if inquiry.language == "es" else "Your message")
    write(ctx, "reply", letters.reply(subject, words, inquiry.language), inquiry.name, inquiry.email)
    mark_answered(ctx, inquiry, InquiryState.ANSWERED, words)
    ctx.record("inquiry", inquiry.id, "reply sent")


def close(ctx: Context, inquiry: Inquiry) -> None:
    mark_answered(ctx, inquiry, InquiryState.CLOSED, "")
    ctx.record("inquiry", inquiry.id, "closed without an answer")


def open_again(ctx: Context, inquiry: Inquiry) -> None:
    """For a message that was closed by mistake."""
    if inquiry.state == InquiryState.CLOSED:
        inquiry.state, inquiry.answered_at, inquiry.answered_by = InquiryState.NEW, None, ""
        ctx.record("inquiry", inquiry.id, "opened again")
