"""All settings of a company, with their normal values, their limits and a sentence for the owner."""

from collections.abc import Mapping
from dataclasses import dataclass, field, fields, replace
from decimal import Decimal
from typing import Any, get_type_hints

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.orders import CancelTerms
from app.domain.planning.rules import Rules
from app.domain.prices import PriceRules
from app.models import PriceRule, Setting


@dataclass(frozen=True, slots=True)
class BookingTerms:
    deposit_percent: Decimal = Decimal(40)
    full_payment_days: int = 14
    balance_due_days: int = 7
    checkout_hold_minutes: int = 35
    payment_page_minutes: int = 30
    office_hold_days: int = 5
    quote_days: int = 14


@dataclass(frozen=True, slots=True)
class TruckTerms:
    work_minutes: int = 600
    minutes_per_stop: int = 20
    start_minute: int = 420
    usual_crew: int = 2


@dataclass(frozen=True, slots=True)
class Business:
    name: str = "Foldwell"
    phone: str = "(619) 555-0142"
    email: str = "hello@example.com"
    street: str = "2140 Plumb Line Way"
    city: str = "San Diego, CA 92111"
    hours: str = "Monday to Saturday, 8 am to 6 pm"


@dataclass(frozen=True, slots=True)
class Terms:
    planning: Rules = field(default_factory=Rules)
    booking: BookingTerms = field(default_factory=BookingTerms)
    cancel: CancelTerms = field(default_factory=CancelTerms)
    trucks: TruckTerms = field(default_factory=TruckTerms)
    business: Business = field(default_factory=Business)
    prices: PriceRules = field(default_factory=PriceRules)


@dataclass(frozen=True, slots=True)
class Fact:
    """One setting as the owner sees it."""

    label: str
    unit: str = ""
    help: str = ""
    low: float = 0
    high: float = 1000


SECTION_NAMES = {
    "booking": "Booking and payment",
    "cancel": "Cancellation",
    "planning": "Drawing rules",
    "trucks": "Trucks and crew",
    "business": "Company",
}
FACTS: dict[str, Fact] = {
    "booking.deposit_percent": Fact("Deposit", "%", "Part of the total that is paid to book.", 0, 100),
    "booking.full_payment_days": Fact("Everything at once", "days", "If the event is closer than this, the whole total is due at booking.", 0, 120),
    "booking.balance_due_days": Fact("Balance is due", "days", "So many days before delivery.", 0, 90),
    "booking.checkout_hold_minutes": Fact("Hold during checkout", "minutes", "Must be longer than the life of the payment page.", 31, 240),
    "booking.payment_page_minutes": Fact("Payment page is open", "minutes", "Stripe allows 30 minutes to 24 hours.", 30, 1440),
    "booking.office_hold_days": Fact("Longest hold by the office", "days", "", 1, 30),
    "booking.quote_days": Fact("Quotes end after", "days", "A quote does not hold anything.", 1, 90),
    "cancel.full_refund_days": Fact("Full refund until", "days before", "", 0, 365),
    "cancel.half_deposit_days": Fact("Half of the deposit until", "days before", "After this day nothing comes back.", 0, 365),
    "planning.seats_per_table": Fact("Seats per table", "seats", "Round tables of 60 inches and long tables of 8 ft.", 4, 8),
    "planning.round_spacing": Fact("Round tables, comfortable", "ft", "From middle to middle.", 10, 16),
    "planning.round_spacing_min": Fact("Round tables, closest", "ft", "Used by the simple plan.", 9, 14),
    "planning.round_edge": Fact("Round table to the edge of the tent", "ft", "", 4, 8),
    "planning.long_spacing": Fact("Lines of long tables, comfortable", "ft", "", 8, 14),
    "planning.long_spacing_min": Fact("Lines of long tables, closest", "ft", "", 7, 12),
    "planning.long_edge": Fact("Long table to the edge of the tent", "ft", "", 4, 8),
    "planning.tables_in_a_row": Fact("Long tables before a way", "tables", "", 2, 6),
    "planning.way": Fact("Main ways", "ft", "", 3, 8),
    "planning.row_pitch": Fact("Rows of chairs", "ft", "From one row to the next.", 2.5, 5),
    "planning.seat_pitch": Fact("Chairs in a row", "ft", "From one chair to the next.", 1.5, 3),
    "planning.seats_beside_aisle": Fact("Chairs beside an aisle", "chairs", "", 4, 10),
    "planning.aisle": Fact("Aisle between rows", "ft", "", 4, 10),
    "planning.standing_sqft": Fact("Standing guests", "sq ft each", "", 6, 15),
    "planning.dance_sqft_simple": Fact("Dance floor, simple", "sq ft per guest", "", 1, 6),
    "planning.dance_sqft_classic": Fact("Dance floor, classic", "sq ft per guest", "", 1, 6),
    "planning.dance_sqft_full": Fact("Dance floor, full", "sq ft per guest", "", 1, 6),
    "planning.tent_ring": Fact("Free ground around a tent", "ft", "For ropes and stakes.", 3, 12),
    "planning.tent_gap": Fact("Between two tents", "ft", "The fire break used in San Diego.", 10, 30),
    "planning.heater_gap": Fact("Heater to fabric", "ft", "", 5, 30),
    "planning.generator_gap": Fact("Generator to tent", "ft", "", 10, 50),
    "planning.wheelchair_percent": Fact("Wheelchair places", "% of seats", "At least one. The ADA standards ask for 5%.", 5, 50),
    "trucks.work_minutes": Fact("Longest day of a truck", "minutes", "The board warns above this.", 240, 900),
    "trucks.minutes_per_stop": Fact("Time at each stop", "minutes", "Parking, greeting and the signature.", 0, 120),
    "trucks.start_minute": Fact("Trucks leave at", "minutes after midnight", "The plan of a new day begins with this time.", 240, 720),
    "trucks.usual_crew": Fact("People on a truck", "people", "Used while nobody is assigned.", 1, 6),
    "business.name": Fact("Name"),
    "business.phone": Fact("Phone"),
    "business.email": Fact("Email"),
    "business.street": Fact("Street"),
    "business.city": Fact("Town"),
    "business.hours": Fact("Opening hours"),
}
PRICE_FACTS: dict[str, Fact] = {
    "included_days": Fact("Days in the price", "days", "From delivery to pickup.", 1, 14),
    "extra_day_percent": Fact("Each further day", "% of the event price", "", 0, 100),
    "weekday_percent": Fact("Less from Monday to Thursday", "%", "", 0, 60),
    "chairs_at_full_price": Fact("Chairs at full price", "chairs", "The next ones are cheaper.", 0, 1000),
    "more_chairs_percent": Fact("Less for each further chair", "%", "", 0, 60),
    "weights_per_sqft": Fact("Weights instead of stakes", "$ per sq ft of tent", "On asphalt and concrete.", 0, 5),
    "exact_window": Fact("Exact delivery hour", "$", "", 0, 1000),
    "late_pickup": Fact("Pickup after 10 pm", "$", "", 0, 2000),
    "waiver_percent": Fact("Damage waiver", "% of the event price", "", 0, 30),
    "tax_percent": Fact("Sales tax", "%", "7.75% is an example for San Diego County.", 0, 20),
    "office_discount_max": Fact("Largest discount of the office", "%", "Only the owner can give more.", 0, 100),
}


