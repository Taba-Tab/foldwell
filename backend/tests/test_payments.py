"""Money is counted exactly once, whatever happens to the messages about it."""

import json
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal

import pytest
import stripe
from hypothesis import given, settings
from hypothesis import strategies as st
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.adapters.payments import BadSignature, get_provider
from app.adapters.payments.signature import check, sign
from app.adapters.payments.simulator import Button, event_body, page_object, press, secret
from app.core.clock import seconds_to
from app.core.database import Role, company_session, open_session
from app.domain.payment_states import state_from
from app.jobs.queue import run_all
from app.models import Email, EntryKind, LedgerEntry, OrderState, Payment, PaymentMessage, PaymentState, Refund, SimulatorPage
from app.services.booking import cancel, cancel_terms
from app.services.context import SYSTEM, CompanyFacts, work_in
from app.services.ledger import add_entry, entries, first_charge, money_of
from app.services.orders import lock_order, order_by_code, version_of
from app.services.payments import check_payment, receive, settle, start_payment
from app.services.today import today as today_page
from app.services.workspaces import move_clock
from tests.helpers import book, booked, get_order, last_payment, pay, pieces_only, saturday, stock_differs

SMALL = {"tent-20x20": 1, "table-round-60": 2}


def a_booking(company: CompanyFacts, counts: dict[str, int] | None = None, weeks: int = 20) -> str:
    with work_in(company) as ctx:
        plan = pieces_only(saturday(ctx, weeks), counts or SMALL)
    return book(company, plan)


def page_of(reference: str) -> SimulatorPage:
    with open_session(Role.APP) as db:
        return db.get_one(SimulatorPage, reference)


def paid_message(reference: str, event_id: str = "", **changes: object) -> bytes:
    page = page_of(reference)
    paid = page_object(page) | {"status": "complete", "payment_status": "paid", "payment_intent": page.intent}
    return event_body("checkout.session.completed", paid | changes, event_id)


def expired_message(reference: str) -> bytes:
    return event_body("checkout.session.expired", page_object(page_of(reference)) | {"status": "expired"})


def deliver(body: bytes) -> bool:
    return receive("simulator", body, sign(body, secret()))


def payments_in_ledger(company: CompanyFacts, code: str) -> list[Decimal]:
    with work_in(company) as ctx:
        return [entry.amount for entry in entries(ctx, order_by_code(ctx, code).id) if entry.kind == EntryKind.PAYMENT]


# ---------------------------------------------------------------- the normal way


def test_a_paid_deposit_books_the_order_and_writes_every_document_of_it(company: CompanyFacts) -> None:
    code = a_booking(company)
    pay(company, code)
    with work_in(company) as ctx:
        order = order_by_code(ctx, code)
        total, money = version_of(ctx, order).total, money_of(ctx, order.id)
        assert order.state == OrderState.BOOKED
        assert money.charged == total and money.paid == (total * Decimal("0.4")).quantize(Decimal("0.01"))
        assert money.balance == total - money.paid
        assert last_payment(ctx, order).state == PaymentState.PAID
        assert [email.kind for email in ctx.db.scalars(select(Email))] == ["confirmation"]
        assert stock_differs(ctx) == []


def test_the_same_message_many_times_at_once_is_counted_once(company: CompanyFacts) -> None:
    code = a_booking(company)
    reference = start_payment(company, SYSTEM, code).rsplit("/", 1)[1]
    body = paid_message(reference)
    with ThreadPoolExecutor(12) as crowd:
        assert sum(crowd.map(lambda _: deliver(body), range(12))) == 1
        list(crowd.map(lambda _: run_all(company.id), range(6)))
    assert len(payments_in_ledger(company, code)) == 1


def test_two_different_messages_about_the_same_payment_are_counted_once(company: CompanyFacts) -> None:
    """The unique reference in the ledger is what protects here, not the id of the message."""
    code = a_booking(company)
    reference = start_payment(company, SYSTEM, code).rsplit("/", 1)[1]
    for _ in range(3):
        assert deliver(paid_message(reference))
    with ThreadPoolExecutor(6) as crowd:
        list(crowd.map(lambda _: run_all(company.id), range(6)))
    assert len(payments_in_ledger(company, code)) == 1


def test_the_check_on_the_page_may_run_at_the_same_moment_as_the_job(company: CompanyFacts) -> None:
    code = a_booking(company)
    reference = pay(company, code, work=False)
    with work_in(company) as ctx:
        payment_id = ctx.db.scalar(select(Payment.id).where(Payment.reference == reference))
    with ThreadPoolExecutor(8) as crowd:
        list(crowd.map(lambda i: check_payment(company, payment_id) if i % 2 else run_all(company.id), range(8)))
    run_all(company.id)
    assert len(payments_in_ledger(company, code)) == 1
    assert get_order(company, code).state == OrderState.BOOKED


