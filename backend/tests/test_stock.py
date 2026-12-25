"""Nobody can ever get a piece that is not there, whatever happens at the same time."""

import random
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import timedelta
from threading import Barrier, BrokenBarrierError
from time import sleep
from typing import Any

import pytest
from sqlalchemy import Select, create_engine, select, text
from sqlalchemy.exc import IntegrityError

from app.core.database import Role, address
from app.models import Hold, Order, OrderState, Refusal, StockDay
from app.services import stock
from app.services.booking import book_plan, book_quote
from app.services.catalog import load_catalog
from app.services.checks import differences
from app.services.context import SYSTEM, Actor, CompanyFacts, work_in
from app.services.holds import release_expired
from app.services.office_orders import make_quote
from app.services.orders import NotFree
from app.services.stock import shortages, uses_for
from app.services.workspaces import move_clock
from tests.helpers import book, get_order, pieces_only, saturday, save_plan, stock_differs

CUSTOMERS = 50
RAVI = {"name": "Ravi Menon", "email": "ravi.menon@example.com", "phone": "(619) 555-0188"}


@pytest.fixture
def slow_look(monkeypatch: pytest.MonkeyPatch) -> None:
    """A moment passes between looking and writing, like on a busy server. Without it a missing lock would only show up by luck."""
    look = stock._missing

    def slowly(*facts: Any) -> list[stock.Shortage]:
        sleep(0.02)
        return look(*facts)

    monkeypatch.setattr(stock, "_missing", slowly)


def everybody_books(company: CompanyFacts, codes: list[str], work: Callable[[CompanyFacts, Actor, str], str] = book_plan) -> list[str]:
    """All customers press the button at the same moment. Returns "booked", "not free" or the name of an error for each."""
    start = Barrier(len(codes))

    def one(code: str) -> str:
        start.wait()
        try:
            work(company, SYSTEM, code)
            return "booked"
        except NotFree:
            return "not free"
        except Exception as error:
            return type(error).__name__

    with ThreadPoolExecutor(len(codes)) as crowd:
        return list(crowd.map(one, codes))


@pytest.mark.usefixtures("slow_look")
def test_50_customers_at_once_never_get_more_tents_than_we_own(company: CompanyFacts) -> None:
    """The most important promise: the last tents go to exactly as many customers as there are tents."""
    with work_in(company) as ctx:
        day, owned = saturday(ctx), load_catalog(ctx).items["tent-40x60"].owned
        codes = [save_plan(ctx, pieces_only(day, {"tent-40x60": 1})) for _ in range(CUSTOMERS)]
    results = Counter(everybody_books(company, codes))
    assert results == {"booked": owned, "not free": CUSTOMERS - owned}
    with work_in(company) as ctx:
        assert stock_differs(ctx) == []
        assert ctx.db.scalar(select(Refusal).limit(1)) is not None


def test_50_customers_with_other_items_and_days_never_wait_for_each_other_in_a_circle(company: CompanyFacts) -> None:
    """Overlapping days and items in every order. A deadlock would show up as an OperationalError."""
    dice = random.Random(7)
    amounts = {"tent-40x40": 1, "tent-30x60": 1, "dance-panel": 40, "chair-chiavari": 90, "bar-counter": 4, "stage-deck": 8, "heater": 5}
    with work_in(company) as ctx:
        first = saturday(ctx)
        codes = []
        for _ in range(CUSTOMERS):
            wanted = {code: amounts[code] for code in dice.sample(list(amounts), 4)}
            codes.append(save_plan(ctx, pieces_only(first + timedelta(days=dice.randrange(5)), wanted)))
    results = Counter(everybody_books(company, codes))
    assert set(results) <= {"booked", "not free"}, results
    assert results["booked"] > 0
    with work_in(company) as ctx:
        assert stock_differs(ctx) == []
        too_many = select(StockDay).where(StockDay.held + StockDay.booked + StockDay.repair > StockDay.owned + StockDay.partner)
        assert ctx.db.scalars(too_many).all() == []


def test_without_the_lock_the_check_constraint_still_refuses(company: CompanyFacts) -> None:
    """The second line of defense: the database itself says no, even if the code has a bug."""
    with work_in(company) as ctx:
        day = saturday(ctx)
    book(company, pieces_only(day, {"tent-40x80": 1}))
    with pytest.raises(IntegrityError, match="never_more_than_owned"), work_in(company) as ctx:
        ctx.db.execute(text("UPDATE stock_day SET booked = owned + 1"))


