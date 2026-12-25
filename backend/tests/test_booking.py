"""Booking, changing and cancelling orders, and what happens when the number of pieces changes."""

from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.clock import seconds_to
from app.core.errors import AppError
from app.models import Customer, EntryKind, LedgerEntry, Member, Order, OrderLine, OrderState, Refusal, SimulatorPage, StockDay, Stop, StopKind
from app.schemas.plans import Ground
from app.services.booking import Details, book_plan, cancel, cancel_by_customer, cancel_terms, save_details
from app.services.catalog import load_catalog
from app.services.context import SYSTEM, Actor, CompanyFacts, work_in
from app.services.ledger import entries, money_of
from app.services.once import once
from app.services.orders import NotFree, change_order, check_revision, difference, document_of, lines_of, order_by_code, version_of
from app.services.payments import start_payment
from app.services.pricing import quote_for
from app.services.stock import shortages, uses_for
from app.services.stock_changes import LATER, PARTNER, add_partner_pieces, end_change, lacking, send_to_repair, set_owned
from app.services.workspaces import move_clock
from tests.helpers import book, booked, document, get_order, pieces_only, saturday, save_plan, stock_differs
from tests.web import Someone


def test_one_drawing_gives_price_stock_and_list(company: CompanyFacts) -> None:
    """No number is typed twice: lines, reservations and the total come from the same drawing."""
    with work_in(company) as ctx:
        plan = document(saturday(ctx), guests=120)
    code = booked(company, plan)
    with work_in(company) as ctx:
        order = order_by_code(ctx, code)
        quote = quote_for(ctx, plan)
        lines = {line.code: line.quantity for line in lines_of(ctx, order) if line.kind == "item"}
        assert lines == quote.counts and lines["chair-chiavari"] == 120 and lines["table-round-60"] == 15
        assert version_of(ctx, order).total == quote.total == money_of(ctx, order.id).charged
        taken = {row.item_id: row.booked for row in ctx.db.scalars(select(StockDay).where(StockDay.day == order.event_date))}
        assert taken == {load_catalog(ctx).items[item].id: count for item, count in quote.counts.items()}
        assert document_of(version_of(ctx, order)) == plan


