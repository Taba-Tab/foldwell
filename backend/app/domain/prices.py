"""Calculates the price of an event. There is no other place where prices are made.

Every line is rounded to cents, and the total is the sum of the lines. So what a customer adds up on the screen is always
what they pay. Each line says which rule made it.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
ZERO = Decimal(0)


def cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, ROUND_HALF_UP)


def dollars(value: Decimal) -> str:
    """$1,234.50, and -$20.00 for less than nothing."""
    return f"{'-' if value < 0 else ''}${abs(cents(value)):,.2f}"


def percent(value: Decimal) -> str:
    return f"{value.normalize():f}%"


@dataclass(frozen=True, slots=True)
class PriceRules:
    """The owner changes these numbers in the settings. A change counts for new quotes only."""

    included_days: Decimal = Decimal(3)
    extra_day_percent: Decimal = Decimal(25)
    weekday_percent: Decimal = Decimal(15)
    chairs_at_full_price: Decimal = Decimal(100)
    more_chairs_percent: Decimal = Decimal(10)
    weights_per_sqft: Decimal = Decimal("0.18")
    exact_window: Decimal = Decimal(85)
    late_pickup: Decimal = Decimal(140)
    waiver_percent: Decimal = Decimal(8)
    tax_percent: Decimal = Decimal("7.75")
    office_discount_max: Decimal = Decimal(15)


@dataclass(frozen=True, slots=True)
class PricedItem:
    id: int
    code: str
    name: str
    group: str
    price: Decimal
    setup_price: Decimal = ZERO
    setup_included: bool = False
    position: int = 0


@dataclass(frozen=True, slots=True)
class PriceRequest:
    counts: Mapping[str, int]
    event_date: date
    delivery_day: date
    pickup_day: date
    tent_sqft: int = 0
    on_weights: bool = False  # asphalt or concrete, where no stake can be driven in
    delivery_name: str = ""
    delivery_price: Decimal | None = None  # None: outside the area, or no ZIP code yet
    set_up_furniture: bool = False
    exact_window: bool = False
    late_pickup: bool = False
    waiver: bool = False
    discount_percent: Decimal = ZERO


@dataclass(frozen=True, slots=True)
class Line:
    kind: str
    code: str
    name: str
    quantity: int
    unit_price: Decimal
    amount: Decimal
    rule: str = ""
    item_id: int | None = None


@dataclass(frozen=True, slots=True)
class Price:
    lines: list[Line] = field(default_factory=list)

    def sum_of(self, *kinds: str) -> Decimal:
        return sum((line.amount for line in self.lines if line.kind in kinds), ZERO)

    @property
    def event_price(self) -> Decimal:
        """Rental of the pieces for the included days."""
        return self.sum_of("item", "weekday")

    @property
    def before_tax(self) -> Decimal:
        return sum((line.amount for line in self.lines if line.kind != "tax"), ZERO)

    @property
    def tax(self) -> Decimal:
        return self.sum_of("tax")

    @property
    def total(self) -> Decimal:
        return sum((line.amount for line in self.lines), ZERO)


def rental_days(delivery_day: date, pickup_day: date) -> int:
    return (pickup_day - delivery_day).days + 1


def usual_days(event_date: date) -> tuple[date, date]:
    """Delivery the day before, pickup the day after. That is what the event price covers."""
    return event_date - timedelta(days=1), event_date + timedelta(days=1)


def item_line(item: PricedItem, quantity: int, rules: PriceRules) -> Line:
    full = quantity if item.group != "chairs" else min(quantity, int(rules.chairs_at_full_price))
    reduced = quantity - full
    if not reduced or not rules.more_chairs_percent:
        return Line("item", item.code, item.name, quantity, item.price, cents(item.price * quantity), "", item.id)
    lower = cents(item.price * (100 - rules.more_chairs_percent) / 100)
    rule = f"The first {full} at {dollars(item.price)}, {reduced} more at {dollars(lower)}"
    return Line("item", item.code, item.name, quantity, item.price, cents(item.price * full + lower * reduced), rule, item.id)


def calculate(wanted: PriceRequest, items: Mapping[str, PricedItem], rules: PriceRules) -> Price:
    """The complete price. Unknown item codes are an error of the program, not of the customer."""
    chosen = sorted(((items[code], quantity) for code, quantity in wanted.counts.items() if quantity > 0), key=lambda pair: pair[0].position)
    lines = [item_line(item, quantity, rules) for item, quantity in chosen]
    pieces = sum((line.amount for line in lines), ZERO)

    def add(kind: str, name: str, amount: Decimal, rule: str = "", quantity: int = 1, unit: Decimal | None = None) -> None:
        if amount:
            lines.append(Line(kind, kind, name, quantity, amount if unit is None else unit, amount, rule))

    if wanted.event_date.weekday() < 4:
        reduction = percent(rules.weekday_percent)
        add("weekday", "Monday to Thursday", -cents(pieces * rules.weekday_percent / 100), f"{reduction} less on all pieces")
    event_price = sum((line.amount for line in lines), ZERO)
    extra = rental_days(wanted.delivery_day, wanted.pickup_day) - int(rules.included_days)
    if extra > 0:
        one_day = cents(event_price * rules.extra_day_percent / 100)
        text = f"{int(rules.included_days)} days are included, each further day costs {percent(rules.extra_day_percent)}"
        add("days", "Extra day" if extra == 1 else "Extra days", one_day * extra, text, extra, one_day)
    if wanted.set_up_furniture:
        furniture = [(item, quantity) for item, quantity in chosen if item.setup_price and not item.setup_included]
        count = sum(quantity for _, quantity in furniture)
        amount = sum((item.setup_price * quantity for item, quantity in furniture), ZERO)
        add("setup", "Setting up tables and chairs", cents(amount), f"{count} pieces at their own setup price")
    if wanted.on_weights and wanted.tent_sqft:
        text = f"{wanted.tent_sqft:,} sq ft at {dollars(rules.weights_per_sqft)}. Stakes do not hold in asphalt or concrete"
        add("weights", "Weights instead of stakes", cents(rules.weights_per_sqft * wanted.tent_sqft), text)
    if wanted.delivery_price is not None:
        add("delivery", f"Delivery and pickup, {wanted.delivery_name}", cents(wanted.delivery_price), "Fixed price for this town, both ways")
    if wanted.exact_window:
        add("window", "Exact delivery hour", cents(rules.exact_window), "One hour instead of half a day")
    if wanted.late_pickup:
        add("late", "Pickup after 10 pm", cents(rules.late_pickup), "On the night of the event")
    if wanted.waiver:
        add("waiver", "Damage waiver", cents(event_price * rules.waiver_percent / 100), f"{percent(rules.waiver_percent)} of all pieces")
    if wanted.discount_percent:
        base = sum((line.amount for line in lines), ZERO)
        add("discount", "Discount", -cents(base * wanted.discount_percent / 100), f"{percent(wanted.discount_percent)} from our office")
    taxed = sum((line.amount for line in lines), ZERO)
    add("tax", "Sales tax", cents(taxed * rules.tax_percent / 100), f"{percent(rules.tax_percent)} of {dollars(taxed)}")
    return Price(lines)


def deposit(total: Decimal, days_left: int, deposit_percent: Decimal, full_payment_days: int) -> Decimal:
    """What has to be paid to book. Shortly before the event it is everything."""
    return total if days_left < full_payment_days else cents(total * deposit_percent / 100)