# ---------------------------------------------------------------- twice, late, mixed up


@pytest.mark.parametrize("paid_first", [True, False])
def test_expired_and_paid_in_any_order_end_in_the_same_state(company: CompanyFacts, paid_first: bool) -> None:
    code = a_booking(company)
    reference = start_payment(company, SYSTEM, code).rsplit("/", 1)[1]
    messages = [paid_message(reference), expired_message(reference)]
    for body in messages if paid_first else messages[::-1]:
        deliver(body)
        run_all(company.id)
    assert get_order(company, code).state == OrderState.BOOKED
    assert len(payments_in_ledger(company, code)) == 1
    with work_in(company) as ctx:
        assert last_payment(ctx, order_by_code(ctx, code)).state == PaymentState.PAID


def test_paid_late_but_everything_is_still_free(company: CompanyFacts) -> None:
    code = a_booking(company)
    reference = start_payment(company, SYSTEM, code).rsplit("/", 1)[1]
    later = move_clock(company, 40 * 60)
    book(later, pieces_only(saturday(later_day(later)), {"tent-20x20": 1}), "other@example.com")
    assert get_order(later, code).state == OrderState.EXPIRED
    deliver(paid_message(reference))
    run_all(company.id)
    assert get_order(later, code).state == OrderState.BOOKED


def later_day(company: CompanyFacts):  # type: ignore[no-untyped-def]
    with work_in(company) as ctx:
        return ctx.today


def test_paid_too_late_and_the_tent_is_gone(company: CompanyFacts) -> None:
    """The money is recorded, the order is marked, and the customer hears the truth."""
    code = a_booking(company, {"tent-40x60": 2})
    reference = start_payment(company, SYSTEM, code).rsplit("/", 1)[1]
    later = move_clock(company, 40 * 60)
    booked(later, pieces_only(saturday(later_day(later)), {"tent-40x60": 1}), "faster@example.com")
    deliver(paid_message(reference))
    run_all(company.id)
    order = get_order(later, code)
    assert order.state == OrderState.EXPIRED and order.needs_person == "paid_too_late"
    assert len(payments_in_ledger(later, code)) == 1
    with work_in(later) as ctx:
        letter = ctx.db.scalar(select(Email).where(Email.kind == "paid_too_late"))
        assert letter and "Tent 40 by 60 ft" in letter.text_body and "all of your money back" in letter.text_body
        assert cancel_terms(ctx, order_by_code(ctx, code)).refund == money_of(ctx, order.id).paid
        assert stock_differs(ctx) == []


def test_less_money_than_we_have_asked_for_books_nothing(company: CompanyFacts) -> None:
    """Our page asks for our amount, so this should never happen. If it does, the money is recorded and a person decides."""
    code = a_booking(company)
    reference = start_payment(company, SYSTEM, code).rsplit("/", 1)[1]
    deliver(paid_message(reference, amount_total=100))
    run_all(company.id)
    order = get_order(company, code)
    assert order.state == OrderState.HELD and order.needs_person == "paid_too_little"
    assert payments_in_ledger(company, code) == [Decimal("-1.00")]
    with work_in(company) as ctx:
        first = today_page(ctx)["now"][0]
        assert first["kind"] == "payment" and "$1.00" in first["title"]


def test_a_declined_card_books_nothing_and_leaves_the_page_open(company: CompanyFacts) -> None:
    code = a_booking(company)
    reference = pay(company, code, Button.DECLINE)
    assert get_order(company, code).state == OrderState.HELD
    assert payments_in_ledger(company, code) == []
    press(reference, Button.PAY)
    run_all(company.id)
    assert get_order(company, code).state == OrderState.BOOKED


def test_the_app_stops_between_receiving_and_working(company: CompanyFacts) -> None:
    """The message is stored and answered. After the restart the job is still there and finishes the work."""
    code = a_booking(company)
    reference = start_payment(company, SYSTEM, code).rsplit("/", 1)[1]
    deliver(paid_message(reference))
    assert payments_in_ledger(company, code) == []
    run_all(company.id)
    assert len(payments_in_ledger(company, code)) == 1


def test_two_clicks_on_pay_open_one_page(company: CompanyFacts) -> None:
    code = a_booking(company)
    with ThreadPoolExecutor(6) as crowd:
        pages = set(crowd.map(lambda _: start_payment(company, SYSTEM, code), range(6)))
    assert len(pages) == 1
    with work_in(company) as ctx:
        assert len(ctx.db.scalars(select(Payment)).all()) == 1


