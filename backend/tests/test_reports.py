"""Reports of the owner: every number comes from the ledger and the stock, and the lists for a spreadsheet say the same."""

import csv
from datetime import date, timedelta
from decimal import Decimal
from io import StringIO
from typing import Any

import pytest
from sqlalchemy import select

from app.core.clock import MONTHS
from app.jobs.queue import run_all
from app.models import Activity, Customer, Item, MemberRole
from app.services import reports
from app.services.booking import book_plan, cancel
from app.services.context import SYSTEM, CompanyFacts, Context, work_in
from app.services.ledger import money_of
from app.services.orders import NotFree, order_by_code
from tests.helpers import book, booked, on_day, pay, pieces_only, saturday, save_plan
from tests.web import Someone

TENT, CHAIR = "tent-40x60", "chair-resin"


@pytest.fixture
def owner(company: CompanyFacts) -> Someone:
    return Someone(company, MemberRole.OWNER)


def table(who: Someone, name: str) -> list[dict[str, str]]:
    answer = who.post(f"/api/office/exports/{name}")
    return list(csv.DictReader(StringIO(answer.content.decode("utf-8-sig"))))


def report(company: CompanyFacts, months: int = 12) -> dict[str, Any]:
    with work_in(company) as ctx:
        return reports.report(ctx, months)


def balances(ctx: Context, *codes: str) -> Decimal:
    return sum((money_of(ctx, order_by_code(ctx, code).id).balance for code in codes), Decimal())


def last_of(day: date) -> date:
    return reports.month_before(day, -1) - timedelta(days=1)


# ---------------------------------------------------------------- money


def test_a_new_company_has_a_quiet_report(company: CompanyFacts) -> None:
    found = report(company)
    assert [(month["booked"], month["paid"], month["orders"]) for month in found["money"]] == [("0.00", "0.00", 0)]
    assert found["open"] == {"total": "0.00", "orders": 0, "parts": [], "too_much": "0.00", "too_much_orders": 0}
    assert len(found["busy"]["items"]) == 46 and {row["percent"] for row in found["busy"]["items"]} == {0}
    assert found["refused"] == []


