"""From a drawing to a price. The only way to a price in the whole app."""

from collections.abc import Mapping
from dataclasses import dataclass, fields, replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from app.domain.planning.rules import TENTS
from app.domain.prices import ZERO, Price, PriceRequest, PriceRules, calculate, deposit, usual_days
from app.domain.stock_days import Use
from app.models import Zone
from app.schemas.plans import HARD_GROUND, LineOut, PlanDocument, PriceOut
from app.services.catalog import load_catalog, zone_for
from app.services.company_settings import with_agreed
from app.services.context import Context
from app.services.stock import uses_for

LONGEST_AHEAD = 550  # days


@dataclass(frozen=True, slots=True)
class Quote:
    """Everything that follows from one drawing."""

    counts: dict[str, int]
    price: Price
    uses: list[Use]
    zone: Zone | None
    delivery_day: date
    pickup_day: date
    deposit: Decimal
    pay_all_now: bool
    rules: PriceRules
    prices: dict[str, tuple[Decimal, Decimal]]
    delivery_price: Decimal | None

    @property
    def total(self) -> Decimal:
        return self.price.total


def days_of(document: PlanDocument) -> tuple[date, date]:
    """Delivery the day before and pickup the day after, or in the same night, or on the days the customer chose."""
    answers = document.answers
    delivery, pickup = usual_days(answers.event_date)
    if answers.options.late_pickup:
        pickup = answers.event_date
    return answers.delivery_day or delivery, answers.pickup_day or pickup


def tent_sqft(counts: Mapping[str, int]) -> int:
    return sum(width * length * counts.get(f"tent-{size}", 0) for size, (width, length) in TENTS.items())


def quote_for(ctx: Context, document: PlanDocument, discount_percent: Decimal = ZERO, agreed: Mapping[str, Any] | None = None) -> Quote:
    """The price of a drawing. `agreed` is the stored price of an order: what was agreed there stays as it was."""
    catalog, terms, answers = load_catalog(ctx), ctx.terms, document.answers
    counts = catalog.count(document, agreed["items"] if agreed else ())
    zone = zone_for(ctx, answers.zip)
    items, rules, delivery_price = catalog.priced, terms.prices, zone.price if zone else None
    if agreed:
        items = items | {code: replace(items[code], price=Decimal(a), setup_price=Decimal(b)) for code, (a, b) in agreed["items"].items() if code in items}
        rules = PriceRules(**{name: Decimal(value) for name, value in agreed["rules"].items()})
        if zone and agreed["zone"] == zone.name:
            delivery_price = Decimal(agreed["zone_price"])
        terms = with_agreed(terms, agreed["terms"])
    delivery_day, pickup_day = days_of(document)
    request = PriceRequest(
        counts=counts,
        event_date=answers.event_date,
        delivery_day=delivery_day,
        pickup_day=pickup_day,
        tent_sqft=tent_sqft(counts),
        on_weights=answers.ground in HARD_GROUND,
        delivery_name=zone.name if zone else "",
        delivery_price=delivery_price,
        set_up_furniture=answers.options.set_up_furniture,
        exact_window=answers.options.exact_window,
        late_pickup=answers.options.late_pickup,
        waiver=answers.options.waiver,
        discount_percent=discount_percent,
    )
    price = calculate(request, items, rules)
    days_left = (answers.event_date - ctx.today).days
    return Quote(
        counts=counts,
        price=price,
        uses=uses_for(ctx, counts, delivery_day, pickup_day),
        zone=zone,
        delivery_day=delivery_day,
        pickup_day=pickup_day,
        deposit=deposit(price.total, days_left, terms.booking.deposit_percent, terms.booking.full_payment_days),
        pay_all_now=days_left < terms.booking.full_payment_days,
        rules=rules,
        prices={code: (items[code].price, items[code].setup_price) for code in counts},
        delivery_price=delivery_price,
    )


def stored_price(quote: Quote) -> dict[str, Any]:
    """The price as it is kept in an order, together with every number that made it."""
    return price_out(quote).model_dump(mode="json") | {
        "rules": {field.name: str(getattr(quote.rules, field.name)) for field in fields(quote.rules)},
        "items": {code: [str(price), str(setup)] for code, (price, setup) in quote.prices.items()},
        "zone_price": str(quote.delivery_price),
    }


def price_out(quote: Quote) -> PriceOut:
    lines = [LineOut(**{name: getattr(line, name) for name in LineOut.model_fields}) for line in quote.price.lines]
    return PriceOut(
        lines=lines, before_tax=quote.price.before_tax, tax=quote.price.tax, total=quote.total, deposit=quote.deposit, pay_all_now=quote.pay_all_now,
        delivery_known=quote.zone is not None, zone=quote.zone.name if quote.zone else "",
    )  # fmt: skip


def date_problem(ctx: Context, document: PlanDocument) -> str:
    """Why this day cannot be booked, or nothing."""
    delivery_day, _ = days_of(document)
    if delivery_day <= ctx.today:
        return "This is very soon. We need one full day before the delivery. Please call us, and we will see what is possible."
    if document.answers.event_date > ctx.today + timedelta(days=LONGEST_AHEAD):
        return "We take bookings for the next 18 months. Please choose an earlier day."
    return ""
