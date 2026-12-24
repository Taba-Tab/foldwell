"""The inbox as the office sees it: the message with its marked words, the fields beside it, and the event as a drawing."""

import re
from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from textwrap import shorten
from typing import Any

from sqlalchemy import func, select

from app.core.clock import DAYS, day_text
from app.domain.planning.rules import FEWEST_GUESTS, KIND_NAMES, MOST_GUESTS, Cover, EventKind
from app.domain.prices import dollars
from app.domain.reading.facts import Fact, Name, Reading, Shop, Why
from app.domain.reading.reply import join, quote_words, time_words
from app.domain.reading.rules import warnings
from app.domain.reading.text import plain
from app.models import Draft, Inquiry, InquiryState, Order
from app.services.context import Context
from app.services.drafts import DrawnEvent, draft_of, draw_message, from_planner, known, shop_of, text_of
from app.services.plans import look_at

PAGE = 25
TABS = {"new": (InquiryState.NEW,), "answered": (InquiryState.QUOTED, InquiryState.ANSWERED), "closed": (InquiryState.CLOSED,)}
STATE_WORDS = {
    InquiryState.NEW: "Waiting for an answer", InquiryState.QUOTED: "Quote sent", InquiryState.ANSWERED: "Answered", InquiryState.CLOSED: "Closed",
}  # fmt: skip
LABELS = {
    Name.KIND: "Event", Name.GUESTS: "Guests", Name.DATE: "Date", Name.TIME: "Time", Name.PLACE: "Place", Name.GROUND: "Ground",
    Name.COVER: "Cover", Name.BUDGET: "Budget",
}  # fmt: skip
COVERS = {Cover.TENT: "Tent", Cover.SKY: "Open sky", Cover.HALL: "In a hall"}
NOTICES = {
    "orders": "This message tries to give orders to the assistant. Nothing in it changes a price or an order.",
    "discount": "The customer asks for a discount. Only a person can give one.",
}


# ---------------------------------------------------------------- the list


