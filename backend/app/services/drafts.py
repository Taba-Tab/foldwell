"""From a customer's message to a prepared draft: who reads it, what may stay of it, and the event as a drawing.

Every reader goes through the same check. A draft is a suggestion for a person in the office. It changes nothing else.
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

from sqlalchemy import select

from app.adapters.assistant import SimpleRules
from app.core.clock import first_saturday
from app.core.errors import CompanyGone
from app.domain.planning.extras import Extra, seating_for, with_extras
from app.domain.planning.rules import FEWEST_GUESTS, MOST_GUESTS, Cover, EventKind
from app.domain.reading.evidence import Checked, check
from app.domain.reading.facts import Fact, Name, Reading, Shop, Why, Wish
from app.domain.reading.hide import Hidden, hide
from app.domain.reading.reply import prepared_reply
from app.jobs.queue import enqueue, handles
from app.models import Draft, Inquiry, Job
from app.schemas.plans import Answers, Ground, PieceModel, PlanDocument
from app.services.assistant import Called, ask
from app.services.catalog import load_catalog, zones
from app.services.context import Context, work_for
from app.services.plans import draw_event

WAITING, READY, FAILED = "waiting", "ready", "failed"
SAMPLE = "Written sample"
SIMPLE = SimpleRules()
# No truck drives to this ZIP code, so the price comes without a delivery and says so.
NO_ZIP = "00000"


def shop_of(ctx: Context) -> Shop:
    items = {code: item.name for code, item in load_catalog(ctx).items.items() if item.is_active}
    return Shop(items, {code: zone.name for zone in zones(ctx) for code in zone.zips})


def text_of(inquiry: Inquiry) -> str:
    return f"{inquiry.subject}\n{inquiry.body}" if inquiry.subject else inquiry.body


def draft_of(ctx: Context, inquiry: Inquiry) -> Draft | None:
    return ctx.db.scalar(select(Draft).where(Draft.inquiry_id == inquiry.id).order_by(Draft.id.desc()).limit(1))


# ---------------------------------------------------------------- reading


def ask_for_draft(ctx: Context, inquiry: Inquiry, only_rules: bool = False) -> None:
    inquiry.draft_state = WAITING
    ctx.db.flush()
    enqueue(ctx.db, "read_message", ctx.workspace_id, inquiry_id=inquiry.id, only_rules=only_rules)


@handles("read_message")
def read_message(job: Job) -> None:
    """Reads, closes the transaction, asks, and saves in a second transaction. So nothing is locked while somebody thinks."""
    with work_for(job.workspace_id) as ctx:
        inquiry = ctx.db.get(Inquiry, (ctx.workspace_id, job.data["inquiry_id"]))
        if inquiry is None or inquiry.draft_state != WAITING:
            return
        hidden, shop, today = hide(text_of(inquiry), inquiry.name), shop_of(ctx), ctx.today
    try:
        # When this job runs a second time, it never pays for a second call.
        called = None if job.data["only_rules"] or job.tries > 1 else ask("message", hidden.text, lambda reader: reader.read(hidden.text, today, shop))
        reading, provider, label = _best(called, hidden, today, shop)
        checked = check(reading, hidden.text, today, shop)
        with work_for(job.workspace_id) as ctx:
            inquiry = ctx.db.get_one(Inquiry, (ctx.workspace_id, job.data["inquiry_id"]), with_for_update=True)
            if called:
                called.record(ctx)
            save_draft(ctx, inquiry, checked, hidden, provider, label)
    except CompanyGone:
        raise
    except Exception:
        with work_for(job.workspace_id) as ctx:
            ctx.db.get_one(Inquiry, (ctx.workspace_id, job.data["inquiry_id"])).draft_state = FAILED
        raise


def _best(called: Called[Reading] | None, hidden: Hidden, today: date, shop: Shop) -> tuple[Reading, str, str]:
    """The answer of the assistant, or the simple rules when there is none. The label says honestly who has read the message."""
    if called and called.result:
        return called.result, called.assistant.name, called.assistant.label
    reading, _ = SIMPLE.read(hidden.text, today, shop)
    if called is None:
        return reading, SIMPLE.name, SIMPLE.label
    reason = "the limit of this month is reached" if called.outcome == "limit" else "the assistant gave no usable answer"
    return reading, SIMPLE.name, f"{SIMPLE.label}, because {reason}"


def save_draft(ctx: Context, inquiry: Inquiry, checked: Checked, hidden: Hidden, provider: str, label: str) -> Draft:
    reading, back = checked.reading, hidden.back
    facts = {
        name: replace(fact, words=back(fact.words), value=back(fact.value) if isinstance(fact.value, str) else fact.value)
        for name, fact in reading.facts.items()
    }
    wishes = [replace(wish, words=back(wish.words)) for wish in reading.wishes]
    reading = replace(reading, facts=facts, wishes=wishes, questions=[back(words) for words in reading.questions])
    draft = Draft(
        workspace_id=ctx.workspace_id,
        inquiry_id=inquiry.id,
        provider=provider,
        label=label,
        facts={name: {"value": fact.value, "words": fact.words, "why": fact.why, "options": list(fact.options)} for name, fact in facts.items()},
        wishes=[{"words": wish.words, "code": wish.code, "quantity": wish.quantity, "wanted": wish.wanted} for wish in wishes if wish.code],
        unknown_wishes=[wish.words for wish in wishes if not wish.code and wish.wanted],
        questions=reading.questions,
        thrown_away=[{"name": thrown.name, "value": thrown.value, "words": back(thrown.words), "reason": thrown.reason} for thrown in checked.thrown],
        reply="",
        corrections={},
        created_at=ctx.now,
    )
    inquiry.language, inquiry.draft_state = reading.language, READY
    draft.reply = prepared_reply(known(inquiry, draft), shop_of(ctx))
    ctx.db.add(draft)
    ctx.db.flush()
    return draft


# ---------------------------------------------------------------- what is known now


def known(inquiry: Inquiry, draft: Draft | None) -> Reading:
    """The facts of the message, on top of them what a visitor has already filled in, and on top of all what a person has corrected."""
    facts: dict[Name, Fact] = {}
    if draft:
        facts = {Name(name): Fact(fact["value"], fact["words"], Why(fact["why"]), tuple(fact["options"])) for name, fact in draft.facts.items()}
    facts |= {name: Fact(value, "") for name, value in from_planner(inquiry).items()}
    for name, value in (draft.corrections if draft else {}).items():
        facts[Name(name)] = Fact(value, "")
    wishes = [Wish(wish["words"], wish["code"], wish["quantity"], wish["wanted"]) for wish in draft.wishes] if draft else []
    wishes += [Wish(words) for words in draft.unknown_wishes] if draft else []
    return Reading(inquiry.language, facts, wishes, list(draft.questions) if draft else [])


def from_planner(inquiry: Inquiry) -> dict[Name, str | int]:
    """The answers of somebody who came from the planner, for example because the event is too large for it."""
    names = {Name.KIND: "kind", Name.GUESTS: "guests", Name.DATE: "event_date", Name.PLACE: "zip", Name.GROUND: "ground", Name.COVER: "cover"}
    return {name: inquiry.answers[key] for name, key in names.items() if inquiry.answers.get(key)}


# ---------------------------------------------------------------- the drawing


@dataclass(frozen=True, slots=True)
class DrawnEvent:
    document: PlanDocument
    usual: list[Name]  # facts that nobody has said, so that a usual value stands on the drawing
    left_out: list[str]  # wishes without a free place, as names


def draw_message(ctx: Context, reading: Reading, shop: Shop) -> DrawnEvent | None:
    """The normal planner draws what is known. Without kind and number of guests there is nothing to draw."""
    kind, guests = reading.value(Name.KIND), reading.value(Name.GUESTS)
    if not kind or not isinstance(guests, int) or not FEWEST_GUESTS <= guests <= MOST_GUESTS:
        return None
    day, zip_code = reading.value(Name.DATE), zip_of(reading, shop)
    extras = _extras(reading.wishes)
    answers = Answers(
        kind=EventKind(str(kind)),
        guests=guests,
        event_date=date.fromisoformat(str(day)) if day else first_saturday(ctx.today),
        zip=zip_code or NO_ZIP,
        cover=Cover(str(reading.value(Name.COVER) or Cover.TENT)),
        seating=seating_for(extras, guests),
        ground=Ground(str(reading.value(Name.GROUND) or Ground.GRASS)),
    )
    document, catalog = draw_event(ctx, answers), load_catalog(ctx)
    pieces, left_out = with_extras(document.drawing(), extras, guests, document.yard(), ctx.terms.planning, catalog.models)
    models = [PieceModel.of(piece) for piece in pieces]
    # Marked as changed by hand, so that another number of guests keeps the wishes on the drawing.
    document = PlanDocument(answers=answers, pieces=models, yard_x=document.yard_x, yard_y=document.yard_y, touched=models != document.pieces)
    usual = [name for name, value in ((Name.DATE, day), (Name.PLACE, zip_code)) if not value]
    return DrawnEvent(document, usual, [catalog.names[code] for code in left_out if code in catalog.names])


def _extras(wishes: Iterable[Wish]) -> list[Extra]:
    return [Extra(wish.code, wish.quantity, wish.wanted) for wish in wishes if wish.code]


def zip_of(reading: Reading, shop: Shop) -> str:
    """The ZIP code of the message, or the first one of a town that we drive to."""
    place = str(reading.value(Name.PLACE) or "")
    return place if place in shop.towns else next((code for code, town in shop.towns.items() if town == place), "")


def corrected(draft: Draft) -> dict[str, Any]:
    """What a person has changed: the value that was read, and the right one."""
    return {name: {"read": draft.facts.get(name, {}).get("value"), "right": value} for name, value in draft.corrections.items()}
