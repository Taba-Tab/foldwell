"""The owner changes numbers, words, towns and trucks. Every change counts for new quotes and is written into the history."""

import re
from collections.abc import Mapping
from dataclasses import replace
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, func, select

from app.core.clock import clock_text, first_saturday
from app.core.errors import AppError, not_found
from app.data.places import between, general_plan
from app.domain.prices import dollars
from app.domain.sheets import number
from app.models import DrivingTime, EventIdea, Order, OrderState, PriceRule, Setting, Stop, StopState, Trip, Truck, Zone
from app.schemas.plans import Answers
from app.services.activity import history_of_all
from app.services.addresses import free_slug, path_of
from app.services.catalog import WAREHOUSE
from app.services.company_settings import FACTS, NORMAL, PRICE_FACTS, TYPES, Fact, Terms, convert
from app.services.context import Context
from app.services.plans import draw_event, look_at

# One page of the settings, with the sections on it
PARTS = {
    "prices": ("Prices", ("prices",)),
    "booking": ("Booking", ("booking", "cancel")),
    "drawing": ("Drawing", ("planning",)),
    "trucks": ("Trucks", ("trucks",)),
    "company": ("Company", ("business",)),
}
ALL_FACTS: dict[str, Fact] = {f"prices.{code}": fact for code, fact in PRICE_FACTS.items()} | FACTS
CLOCK = "trucks.start_minute"
KINDS = {CLOCK: "time", "business.email": "email", "business.phone": "tel"}
PATTERNS = {
    "business.email": (r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", "This does not look like an email address."),
    "business.phone": (r"[0-9+() .x-]{7,40}", "At least seven digits, for example (619) 555-0142."),
}
LONGEST = 80
OVER = (OrderState.CLOSED, OrderState.EXPIRED, OrderState.CANCELLED)


# ---------------------------------------------------------------- values


def _value(terms: Terms, key: str) -> Any:
    section, _, name = key.partition(".")
    return getattr(getattr(terms, section), name)


def _plain(key: str, value: Any) -> str:
    """The value as it stands in the field."""
    if key == CLOCK:
        return f"{value // 60:02d}:{value % 60:02d}"
    return f"{value:f}" if isinstance(value, Decimal) else f"{value:g}" if isinstance(value, float) else str(value)


def _spoken(key: str, value: Any) -> str:
    """The value as it stands in the history."""
    unit = ALL_FACTS[key].unit
    if key == CLOCK:
        return clock_text(value)
    if unit.startswith("$"):
        return f"{dollars(value)}{unit[1:]}"
    return f"{_plain(key, value)}{unit}" if unit.startswith("%") else f"{_plain(key, value)} {unit}".strip()


def _read(key: str, text: str) -> Any:
    """What somebody typed, with the type of this setting. Raises ValueError with a hint."""
    fact, kind, text = ALL_FACTS[key], TYPES[key], text.strip()
    if kind is str:
        if not 2 <= len(text) <= LONGEST:
            raise ValueError(f"Between 2 and {LONGEST} characters, please.")
        if key in PATTERNS and not re.fullmatch(PATTERNS[key][0], text):
            raise ValueError(PATTERNS[key][1])
        return text
    if key == CLOCK:
        hours, _, minutes = text.partition(":")
        if not (hours.isdigit() and minutes[:2].isdigit() and int(hours) < 24 and int(minutes[:2]) < 60):
            raise ValueError("Please write a time like 07:00.")
        value = Decimal(int(hours) * 60 + int(minutes[:2]))
        if not fact.low <= value <= fact.high:
            raise ValueError(f"Between {clock_text(int(fact.low))} and {clock_text(int(fact.high))}, please.")
        return int(value)
    value = number(text)
    if not fact.low <= value <= fact.high:
        raise ValueError(f"Between {fact.low:g} and {fact.high:g}, please.")
    if kind is int and value != int(value):
        raise ValueError("Please write a whole number.")
    if value != round(value, 3):
        raise ValueError("Three decimals are enough.")
    return convert(key, value)


def _conflicts(terms: Terms) -> dict[str, str]:
    """Values that are fine alone, but not together."""
    booking, planning, found = terms.booking, terms.planning, {}
    if booking.checkout_hold_minutes <= booking.payment_page_minutes:
        found["checkout_hold_minutes"] = f"Must be longer than the {booking.payment_page_minutes} minutes of the payment page."
    if booking.full_payment_days <= booking.balance_due_days:
        found["full_payment_days"] = f"Must be more than {booking.balance_due_days}, or the rest would be due before somebody books."
    if terms.cancel.half_deposit_days > terms.cancel.full_refund_days:
        found["half_deposit_days"] = f"Cannot be earlier than the full refund, {terms.cancel.full_refund_days} days before."
    if planning.round_spacing_min > planning.round_spacing:
        found["round_spacing_min"] = f"Cannot be more than the comfortable {planning.round_spacing:g} ft."
    if planning.long_spacing_min > planning.long_spacing:
        found["long_spacing_min"] = f"Cannot be more than the comfortable {planning.long_spacing:g} ft."
    return found


def with_values(terms: Terms, values: Mapping[str, str]) -> Terms:
    """The settings with these changes. All mistakes are named together."""
    if unknown := [key for key in values if key not in ALL_FACTS]:
        raise not_found(f"setting {unknown[0][:60]}")
    mistakes, read = {}, {}
    for key, text in values.items():
        try:
            read[key] = _read(key, text)
        except ValueError as problem:
            mistakes[key.partition(".")[2]] = str(problem)
    for section in {key.partition(".")[0] for key in read}:
        changes = {key.partition(".")[2]: value for key, value in read.items() if key.startswith(f"{section}.")}
        terms = replace(terms, **{section: replace(getattr(terms, section), **changes)})
    mistakes = mistakes or _conflicts(terms)
    if mistakes:
        raise AppError(422, "wrong_setting", "Please look at the marked fields. Nothing is saved yet.", mistakes)
    return terms


def save(ctx: Context, values: Mapping[str, str]) -> None:
    """Saves only what is different."""
    # Two people who save at the same moment could agree on two values that do not go together. So one waits for the other.
    ctx.db.scalars(select(PriceRule.id).order_by(PriceRule.id).with_for_update()).all()
    ctx.forget_terms()
    old, new = ctx.terms, with_values(ctx.terms, values)
    for key in ALL_FACTS:
        before, after = _value(old, key), _value(new, key)
        if before == after:
            continue
        section, _, name = key.partition(".")
        if section == "prices":
            ctx.db.scalars(select(PriceRule).where(PriceRule.code == name)).one().value = after
        else:
            ctx.db.execute(delete(Setting).where(Setting.key == key))
            if after != _value(NORMAL, key):
                ctx.db.add(Setting(workspace_id=ctx.workspace_id, key=key, value=str(after) if isinstance(after, Decimal) else after))
        ctx.record("setting", None, _label(key), _spoken(key, before), _spoken(key, after))
    ctx.db.flush()
    ctx.forget_terms()


def _label(key: str) -> str:
    label = ALL_FACTS[key].label
    return label[0].lower() + label[1:]


# ---------------------------------------------------------------- the page


def overview(ctx: Context) -> dict[str, Any]:
    open_orders = select(func.count()).select_from(Order).where(Order.state.not_in(OVER))
    return {
        "parts": [
            {"key": key, "name": name, "fields": [_field(ctx.terms, one) for one in ALL_FACTS if one.partition(".")[0] in sections]}
            for key, (name, sections) in PARTS.items()
        ],
        "open_orders": ctx.db.scalar(open_orders) or 0,
        "examples": [[idea.code, idea.slug.replace("-", " ").capitalize()] for idea in ctx.db.scalars(select(EventIdea).order_by(EventIdea.position))],
        "towns": [_town(ctx, zone) for zone in ctx.db.scalars(select(Zone).order_by(Zone.position, Zone.id))],
        "trucks": [
            {"id": truck.id, "name": truck.name, "volume": truck.volume_cuft, "weight": truck.weight_lb, "is_active": truck.is_active}
            for truck in ctx.db.scalars(select(Truck).order_by(Truck.position, Truck.id))
        ],
        "history": history_of_all(ctx, "setting", 20),
    }  # fmt: skip


def _field(terms: Terms, key: str) -> dict[str, Any]:
    fact, kind = ALL_FACTS[key], TYPES[key]
    return {
        "key": key, "name": key.partition(".")[2], "section": key.partition(".")[0], "label": fact.label, "unit": fact.unit, "help": fact.help,
        "kind": KINDS.get(key, "text" if kind is str else "number"), "is_whole": kind is int, "low": fact.low, "high": fact.high,
        "value": _plain(key, _value(terms, key)), "normal": _plain(key, _value(NORMAL, key)),
    }  # fmt: skip


def _town(ctx: Context, zone: Zone) -> dict[str, Any]:
    return {
        "id": zone.id, "code": zone.code, "name": zone.name, "zips": zone.zips, "price": str(zone.price), "minutes": zone.drive_minutes,
        "path": path_of(ctx, zone),
    }  # fmt: skip


def example(ctx: Context, values: Mapping[str, str], idea_code: str) -> dict[str, Any]:
    """What the changes would do to one event, before anybody saves them."""
    trial = with_values(ctx.terms, values)
    idea = ctx.db.scalar(select(EventIdea).where(EventIdea.code == idea_code))
    if idea is None:
        raise not_found("example")
    answers = Answers.model_validate(idea.answers | {"event_date": first_saturday(ctx.today)})
    out = {}
    for name, terms in (("now", ctx.terms), ("then", trial)):
        ctx.terms = terms
        plan = look_at(ctx, draw_event(ctx, answers), ways=False)
        out[name] = {
            "total": str(plan.price.total), "deposit": str(plan.price.deposit), "tent": plan.tent, "size": plan.size, "words": plan.words,
            "document": plan.document, "problems": [problem.message for problem in plan.problems],
        }  # fmt: skip
    return out


# ---------------------------------------------------------------- towns


def get_town(ctx: Context, town_id: int) -> Zone:
    zone = ctx.db.scalar(select(Zone).where(Zone.id == town_id).with_for_update())
    if zone is None:
        raise not_found("town")
    return zone


def _check_town(ctx: Context, name: str, zips: list[str], own: int = 0) -> None:
    others = list(ctx.db.scalars(select(Zone).where(Zone.id != own)))
    if any(other.name.lower() == name.lower() for other in others):
        raise AppError(409, "known_town", f"{name} is on the list already.", {"name": "On the list already."})
    for other in others:
        if taken := [code for code in zips if code in other.zips]:
            words = f"{taken[0]} belongs to {other.name}. A ZIP code can have one delivery price only."
            raise AppError(409, "taken_zip", words, {"zips": words})


def add_town(ctx: Context, name: str, zips: list[str], price: Decimal, minutes: int) -> Zone:
    """A new town gets its own page at once, with general words that the owner can change."""
    ctx.db.scalars(select(Zone.id).order_by(Zone.id).with_for_update()).all()
    if not zips:
        raise AppError(422, "no_zip", "We find the town by its ZIP code.", {"zips": "At least one, please."})
    _check_town(ctx, name, zips)
    others = list(ctx.db.scalars(select(Zone)))
    slug = free_slug(name, {word for other in others for word in (other.slug, other.code)})
    zone = Zone(
        workspace_id=ctx.workspace_id, code=slug, slug=slug, name=name, zips=zips, price=price, drive_minutes=minutes, plan=general_plan(),
        position=max((other.position for other in others), default=0) + 1,
    )  # fmt: skip
    ctx.db.add(zone)
    ways = [(WAREHOUSE, minutes)] + [(other.code, between(other.drive_minutes, minutes)) for other in others]
    ctx.db.add_all(DrivingTime(workspace_id=ctx.workspace_id, start=start, goal=slug, minutes=time) for start, time in ways)
    ctx.record("setting", None, f"town added: {name}", "", f"{', '.join(zips)}, {dollars(price)}, {minutes} minutes")
    ctx.db.flush()
    return zone


def change_town(ctx: Context, zone: Zone, name: str, zips: list[str], price: Decimal, minutes: int) -> None:
    """Without a ZIP code the town leaves the website and gets no new orders. Its old orders stay as they are."""
    _check_town(ctx, name, zips, zone.id)
    changes = [
        ("name", zone.name, name), ("ZIP codes", ", ".join(zone.zips) or "none", ", ".join(zips) or "none"),
        ("delivery price", dollars(zone.price), dollars(price)), ("minutes to drive", str(zone.drive_minutes), str(minutes)),
    ]  # fmt: skip
    for label, old, new in changes:
        if old != new:
            ctx.record("setting", None, f"{label} of {zone.name}", old, new)
    if minutes != zone.drive_minutes:
        _drive_again(ctx, zone, minutes)
    zone.name, zone.zips, zone.price, zone.drive_minutes = name, zips, price, minutes
    ctx.db.flush()


def _drive_again(ctx: Context, zone: Zone, minutes: int) -> None:
    """The way from the warehouse, and every way that was only an estimate from it. Short ways that somebody has measured stay."""
    known = {other.code: other.drive_minutes for other in ctx.db.scalars(select(Zone))}
    for way in ctx.db.scalars(select(DrivingTime).where((DrivingTime.start == zone.code) | (DrivingTime.goal == zone.code))):
        other = way.goal if way.start == zone.code else way.start
        if other == WAREHOUSE:
            way.minutes = minutes
        elif way.minutes == between(known[other], zone.drive_minutes):
            way.minutes = between(known[other], minutes)


# ---------------------------------------------------------------- trucks


def get_truck(ctx: Context, truck_id: int) -> Truck:
    # Everybody who moves a stop waits for all trucks, so nobody can load a truck that is being taken away.
    trucks = {truck.id: truck for truck in ctx.db.scalars(select(Truck).order_by(Truck.id).with_for_update())}
    if truck_id not in trucks:
        raise not_found("truck")
    return trucks[truck_id]


def _check_truck(ctx: Context, name: str, own: int = 0) -> None:
    if ctx.db.scalar(select(Truck.id).where(func.lower(Truck.name) == name.lower(), Truck.id != own)):
        raise AppError(409, "known_truck", f"There is a truck called {name} already.", {"name": "Another truck has this name."})


def add_truck(ctx: Context, name: str, volume: int, weight: int) -> Truck:
    _check_truck(ctx, name)
    last = ctx.db.scalar(select(func.max(Truck.position))) or 0
    truck = Truck(workspace_id=ctx.workspace_id, name=name, volume_cuft=volume, weight_lb=weight, position=last + 1)
    ctx.db.add(truck)
    ctx.record("setting", None, f"truck added: {name}", "", f"{volume:,} cu ft, {weight:,} lb")
    ctx.db.flush()
    return truck


def change_truck(ctx: Context, truck: Truck, name: str, volume: int, weight: int, is_active: bool) -> None:
    _check_truck(ctx, name, truck.id)
    if truck.is_active and not is_active:
        _may_leave(ctx, truck)
    changes = [
        ("name", truck.name, name), ("room", f"{truck.volume_cuft:,} cu ft", f"{volume:,} cu ft"),
        ("weight", f"{truck.weight_lb:,} lb", f"{weight:,} lb"), ("state", _in_use(truck.is_active), _in_use(is_active)),
    ]  # fmt: skip
    for label, old, new in changes:
        if old != new:
            ctx.record("setting", None, f"{label} of the truck {truck.name}", old, new)
    truck.name, truck.volume_cuft, truck.weight_lb, truck.is_active = name, volume, weight, is_active
    ctx.db.flush()


def _in_use(is_active: bool) -> str:
    return "in use" if is_active else "not in use"


def _may_leave(ctx: Context, truck: Truck) -> None:
    on_it = select(func.count()).select_from(Stop).join(Trip, Trip.id == Stop.trip_id)
    stops = ctx.db.scalar(on_it.where(Trip.truck_id == truck.id, Trip.day >= ctx.today, Stop.state.not_in([StopState.CANCELLED, StopState.DONE]))) or 0
    if stops:
        words = "1 stop is" if stops == 1 else f"{stops} stops are"
        raise AppError(409, "truck_is_loaded", f"{words} still planned for {truck.name}. Move them to another truck first.")
    if not ctx.db.scalar(select(func.count()).select_from(Truck).where(Truck.is_active, Truck.id != truck.id)):
        raise AppError(409, "last_truck", "This is the last truck. Without it nothing can be delivered.")