def test_the_months_add_up_to_what_customers_still_owe(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        start = ctx.today
        plan = pieces_only(saturday(ctx, 20), {CHAIR: 200})
    first = booked(company, plan)
    # In the next month a second order is booked, and the first customer pays the rest.
    company = on_day(company, reports.month_before(start, -1) + timedelta(days=9))
    second = booked(company, plan, "ravi@example.com")
    pay(company, first)
    company = on_day(company, reports.month_before(start, -3) + timedelta(days=2))
    found = report(company)
    with work_in(company) as ctx:
        a, b = (money_of(ctx, order_by_code(ctx, code).id) for code in (first, second))
        owed = balances(ctx, first, second)
    assert [(month["booked"], month["orders"]) for month in found["money"]] == [(f"{a.charged}", 1), (f"{b.charged}", 1), ("0.00", 0), ("0.00", 0)]
    assert [month["month"][8:] for month in found["money"]] == ["01"] * 4
    booked_all, paid_all = (sum(Decimal(month[name]) for month in found["money"]) for name in ("booked", "paid"))
    assert booked_all - paid_all == owed == Decimal(found["open"]["total"]) > 0
    assert found["open"]["orders"] == 1


def test_a_cancelled_order_counts_against_the_month_in_which_it_was_cancelled(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        plan, start = pieces_only(saturday(ctx, 30), {CHAIR: 100}), ctx.today
    code = booked(company, plan)
    company = on_day(company, reports.month_before(start, -1) + timedelta(days=3))
    with work_in(company) as ctx:
        order = order_by_code(ctx, code, lock=True)
        total = money_of(ctx, order.id).charged
        cancel(ctx, order, "The garden is under water")
    run_all(company.id)  # sends the deposit back
    now, then = report(company)["money"][::-1]
    assert (then["booked"], now["booked"], now["orders"]) == (f"{total}", f"-{total}", 0)
    assert Decimal(then["paid"]) == -Decimal(now["paid"]) > 0  # the whole deposit went back


@pytest.mark.parametrize(("minute", "month"), [(23 * 60 + 30, 0), (24 * 60 + 30, 1)])
def test_a_month_ends_at_midnight_in_san_diego(company: CompanyFacts, minute: int, month: int) -> None:
    """At half past eleven in the evening it is already the next month in UTC."""
    with work_in(company) as ctx:
        last, plan = last_of(ctx.today), pieces_only(saturday(ctx, 20), {CHAIR: 100})
    booked(on_day(company, last, minute), plan)
    found = report(on_day(company, last + timedelta(days=2)))["money"]
    assert [entry["orders"] for entry in found] == ([1, 0] if month == 0 else [1])
    assert found[0]["name"] == f"{MONTHS[(last.month - 1 + month) % 12]} {last.year + (last.month == 12 and month)}"


def test_open_money_is_sorted_by_the_day_it_is_due(company: CompanyFacts, owner: Someone) -> None:
    with work_in(company) as ctx:
        near, far = saturday(ctx, 6), saturday(ctx, 20)
        first, second = pieces_only(near, {CHAIR: 100}), pieces_only(far, {CHAIR: 100})
    codes = booked(company, first), booked(company, second, "ravi@example.com")
    with work_in(company) as ctx:
        sums = [balances(ctx, code) for code in codes]
    parts = report(company)["open"]["parts"]
    assert [(part["amount"], part["orders"]) for part in parts] == [(f"{amount}", 1) for amount in sums]
    # Six days before the first delivery the rest should have been paid.
    parts = report(on_day(company, near - timedelta(days=7)))["open"]["parts"]
    assert (parts[0]["name"], parts[0]["amount"]) == ("Overdue", f"{sums[0]}")
    assert parts[1]["key"] == (far - timedelta(days=8)).replace(day=1).isoformat()


# ---------------------------------------------------------------- things


def test_how_busy_an_item_is_counts_saturdays(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        day = saturday(ctx, 6)
        plan = pieces_only(day, {TENT: 1})
    booked(company, plan)
    # One of two tents was out on one Saturday, and the next Saturday both stayed at home.
    assert busy(on_day(company, day), TENT) == (50, 0)
    assert busy(on_day(company, day + timedelta(days=7)), TENT) == (25, 0)
    company = on_day(company, day - timedelta(days=20))
    booked(company, plan, "ravi@example.com")
    percent, full_days = busy(on_day(company, day + timedelta(days=7)), TENT)
    assert percent == 50 and full_days == 5  # Friday to Sunday, and two days for cleaning
    assert busy(on_day(company, day), CHAIR) == (0, 0)


def busy(company: CompanyFacts, code: str) -> tuple[int, int]:
    return next((row["percent"], row["full_days"]) for row in report(company)["busy"]["items"] if row["code"] == code)


def test_wishes_in_vain_show_what_to_buy_next(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        day, tent = saturday(ctx, 6), ctx.db.scalars(select(Item).where(Item.code == TENT)).one()
        both, one, later = pieces_only(day, {TENT: 2}), pieces_only(day, {TENT: 1}), pieces_only(day + timedelta(days=7), {TENT: 3})
        price, new = tent.price, tent.replace_price
        wishes = [save_plan(ctx, plan) for plan in (one, one, later)]
    booked(company, both)
    for code in wishes:
        with pytest.raises(NotFree):
            book_plan(company, SYSTEM, code)
    row = next(row for row in report(company)["refused"] if row["code"] == TENT)
    # The same Saturday was asked for twice: that is still one tent on one day.
    assert (row["tries"], row["days"], row["short"]) == (3, 2, 1)
    assert (row["lost"], row["cost"]) == (f"{2 * price}", f"{new}")


# ---------------------------------------------------------------- lists for a spreadsheet


def test_the_list_of_payments_is_the_ledger(company: CompanyFacts, owner: Someone) -> None:
    with work_in(company) as ctx:
        plan = pieces_only(saturday(ctx, 30), {CHAIR: 100})
    first, second = booked(company, plan), booked(company, plan, "ravi@example.com")
    with work_in(company) as ctx:
        cancel(ctx, order_by_code(ctx, second, lock=True), "Rain")
    run_all(company.id)
    with work_in(company) as ctx:
        owed = balances(ctx, first, second)
    rows = table(owner, "payments")
    sums = {name: sum(Decimal(row[name] or 0) for row in rows) for name in ("Charged", "Taken back", "Paid", "Paid back")}
    assert sums["Charged"] - sums["Taken back"] - sums["Paid"] + sums["Paid back"] == owed
    assert min(sums.values()) > 0
    assert not any(cell.startswith(("-", "'")) for row in rows for cell in row.values())


def test_the_lists_of_orders_and_customers(company: CompanyFacts, owner: Someone) -> None:
    with work_in(company) as ctx:
        plan = pieces_only(saturday(ctx, 30), {CHAIR: 100})
    code = booked(company, plan)
    with work_in(company) as ctx:
        order = order_by_code(ctx, code)
        money, number = money_of(ctx, order.id), order.number
        ctx.db.scalars(select(Customer)).one().name = '=HYPERLINK("https://example.com")'
    book(company, plan, "ravi@example.com")
    order_row, held = table(owner, "orders")
    assert (order_row["Order"], order_row["State"], held["State"]) == (f"F-{number}", "Booked", "Held")
    assert (order_row["Agreed price"], order_row["Paid"], order_row["Open"]) == (f"{money.charged}", f"{money.paid}", f"{money.balance}")
    assert (held["Charged"], held["Paid"], held["Open"], held["Paid too much"]) == ("0", "0", "", "")
    person = next(row for row in table(owner, "customers") if row["Email"] == "maya@example.com")
    assert person["Name"].startswith("'=") and (person["Events"], person["Open"]) == ("1", f"{money.balance}")
    assert order_row["Customer"].startswith("'=")
    with work_in(company) as ctx:
        assert [line.action for line in ctx.db.scalars(select(Activity).where(Activity.subject == "export"))] == ["orders exported", "customers exported"]


@pytest.mark.parametrize("role", [None, MemberRole.CREW, MemberRole.OFFICE])
def test_only_the_owner_sees_reports(company: CompanyFacts, role: MemberRole | None) -> None:
    someone = Someone(company, role) if role else Someone()
    status = 403 if role else 401
    someone.get("/api/office/reports", status)
    someone.post("/api/office/exports/payments", None, status)


def test_the_period_has_sensible_limits(owner: Someone) -> None:
    assert owner.get("/api/office/reports?months=3")["months"] == 3
    owner.get("/api/office/reports?months=0", 422)
    owner.get("/api/office/reports?months=600", 422)
