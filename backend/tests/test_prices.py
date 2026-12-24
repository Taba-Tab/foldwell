"""Every price rule alone and together, and thousands of random orders."""

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.data.catalog import ALWAYS_SET_UP, ITEMS
from app.domain.orders import CancelTerms, cancellation
from app.domain.prices import CENT, Price, PricedItem, PriceRequest, PriceRules, calculate, cents, deposit

SATURDAY, WEDNESDAY = date(2027, 6, 12), date(2027, 6, 9)
CATALOG = {
    item.code: PricedItem(i, item.code, item.name, item.group, Decimal(item.price), Decimal(item.setup), item.group in ALWAYS_SET_UP, i)
    for i, item in enumerate(ITEMS)
}
RULES = PriceRules()
WITHOUT_TAX = replace(RULES, tax_percent=Decimal(0))


def price(counts: dict[str, int], day: date = SATURDAY, rules: PriceRules = WITHOUT_TAX, **wishes: object) -> Price:
    days = {"delivery_day": day - timedelta(days=1), "pickup_day": day + timedelta(days=1)}
    return calculate(PriceRequest(counts=counts, event_date=day, **(days | wishes)), CATALOG, rules)


def test_three_days_are_included() -> None:
    assert price({"table-round-60": 10}).total == Decimal(130)


def test_every_further_day_costs_a_quarter_of_the_event_price() -> None:
    longer = price({"table-round-60": 10}, delivery_day=SATURDAY - timedelta(days=1), pickup_day=SATURDAY + timedelta(days=3))
    assert longer.sum_of("days") == 2 * Decimal("32.50")


def test_monday_to_thursday_costs_15_percent_less() -> None:
    assert price({"table-round-60": 10}, WEDNESDAY).total == Decimal("110.50")
    assert price({"table-round-60": 10}, date(2027, 6, 11)).total == Decimal(130)  # Friday


def test_chairs_above_the_first_100_cost_10_percent_less() -> None:
    assert price({"chair-resin": 100}).total == Decimal(400)
    assert price({"chair-resin": 120}).total == Decimal(400) + 20 * Decimal("3.60")
    line = price({"chair-resin": 120}).lines[0]
    assert "first 100" in line.rule


def test_weights_cost_extra_on_asphalt() -> None:
    assert price({"tent-40x60": 1}, tent_sqft=2400, on_weights=True).sum_of("weights") == Decimal("432.00")
    assert price({"tent-40x60": 1}, tent_sqft=2400).sum_of("weights") == 0


def test_setting_up_tables_and_chairs_is_an_option_but_tents_are_always_set_up() -> None:
    both = price({"tent-40x60": 1, "table-round-60": 10, "chair-resin": 80}, set_up_furniture=True)
    assert both.sum_of("setup") == 10 * Decimal("2.50") + 80


def test_extras_and_delivery() -> None:
    wishes = {"delivery_price": Decimal(140), "delivery_name": "Encinitas", "exact_window": True, "late_pickup": True, "waiver": True}
    whole = price({"table-round-60": 100}, **wishes)
    assert (whole.sum_of("delivery"), whole.sum_of("window"), whole.sum_of("late"), whole.sum_of("waiver")) == (140, 85, 140, 104)


def test_outside_the_area_there_is_no_delivery_line_that_could_be_mistaken_for_free() -> None:
    assert not [line for line in price({"table-round-60": 1}).lines if line.kind == "delivery"]


def test_the_discount_covers_everything_before_tax() -> None:
    whole = price({"table-round-60": 100}, delivery_price=Decimal(100), discount_percent=Decimal(10), rules=RULES)
    assert whole.sum_of("discount") == Decimal(-140)
    assert whole.tax == cents(Decimal(1260) * Decimal("0.0775"))


def test_a_changed_price_list_does_not_change_the_arithmetic() -> None:
    odd = replace(CATALOG["chair-resin"], price=Decimal("3.33"))
    whole = calculate(
        PriceRequest({"chair-resin": 133}, SATURDAY, SATURDAY, SATURDAY), {"chair-resin": odd}, replace(RULES, more_chairs_percent=Decimal("12.5"))
    )
    assert whole.total == sum(line.amount for line in whole.lines)


@pytest.mark.parametrize(("days", "expected"), [(200, "400.00"), (14, "400.00"), (13, "1000.00"), (0, "1000.00")])
def test_the_deposit_is_40_percent_or_everything_shortly_before_the_event(days: int, expected: str) -> None:
    assert deposit(Decimal(1000), days, Decimal(40), 14) == Decimal(expected)


@pytest.mark.parametrize(("days", "refund"), [(30, 400), (29, 200), (14, 200), (13, 0), (0, 0)])
def test_the_terms_of_a_cancellation(days: int, refund: int) -> None:
    result = cancellation(Decimal(1000), Decimal(400), Decimal(40), days, CancelTerms())
    assert result.refund == refund and result.refund + result.kept == 400


# ---------------------------------------------------------------- random orders

counts = st.dictionaries(st.sampled_from(sorted(CATALOG)), st.integers(1, 300), min_size=1, max_size=12)
requests = st.builds(
    PriceRequest,
    counts=counts,
    event_date=st.dates(date(2027, 1, 1), date(2028, 12, 31)),
    delivery_day=st.just(date(2027, 1, 1)),
    pickup_day=st.just(date(2027, 1, 1)),
    tent_sqft=st.integers(0, 9600),
    on_weights=st.booleans(),
    delivery_name=st.just("Encinitas"),
    delivery_price=st.none() | st.decimals(0, 500, places=2),
    set_up_furniture=st.booleans(),
    exact_window=st.booleans(),
    late_pickup=st.booleans(),
    waiver=st.booleans(),
    discount_percent=st.decimals(0, 40, places=1),
)
before, after = st.integers(0, 5), st.integers(0, 9)


def with_days(request: PriceRequest, early: int, late: int) -> PriceRequest:
    return replace(request, delivery_day=request.event_date - timedelta(days=early), pickup_day=request.event_date + timedelta(days=late))


@settings(max_examples=2500, deadline=None)
@given(requests, before, after)
def test_the_lines_add_up_to_the_total_and_are_exact_cents(request: PriceRequest, early: int, late: int) -> None:
    whole = calculate(with_days(request, early, late), CATALOG, RULES)
    assert whole.total == sum(line.amount for line in whole.lines)
    assert all(line.amount == line.amount.quantize(CENT) for line in whole.lines)
    assert whole.total == whole.before_tax + whole.tax and whole.total > 0


@settings(max_examples=2500, deadline=None)
@given(requests, before, after, st.sampled_from(sorted(CATALOG)), st.integers(1, 30))
def test_more_pieces_never_cost_less(request: PriceRequest, early: int, late: int, code: str, more: int) -> None:
    small = with_days(request, early, late)
    large = replace(small, counts=dict(small.counts) | {code: small.counts.get(code, 0) + more})
    assert calculate(large, CATALOG, RULES).total >= calculate(small, CATALOG, RULES).total


@settings(max_examples=2500, deadline=None)
@given(requests, before, after, st.integers(1, 5))
def test_more_days_never_cost_less(request: PriceRequest, early: int, late: int, more: int) -> None:
    short = calculate(with_days(request, early, late), CATALOG, RULES).total
    assert calculate(with_days(request, early + more, late), CATALOG, RULES).total >= short
    assert calculate(with_days(request, early, late + more), CATALOG, RULES).total >= short