NORMAL = Terms()
# The declared type counts. A distance like 12 may also become 12.5.
TYPES: dict[str, type] = {
    f"{section.name}.{name}": kind for section in fields(Terms) for name, kind in get_type_hints(type(getattr(NORMAL, section.name))).items()
}
# These stay in an order as they were when it was made.
AGREED = {"booking": ("deposit_percent", "full_payment_days", "balance_due_days"), "cancel": ("full_refund_days", "half_deposit_days")}


def agreed_terms(terms: Terms) -> dict[str, Any]:
    """What a new order takes over from the settings of today."""
    values = {name: getattr(getattr(terms, section), name) for section, names in AGREED.items() for name in names}
    return {name: str(value) if isinstance(value, Decimal) else value for name, value in values.items()}


def with_agreed(terms: Terms, agreed: Mapping[str, Any]) -> Terms:
    """The settings of today, but with everything that was promised in an order."""
    sections = {
        section: replace(old, **{name: convert(f"{section}.{name}", agreed[name]) for name in names})
        for section, names in AGREED.items() if (old := getattr(terms, section))
    }  # fmt: skip
    return replace(terms, **sections)


def convert(key: str, value: Any) -> Any:
    """Settings are stored as JSON. Each one gets its own type back."""
    kind = TYPES[key]
    if kind is Decimal:
        text = f"{Decimal(str(value)):f}"
        return Decimal(text.rstrip("0").rstrip(".") if "." in text else text)
    return kind(value)


def load_terms(db: Session) -> Terms:
    stored: dict[str, Any] = {key: value for key, value in db.execute(select(Setting.key, Setting.value))}
    stored |= {f"prices.{code}": value for code, value in db.execute(select(PriceRule.code, PriceRule.value))}
    sections: dict[str, Any] = {}
    for section in fields(Terms):
        normal = getattr(NORMAL, section.name)
        known = {f.name: convert(key, stored[key]) for f in fields(normal) if (key := f"{section.name}.{f.name}") in stored}
        sections[section.name] = replace(normal, **known)
    return Terms(**sections)