def test_an_unknown_message_is_stored_and_ignored(company: CompanyFacts) -> None:
    body = event_body("invoice.created", {"id": "in_1", "object": "invoice", "metadata": {"workspace": str(company.id)}}, "evt_unknown")
    assert deliver(body)
    run_all(company.id)
    with open_session(Role.APP) as db:
        assert db.scalar(select(PaymentMessage.result).where(PaymentMessage.event_id == "evt_unknown")) == "ignored, not a kind we use"


def test_a_message_for_another_company_changes_nothing_here(company: CompanyFacts) -> None:
    from app.services.workspaces import make_copy

    code = a_booking(company)
    reference = start_payment(company, SYSTEM, code).rsplit("/", 1)[1]
    other = make_copy()
    foreign = {"workspace": str(other.id), "payment": page_of(reference).details["labels"]["payment"]}
    deliver(paid_message(reference, metadata=foreign))
    run_all(other.id)
    assert get_order(company, code).state == OrderState.HELD


# ---------------------------------------------------------------- signatures


def test_the_official_stripe_package_accepts_the_signature_of_the_simulator() -> None:
    body = event_body("checkout.session.completed", {"id": "cs_test_1", "object": "checkout.session"})
    event = stripe.Webhook.construct_event(body, sign(body, secret()), secret())
    assert event["data"]["object"]["id"] == "cs_test_1"


def test_our_check_accepts_a_signature_made_like_stripe_describes_it() -> None:
    body = b'{"id":"evt_1"}'
    now = int(time.time())
    good = stripe.WebhookSignature._compute_signature(f"{now}.{body.decode()}", "whsec_test")
    check(body, f"t={now},v1={'0' * 64},v1={good},v0=ignored", "whsec_test")


@pytest.mark.parametrize(
    "spoil",
    [
        lambda body, header: (body + b" ", header),
        lambda body, header: (body, header.replace("v1=", "v0=")),
        lambda body, header: (body, header[:-1] + ("0" if header[-1] != "0" else "1")),
        lambda body, header: (body, sign(body, "whsec_other")),
        lambda body, header: (body, sign(body, secret(), int(time.time()) - 301)),
        lambda body, header: (body, sign(body, secret(), int(time.time()) + 301)),
        lambda body, header: (body, ""),
        lambda body, header: (body, "t=abc,v1=" + "0" * 64),
    ],
    ids=["changed body", "old scheme", "changed signature", "other secret", "too old", "from the future", "missing", "nonsense"],
)
def test_a_message_that_cannot_be_trusted_is_refused(spoil: Callable[[bytes, str], tuple[bytes, str]]) -> None:
    body = event_body("checkout.session.completed", {"id": "cs_test_1", "object": "checkout.session", "metadata": {}}, "evt_never_stored")
    spoiled, header = spoil(body, sign(body, secret()))
    with pytest.raises(BadSignature):
        receive("simulator", spoiled, header)
    with open_session(Role.APP) as db:
        assert db.scalar(select(PaymentMessage).where(PaymentMessage.event_id == "evt_never_stored")) is None


def test_a_signature_of_299_seconds_ago_is_still_accepted() -> None:
    body = b"{}"
    check(body, sign(body, "whsec_test", int(time.time()) - 299), "whsec_test")


@given(st.permutations(["checkout.session.completed", "checkout.session.expired", "checkout.session.async_payment_failed"]))
def test_the_state_never_depends_on_the_order_of_arrival(kinds: list[str]) -> None:
    assert state_from([(kind, "paid" if kind.endswith("completed") else "unpaid") for kind in kinds]) == "paid"


# ---------------------------------------------------------------- money back


def test_a_cancelled_order_frees_everything_and_sends_the_money_back_once(company: CompanyFacts) -> None:
    code = a_booking(company)
    pay(company, code)
    with work_in(company) as ctx:
        order = order_by_code(ctx, code, lock=True)
        paid = money_of(ctx, order.id).paid
        assert cancel(ctx, order).refund == paid
        assert money_of(ctx, order.id).balance == -paid
    run_all(company.id)
    with work_in(company) as ctx:
        order = order_by_code(ctx, code)
        refund = ctx.db.scalars(select(LedgerEntry).where(LedgerEntry.kind == EntryKind.REFUND)).one()
        message = ctx.db.scalars(select(PaymentMessage).where(PaymentMessage.kind == "refund.created", PaymentMessage.workspace_id == company.id)).one()
        assert order.state == OrderState.CANCELLED and refund.amount == paid
        assert money_of(ctx, order.id).balance == 0
        assert ctx.db.scalars(select(Refund.state)).all() == ["done"]
        assert stock_differs(ctx) == []
    from app.adapters.payments.base import parse_message
    from app.services.payments import settle_refund

    assert settle_refund(company.id, parse_message(message.body.encode())) == "refund, already counted"