def test_two_people_look_at_the_last_tent_at_the_same_moment(company: CompanyFacts, monkeypatch: pytest.MonkeyPatch) -> None:
    """The same race without any luck: whoever has looked waits half a second for the other one before anything is written.

    With the lock the second person cannot even look, so the first one goes on alone. Without it both have seen a free tent.
    """
    with work_in(company) as ctx:
        day, owned = saturday(ctx), load_catalog(ctx).items["tent-40x60"].owned
        others = save_plan(ctx, pieces_only(day, {"tent-40x60": owned - 1}))
        codes = [make_quote(ctx, pieces_only(day, {"tent-40x60": 1}), RAVI).code for _ in range(2)]
    book_plan(company, SYSTEM, others)
    look, both = stock._missing, Barrier(2)

    def together(*facts: Any) -> list[stock.Shortage]:
        with suppress(BrokenBarrierError):
            both.wait(0.5)
        return look(*facts)

    monkeypatch.setattr(stock, "_missing", together)
    assert Counter(everybody_books(company, codes, book_quote)) == {"booked": 1, "not free": 1}
    with work_in(company) as ctx:
        assert differences(ctx) == []


@pytest.mark.usefixtures("slow_look")
def test_with_only_the_lock_gone_50_customers_still_cannot_overbook(company: CompanyFacts, monkeypatch: pytest.MonkeyPatch) -> None:
    """Without the lock many read the same old number. The check constraint turns the ones who are too late away."""
    original = Select.with_for_update
    monkeypatch.setattr(Select, "with_for_update", lambda self, **how: self if how.get("of") is StockDay else original(self, **how))
    with work_in(company) as ctx:
        day, owned = saturday(ctx), load_catalog(ctx).items["tent-40x60"].owned
        first = save_plan(ctx, pieces_only(day, {"heater": 1}))
        codes = [save_plan(ctx, pieces_only(day, {"tent-40x60": 1})) for _ in range(CUSTOMERS)]
    book_plan(company, SYSTEM, first)
    results = Counter(everybody_books(company, codes))
    assert set(results) <= {"booked", "not free", "IntegrityError"}, results
    assert results["booked"] == owned
    with work_in(company) as ctx:
        assert differences(ctx) == []


@pytest.mark.usefixtures("slow_look")
def test_with_only_the_check_constraint_gone_50_customers_still_cannot_overbook(company: CompanyFacts) -> None:
    """The lock alone is enough, too. Both together protect against a mistake in one of them."""
    with work_in(company) as ctx:
        day, owned = saturday(ctx), load_catalog(ctx).items["tent-40x60"].owned
        codes = [save_plan(ctx, pieces_only(day, {"tent-40x60": 1})) for _ in range(CUSTOMERS)]
    owner = create_engine(address(Role.OWNER))
    rule = "ck_stock_day_never_more_than_owned"
    with owner.begin() as connection:
        connection.execute(text(f"ALTER TABLE stock_day DROP CONSTRAINT {rule}"))
    try:
        results = Counter(everybody_books(company, codes))
    finally:
        with owner.begin() as connection:
            connection.execute(text(f"ALTER TABLE stock_day ADD CONSTRAINT {rule} CHECK (held + booked + repair <= owned + partner)"))
        owner.dispose()
    assert results == {"booked": owned, "not free": CUSTOMERS - owned}
    with work_in(company) as ctx:
        assert differences(ctx) == []


def test_a_second_click_finds_the_first_order(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        code = save_plan(ctx, pieces_only(saturday(ctx), {"tent-20x20": 1}))
    with ThreadPoolExecutor(8) as crowd:
        orders = set(crowd.map(lambda _: book_plan(company, SYSTEM, code), range(8)))
    assert len(orders) == 1
    with work_in(company) as ctx:
        assert len(ctx.db.scalars(select(Order)).all()) == 1


def test_an_expired_hold_is_free_again_without_any_background_job(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        day = saturday(ctx)
        owned = load_catalog(ctx).items["tent-40x80"].owned
    plan = pieces_only(day, {"tent-40x80": owned})
    first = book(company, plan)
    with pytest.raises(NotFree):
        book(company, plan, "second@example.com")
    later = move_clock(company, 36 * 60)
    second = book(later, plan, "second@example.com")
    assert get_order(later, first).state == OrderState.EXPIRED
    assert get_order(later, second).state == OrderState.HELD
    with work_in(later) as ctx:
        assert stock_differs(ctx) == []


def test_a_hold_of_34_minutes_is_still_a_hold(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        code = save_plan(ctx, pieces_only(saturday(ctx), {"tent-20x20": 1}))
    book_plan(company, SYSTEM, code)
    assert release_expired(move_clock(company, 34 * 60)) == 0
    assert release_expired(move_clock(company, 36 * 60)) == 1
    with work_in(company) as ctx:
        assert ctx.db.scalar(select(Hold.ended_by)) == "time over"


def test_cleaning_days_keep_a_tent_away_for_two_more_days(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        day = saturday(ctx)
        owned = load_catalog(ctx).items["tent-40x80"].owned
    book(company, pieces_only(day, {"tent-40x80": owned}))
    with work_in(company) as ctx:
        # Pickup on Sunday, cleaning on Monday and Tuesday, so a delivery on Wednesday works and one on Tuesday does not.
        tuesday, wednesday = day + timedelta(days=3), day + timedelta(days=4)
        assert shortages(ctx, uses_for(ctx, {"tent-40x80": 1}, tuesday, wednesday))
        assert not shortages(ctx, uses_for(ctx, {"tent-40x80": 1}, wednesday, wednesday))