def test_delivery_and_pickup_exist_as_soon_as_the_order_is_booked(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        day = saturday(ctx)
    booked(company, pieces_only(day, {"tent-20x20": 1}))
    with work_in(company) as ctx:
        stops = {stop.kind: stop.day for stop in ctx.db.scalars(select(Stop))}
    assert stops == {StopKind.DELIVERY: day - timedelta(days=1), StopKind.PICKUP: day + timedelta(days=1)}


def test_a_typed_email_of_somebody_else_shows_and_changes_nothing(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        ctx.db.add(Customer(workspace_id=ctx.workspace_id, name="Real Person", email="real@example.com", phone="1", created_at=ctx.now))
        code = save_plan(ctx, pieces_only(saturday(ctx), {"heater": 1}))
    order_code = book_plan(company, SYSTEM, code)
    with work_in(company) as ctx:
        order = order_by_code(ctx, order_code, lock=True)
        customer, is_new = save_details(ctx, order, Details("Stranger", "REAL@example.com", "2", "Elsewhere", Ground.GRASS))
        assert not is_new and customer.name == "Real Person" and customer.phone == "1"


def test_other_ground_changes_the_price_before_anything_is_agreed(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        code = save_plan(ctx, pieces_only(saturday(ctx), {"tent-20x20": 1}))
    order_code = book_plan(company, SYSTEM, code)
    with work_in(company) as ctx:
        order = order_by_code(ctx, order_code, lock=True)
        before = version_of(ctx, order).total
        save_details(ctx, order, Details("A", "a@example.com", "1", "Street 1", Ground.CONCRETE))
        assert version_of(ctx, order).total > before and order.version == 1


@pytest.mark.parametrize(("change", "code"), [({"zip": "10001"}, "outside_area"), ({"event_date": 1}, "wrong_day"), ({"event_date": 700}, "wrong_day")])
def test_places_and_days_we_cannot_serve(company: CompanyFacts, change: dict[str, object], code: str) -> None:
    with work_in(company) as ctx:
        day = ctx.today + timedelta(days=change["event_date"]) if "event_date" in change else saturday(ctx)
        plan = save_plan(ctx, pieces_only(day, {"heater": 1}, **({"zip": change["zip"]} if "zip" in change else {})))
    with pytest.raises(AppError) as refused:
        book_plan(company, SYSTEM, plan)
    assert refused.value.code == code


# ---------------------------------------------------------------- changes


def test_a_booked_order_keeps_its_old_prices_after_the_owner_has_changed_them(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        day = saturday(ctx)
    code = booked(company, pieces_only(day, {"heater": 2, "tent-20x20": 1}))
    with work_in(company) as ctx:
        heater, fan = load_catalog(ctx).items["heater"], load_catalog(ctx).items["fan"]
        old_price, heater.price, fan.price = heater.price, heater.price * 3, fan.price * 2
        new_fan = fan.price
    with work_in(company) as ctx:
        order = order_by_code(ctx, code, lock=True)
        change_order(ctx, order, pieces_only(day, {"heater": 4, "tent-20x20": 1, "fan": 1}), "Two more heaters")
        prices = {line.code: line.unit_price for line in lines_of(ctx, order) if line.kind == "item"}
        assert prices["heater"] == old_price and prices["fan"] == new_fan


def test_a_change_moves_stock_and_ledger_together_and_old_versions_stay(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        day = saturday(ctx)
    code = booked(company, pieces_only(day, {"tent-20x20": 1, "table-round-60": 4}))
    for counts in ({"tent-20x20": 1, "table-round-60": 9}, {"tent-20x20": 1, "table-round-60": 2}):
        with work_in(company) as ctx:
            order = order_by_code(ctx, code, lock=True)
            seen = difference(ctx, order, pieces_only(day, counts))
            assert [(item.code, item.new) for item in seen.items] == [("table-round-60", counts["table-round-60"])]
            change_order(ctx, order, pieces_only(day, counts), "Other number of tables")
            assert money_of(ctx, order.id).charged == version_of(ctx, order).total == seen.new_total
    with work_in(company) as ctx:
        order = order_by_code(ctx, code)
        assert order.version == 3
        assert [sum(line.quantity for line in lines_of(ctx, order, number) if line.code == "table-round-60") for number in (1, 2, 3)] == [4, 9, 2]
        kinds = [entry.kind for entry in entries(ctx, order.id) if entry.kind != EntryKind.PAYMENT]
        assert kinds == [EntryKind.CHARGE, EntryKind.CHARGE, EntryKind.CORRECTION]
        assert stock_differs(ctx) == []


def test_a_change_that_is_not_free_changes_nothing(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        day, owned = saturday(ctx), load_catalog(ctx).items["tent-40x80"].owned
    code = booked(company, pieces_only(day, {"heater": 1}))
    booked(company, pieces_only(day, {"tent-40x80": owned}), "first@example.com")
    with pytest.raises(NotFree), work_in(company) as ctx:
        change_order(ctx, order_by_code(ctx, code, lock=True), pieces_only(day, {"heater": 1, "tent-40x80": 1}), "A tent")
    order = get_order(company, code)
    with work_in(company) as ctx:
        assert order.version == 1 and [line.code for line in lines_of(ctx, order) if line.kind == "item"] == ["heater"]
        assert stock_differs(ctx) == []


def test_another_day_moves_the_stock_and_takes_the_order_off_its_truck(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        day = saturday(ctx)
    code = booked(company, pieces_only(day, {"tent-30x30": 1}))
    with work_in(company) as ctx:
        change_order(ctx, order_by_code(ctx, code, lock=True), pieces_only(day + timedelta(days=7), {"tent-30x30": 1}), "One week later")
    with work_in(company) as ctx:
        assert shortages(ctx, uses_for(ctx, {"tent-30x30": load_catalog(ctx).items["tent-30x30"].owned}, day, day)) == []
        assert stock_differs(ctx) == []


def test_the_second_person_sees_what_the_first_one_has_changed(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        day = saturday(ctx)
        ctx.db.add(Member(workspace_id=ctx.workspace_id, name="Office One", email="one@example.com", role="office"))
    code = booked(company, pieces_only(day, {"heater": 1}))
    seen = get_order(company, code).revision
    with work_in(company, Actor("Office One")) as ctx:
        change_order(ctx, order_by_code(ctx, code, lock=True), pieces_only(day, {"heater": 3}), "It gets cold")
    with pytest.raises(AppError) as conflict, work_in(company, Actor("Office Two")) as ctx:
        check_revision(ctx, order_by_code(ctx, code, lock=True), seen)
    assert conflict.value.code == "changed_meanwhile"
    assert conflict.value.details["news"][0]["actor"] == "Office One"
    assert "It gets cold" in conflict.value.details["news"][0]["new"]


# ---------------------------------------------------------------- cancelling


def test_the_customer_gets_exactly_the_amount_that_was_shown(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        day = saturday(ctx)
    code = booked(company, pieces_only(day, {"tent-20x20": 1}))
    with work_in(company) as ctx:
        shown = cancel_terms(ctx, order_by_code(ctx, code)).refund
    # In the meantime the 30 days have passed, so only half of the deposit would come back.
    later = move_clock(company, seconds_to(day - timedelta(days=29)))
    with pytest.raises(AppError) as other:
        cancel_by_customer(later, SYSTEM, code, shown)
    assert other.value.code == "other_amount" and Decimal(other.value.details["refund"]) < shown
    cancel_by_customer(later, SYSTEM, code, Decimal(other.value.details["refund"]))
    assert get_order(later, code).state == OrderState.CANCELLED


def test_the_office_can_make_an_exception(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        day = saturday(ctx, 1)
    code = booked(company, pieces_only(day, {"tent-20x20": 1}))
    with work_in(company) as ctx:
        order = order_by_code(ctx, code, lock=True)
        assert cancel_terms(ctx, order).refund == 0
        paid = money_of(ctx, order.id).paid
        with pytest.raises(AppError, match="at most"):
            cancel(ctx, order, "Wildfire", paid + 1)
        cancel(ctx, order, "Wildfire", paid)
        assert ctx.db.scalars(select(StockDay.booked)).all().count(0) == len(ctx.db.scalars(select(StockDay.booked)).all())


def test_a_cancelled_order_cannot_be_paid_or_changed(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        plan = pieces_only(saturday(ctx), {"heater": 1})
    code = book(company, plan)
    with work_in(company) as ctx:
        cancel(ctx, order_by_code(ctx, code, lock=True))
    with pytest.raises(AppError, match="nothing to pay"):
        start_payment(company, SYSTEM, code)
    with pytest.raises(AppError, match="cannot change"), work_in(company) as ctx:
        change_order(ctx, order_by_code(ctx, code, lock=True), plan, "Again")


# ---------------------------------------------------------------- more or fewer pieces


def test_fewer_pieces_first_lists_every_order_that_would_lose_something(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        day, item = saturday(ctx), load_catalog(ctx).items["tent-40x60"]
    codes = [booked(company, pieces_only(day, {"tent-40x60": 1}), f"c{i}@example.com") for i in range(item.owned)]
    with pytest.raises(AppError) as question, work_in(company) as ctx:
        set_owned(ctx, item.id, item.owned - 1, "One was sold")
    assert question.value.code == "orders_would_lose" and len(question.value.details["orders"]) == len(codes)
    with work_in(company) as ctx:
        assert load_catalog(ctx).items["tent-40x60"].owned == item.owned, "without a decision nothing changes"
        assert set_owned(ctx, item.id, item.owned - 1, "One was sold", PARTNER) == []
        assert lacking(ctx) == [] and stock_differs(ctx) == []
    with work_in(company) as ctx:
        # The partner tent is only there on the days that need it, so nothing is free then.
        assert shortages(ctx, uses_for(ctx, {"tent-40x60": 1}, day, day))


def test_a_repair_with_the_decision_later_stays_on_the_list_until_a_partner_helps(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        day, item = saturday(ctx), load_catalog(ctx).items["chair-chiavari"]
    booked(company, pieces_only(day, {"chair-chiavari": 300}))
    with work_in(company) as ctx:
        lost = item.owned - 300 + 12
        found = send_to_repair(ctx, item.id, lost, ctx.today, day + timedelta(days=30), "Broken legs", LATER)
        assert {lack.missing for lack in found} == {12}
        assert [lack.day for lack in lacking(ctx)] == [lack.day for lack in found]
        add_partner_pieces(ctx, item.id, 12, day - timedelta(days=1), day + timedelta(days=2), "From a colleague")
        assert lacking(ctx) == [] and stock_differs(ctx) == []


def test_a_finished_repair_gives_the_pieces_back(company: CompanyFacts) -> None:
    from app.models import StockChange

    with work_in(company) as ctx:
        day, item = saturday(ctx), load_catalog(ctx).items["generator"]
        send_to_repair(ctx, item.id, item.owned, ctx.today, day + timedelta(days=9), "Oil")
        assert shortages(ctx, uses_for(ctx, {"generator": 1}, day, day))
        end_change(ctx, ctx.db.scalars(select(StockChange.id).where(StockChange.item_id == item.id)).one())
        assert not shortages(ctx, uses_for(ctx, {"generator": 1}, day, day))


def test_pieces_of_a_partner_can_be_booked_on_their_days(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        day, item = saturday(ctx), load_catalog(ctx).items["tent-40x80"]
        plan = pieces_only(day, {"tent-40x80": item.owned + 1})
    with pytest.raises(NotFree):
        book(company, plan)
    with work_in(company) as ctx:
        assert ctx.db.scalars(select(Refusal.wanted)).all() == [item.owned + 1]
        add_partner_pieces(ctx, item.id, 1, day - timedelta(days=1), day + timedelta(days=3), "Partner")
    code = booked(company, plan)
    assert get_order(company, code).state == OrderState.BOOKED


def test_the_same_request_key_gets_the_same_answer(company: CompanyFacts) -> None:
    calls = []

    def work() -> dict[str, object]:
        calls.append(1)
        return {"number": len(calls)}

    for _ in range(3):
        with work_in(company) as ctx:
            assert once(ctx, "test", "key-1", work) == {"number": 1}
    with work_in(company) as ctx:
        assert once(ctx, "test", "key-2", work) == {"number": 2}
        assert ctx.db.scalars(select(Order)).all() == [] and ctx.db.scalars(select(OrderLine)).all() == []
        assert ctx.db.scalars(select(LedgerEntry)).all() == []


def test_a_price_from_the_browser_never_counts(company: CompanyFacts) -> None:
    """The browser may send pieces and answers. Any price is refused, and the order costs what the server has worked out."""
    with work_in(company) as ctx:
        plan = document(saturday(ctx), guests=120)
        real = quote_for(ctx, plan)
    visitor, stored = Someone(company), plan.stored()
    cheap_piece = stored | {"pieces": [stored["pieces"][0] | {"price": "0.01"}, *stored["pieces"][1:]]}
    for tried in (stored | {"total": "1.00"}, cheap_piece):
        visitor.post("/api/plans/price", tried, status=422)
        visitor.post("/api/plans", {"document": tried, "name": ""}, status=422)
    code = visitor.post("/api/plans", {"document": stored, "name": ""})["code"]
    visitor.post("/api/bookings", {"plan": code, "total": "1.00"}, status=422)
    order = visitor.post("/api/bookings", {"plan": code})["code"]
    details = {"name": "Maya Lindqvist", "email": "maya@example.com", "phone": "(619) 555-0111", "address": "12 Paper Lane, Encinitas", "ground": "grass"}
    visitor.post(f"/api/bookings/{order}/details", details | {"total": "1.00"}, status=422)
    visitor.post(f"/api/bookings/{order}/details", details)
    visitor.post(f"/api/bookings/{order}/sign", {"name": "Maya Lindqvist", "signature": [], "accepted": True})
    page = visitor.post(f"/api/bookings/{order}/pay", {"amount": "1.00"})["url"].rsplit("/", 1)[1]
    with work_in(company) as ctx:
        assert version_of(ctx, order_by_code(ctx, order)).total == real.total
        assert ctx.db.get_one(SimulatorPage, page).amount_cents == real.deposit * 100


def test_a_refusal_names_the_day_of_the_event(company: CompanyFacts) -> None:
    """All days from delivery to cleaning are full. A customer thinks of the day of the party."""
    with work_in(company) as ctx:
        day, owned = saturday(ctx), load_catalog(ctx).items["tent-40x80"].owned
        code = save_plan(ctx, pieces_only(day, {"tent-40x80": 1}))
    booked(company, pieces_only(day, {"tent-40x80": owned}))
    with pytest.raises(NotFree) as refused:
        book_plan(company, SYSTEM, code)
    assert [(missing.day, missing.free) for missing in refused.value.missing] == [(day, 0)]