def test_a_refund_is_never_larger_than_the_payment(company: CompanyFacts) -> None:
    code = a_booking(company)
    reference = pay(company, code)
    page = page_of(reference)
    with pytest.raises(ValueError, match="cannot be refunded"):
        get_provider().refund(page.intent, Decimal(page.amount_cents) / 100 + 1, "key-too-much", {})


def test_half_of_the_deposit_comes_back_20_days_before_the_event(company: CompanyFacts) -> None:
    code = a_booking(company)
    pay(company, code)
    order = get_order(company, code)
    later = move_clock(company, seconds_to(order.event_date - timedelta(days=20)))
    with work_in(later) as ctx:
        order = order_by_code(ctx, code, lock=True)
        paid = money_of(ctx, order.id).paid
        terms = cancel(ctx, order)
        assert abs(terms.refund - paid / 2) <= Decimal("0.01") and terms.refund + terms.kept == paid
    run_all(company.id)
    with work_in(later) as ctx:
        assert money_of(ctx, order.id).balance == 0


# ---------------------------------------------------------------- the ledger


def test_the_database_refuses_to_change_or_delete_a_ledger_entry(company: CompanyFacts) -> None:
    pay(company, a_booking(company))
    for command in ("UPDATE ledger_entry SET amount = 1", "DELETE FROM ledger_entry", "TRUNCATE ledger_entry"):
        with pytest.raises(DBAPIError, match="permission denied"), work_in(company) as ctx:
            ctx.db.execute(text(command))
    # Even the owner of the table is stopped, by a trigger.
    with pytest.raises(DBAPIError, match="cannot be changed"), company_session(None, Role.OWNER) as db:
        db.execute(text("UPDATE ledger_entry SET amount = 1"))
    with pytest.raises(DBAPIError, match="cannot be changed"), company_session(None, Role.OWNER) as db:
        db.execute(text("DELETE FROM ledger_entry"))


steps = st.lists(st.tuples(st.sampled_from(list(EntryKind)), st.decimals("0.01", "9999.99", places=2)), min_size=1, max_size=15)


@settings(max_examples=40, deadline=None)
@given(steps)
def test_the_balance_is_always_the_sum_of_the_entries(ledger_company: CompanyFacts, series: list[tuple[EntryKind, Decimal]]) -> None:
    """Any random series of charges, payments, refunds, fees and corrections."""
    with work_in(ledger_company) as ctx:
        order_id = ctx.db.scalars(select(LedgerEntry.order_id).limit(1)).one()
        expected = money_of(ctx, order_id).balance
        named = first_charge(ctx, order_id)
        for i, (kind, amount) in enumerate(series):
            signed = -amount if kind == EntryKind.CORRECTION and i % 2 else amount
            add_entry(ctx, order_id, kind, signed, "Random", corrects=named.id if named and kind == EntryKind.CORRECTION else None)
            expected += -amount if kind == EntryKind.PAYMENT else signed
        money = money_of(ctx, order_id)
        assert money.balance == expected == sum(entry.amount for entry in entries(ctx, order_id))
        assert money.balance == money.charged - money.paid + money.refunded


@pytest.fixture(scope="module")
def ledger_company() -> CompanyFacts:
    from app.services.workspaces import make_copy

    company = make_copy()
    pay(company, a_booking(company))
    return company


def test_settling_again_changes_nothing(company: CompanyFacts) -> None:
    code = a_booking(company)
    reference = pay(company, code)
    with work_in(company) as ctx:
        payment_id = ctx.db.scalars(select(Payment.id).where(Payment.reference == reference)).one()
        before = [entry.id for entry in entries(ctx, order_by_code(ctx, code).id)]
    assert settle(company.id, payment_id) == "paid, already counted"
    with work_in(company) as ctx:
        assert [entry.id for entry in entries(ctx, order_by_code(ctx, code).id)] == before
        lock_order(ctx, order_by_code(ctx, code).id)


def test_message_bodies_are_stored_untouched(company: CompanyFacts) -> None:
    code = a_booking(company)
    reference = start_payment(company, SYSTEM, code).rsplit("/", 1)[1]
    body = paid_message(reference, "evt_exact")
    deliver(body)
    with open_session(Role.APP) as db:
        stored = db.scalars(select(PaymentMessage.body).where(PaymentMessage.event_id == "evt_exact")).one()
    assert stored.encode() == body and json.loads(stored)["id"] == "evt_exact"