def listing(ctx: Context, tab: str = "new", page: int = 1) -> dict[str, Any]:
    counts = {state: count for state, count in ctx.db.execute(select(Inquiry.state, func.count()).group_by(Inquiry.state))}
    states = TABS.get(tab, TABS["new"])
    order = (Inquiry.received_at, Inquiry.id) if tab == "new" else (Inquiry.answered_at.desc(), Inquiry.id.desc())
    found = select(Inquiry).where(Inquiry.state.in_(states)).order_by(*order).limit(PAGE).offset((max(page, 1) - 1) * PAGE)
    count, shop = sum(counts.get(state, 0) for state in states), shop_of(ctx)
    return {
        "counts": {name: sum(counts.get(state, 0) for state in some) for name, some in TABS.items()},
        "page": page,
        "pages": max(1, -(-count // PAGE)),
        "messages": [facts_of(inquiry) | {"summary": summary(known(inquiry, draft_of(ctx, inquiry)), shop)} for inquiry in ctx.db.scalars(found)],
    }


def facts_of(inquiry: Inquiry) -> dict[str, Any]:
    return {
        "id": inquiry.id,
        "source": inquiry.source,
        "name": inquiry.name,
        "email": inquiry.email,
        "phone": inquiry.phone,
        "title": inquiry.subject or " ".join(inquiry.body.split()[:8]),
        "start": shorten(inquiry.body, 170, placeholder=" …"),
        "language": inquiry.language,
        "state": inquiry.state,
        "state_words": STATE_WORDS[inquiry.state],
        "draft_state": inquiry.draft_state,
        "received_at": inquiry.received_at,
        "answered_at": inquiry.answered_at,
        "answered_by": inquiry.answered_by,
    }


def summary(reading: Reading, shop: Shop) -> str:
    """Birthday, 40 guests, Ramona: the line below the title in the list."""
    parts = [value_text(name, reading.value(name), shop) for name in (Name.KIND, Name.GUESTS, Name.DATE, Name.PLACE)]
    return ", ".join(f"{part} guests" if name == Name.GUESTS else part for name, part in zip(LABELS_IN_LINE, parts, strict=True) if part)


LABELS_IN_LINE = (Name.KIND, Name.GUESTS, Name.DATE, Name.PLACE)


# ---------------------------------------------------------------- one message


def detail(ctx: Context, inquiry: Inquiry) -> dict[str, Any]:
    draft, shop = draft_of(ctx, inquiry), shop_of(ctx)
    reading = known(inquiry, draft)
    is_open = inquiry.state == InquiryState.NEW
    # An answered message leads to its order, and the order has its own drawing.
    drawn = draw_message(ctx, reading, shop) if is_open else None
    order = ctx.db.get(Order, (ctx.workspace_id, inquiry.order_id)) if inquiry.order_id else None
    marks = _marks(draft)
    return facts_of(inquiry) | {
        "subject": segments(inquiry.subject, marks),
        "body": segments(inquiry.body, marks),
        "notices": [NOTICES[name] for name in warnings(text_of(inquiry))],
        "answer": inquiry.answer,
        "order": {"id": order.id, "number": f"F-{order.number}", "title": order.title} if order else None,
        "fields": [field(name, reading, inquiry, draft, shop) for name in Name],
        "draft": _draft(draft, reading, shop) if draft else None,
        "event": _event(ctx, drawn, reading.value(Name.BUDGET)) if drawn else None,
        "no_event": why_not_drawn(reading) if is_open and not drawn else "",
    }


def field(name: Name, reading: Reading, inquiry: Inquiry, draft: Draft | None, shop: Shop) -> dict[str, Any]:
    """One line of the form. A value without words from the message says where else it comes from."""
    fact, is_corrected = reading.facts.get(name), bool(draft and name in draft.corrections)
    value = fact.value if fact else None
    origin = "person" if is_corrected else "planner" if name in from_planner(inquiry) else "message" if value is not None else ""
    return {
        "name": name,
        "label": LABELS[name],
        "value": value,
        "text": value_text(name, value, shop),
        "words": fact.words if fact else "",
        "note": note(name, fact, shop) if fact else "",
        "origin": origin,
        "read": value_text(name, draft.facts.get(name, {}).get("value"), shop) if draft and is_corrected else "",
    }


def _draft(draft: Draft, reading: Reading, shop: Shop) -> dict[str, Any]:
    return {
        "provider": draft.provider,
        "label": draft.label,
        "wishes": [wish | {"name": shop.items.get(wish["code"], wish["code"])} for wish in draft.wishes],
        "unknown": draft.unknown_wishes,
        "questions": draft.questions,
        "thrown": [thrown | {"label": LABELS.get(thrown["name"], "Wish")} for thrown in draft.thrown_away],
        "reply": draft.reply,
        "quote_words": quote_words(reading, shop),
    }


def _event(ctx: Context, drawn: DrawnEvent, budget: str | int | None) -> dict[str, Any]:
    look = look_at(ctx, drawn.document, ways=False)
    return {"look": look.model_dump(mode="json"), "usual": drawn.usual, "left_out": drawn.left_out, "budget_words": budget_words(look.price.total, budget)}


def budget_words(total: Decimal, budget: str | int | None) -> str:
    if not budget:
        return ""
    left = Decimal(budget) - total
    return f"The budget is {dollars(Decimal(budget))}. This plan is {dollars(abs(left))} {'below' if left >= 0 else 'above'} it."


def why_not_drawn(reading: Reading) -> str:
    guests = reading.value(Name.GUESTS)
    if isinstance(guests, int) and guests > MOST_GUESTS:
        return f"The planner draws events up to {MOST_GUESTS} guests. For {guests:,} guests, please plan together with the customer."
    if isinstance(guests, int) and guests < FEWEST_GUESTS:
        return f"The planner starts at {FEWEST_GUESTS} guests. For {guests}, a short call is quicker."
    return "The drawing appears as soon as the kind of event and the number of guests are known."


# ---------------------------------------------------------------- values as words


def value_text(name: Name, value: Any, shop: Shop) -> str:
    if value is None:
        return ""
    if name == Name.KIND:
        return KIND_NAMES[EventKind(value)]
    if name == Name.DATE:
        return day_text(date.fromisoformat(value), year=True)
    if name == Name.TIME:
        return time_words(value, "en").removeprefix("at ").removeprefix("from ")
    if name == Name.PLACE:
        return f"{shop.towns[value]}, {value}" if value in shop.towns else str(value)
    if name == Name.COVER:
        return COVERS[Cover(value)]
    return f"${value:,}" if name == Name.BUDGET else str(value).capitalize()


def note(name: Name, fact: Fact, shop: Shop) -> str:
    """Why a field is empty although the message says something, or what to know about its value."""
    options = join([value_text(name, _typed(name, option), shop) for option in fact.options], "en", " or ") if fact.why != Why.MONTH else ""
    match fact.why:
        case Why.RANGE:
            return f"The larger number of {' and '.join(value_text(name, _typed(name, option), shop) for option in fact.options)}."
        case Why.SUM:
            return "Adults and children together."
        case Why.CLOSEST:
            return "The closest of our six kinds."
        case Why.OUTSIDE:
            return "Our trucks do not drive there."
        case Why.TWO:
            return f"The message names more than one: {options}."
        case Why.MONTH:
            return "Only the month is known."
        case Why.WEEKDAY:
            return f"This day is a {DAYS[date.fromisoformat(fact.options[0]).weekday()]}, so one of the two is wrong."
        case Why.RELATIVE:
            return "These words can mean different days."
        case Why.ORDER:
            return f"This can mean {options}."
        case Why.OVER:
            return "This day is already over."
    return ""


def _typed(name: Name, option: str) -> str | int:
    return int(option) if name in (Name.GUESTS, Name.BUDGET) else option


# ---------------------------------------------------------------- marked words


def _marks(draft: Draft | None) -> list[tuple[str, str]]:
    if draft is None:
        return []
    facts = [(name, fact["words"]) for name, fact in draft.facts.items()]
    wishes = [(f"wish-{index}", wish["words"]) for index, wish in enumerate(draft.wishes)]
    return [*facts, *wishes, *((f"unknown-{index}", words) for index, words in enumerate(draft.unknown_wishes))]


def segments(text: str, marks: Iterable[tuple[str, str]]) -> list[dict[str, str]]:
    """The text cut into pieces, each with the fact that it proves. The browser only has to draw them in a row."""
    copy, taken = plain(text), list[tuple[int, int, str]]()
    for name, words in marks:
        pattern = r"\s+".join(re.escape(word) for word in plain(words).split())
        free = (match for match in re.finditer(pattern, copy) if not any(match.start() < end and match.end() > start for start, end, _ in taken))
        if pattern and (match := next(free, None)):
            taken.append((match.start(), match.end(), name))
    result, at = [], 0
    for start, end, name in sorted(taken):
        result += [{"text": text[at:start], "mark": ""}, {"text": text[start:end], "mark": name}]
        at = end
    return [part for part in [*result, {"text": text[at:], "mark": ""}] if part["text"]]
