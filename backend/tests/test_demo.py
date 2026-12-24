"""The demo company: on every day of the week it looks as if the business was running, and all its numbers add up."""

from datetime import date, timedelta
from typing import Any

import pytest
from sqlalchemy import func, select, text

from app.core.clock import first_saturday, local_day, utc_now
from app.data.people import ANA, PEOPLE
from app.jobs.queue import enqueue, run_all
from app.models import (
    Activity,
    Contract,
    CrewAction,
    Customer,
    Email,
    Inquiry,
    Item,
    Job,
    JobState,
    LedgerEntry,
    Order,
    OrderState,
    OrderVersion,
    Refusal,
    StockDay,
    Stop,
    StopKind,
    StopState,
    Workspace,
    WorkspaceKind,
)
from app.schemas.plans import Answers
from app.services import checks, upkeep
from app.services.context import CompanyFacts, Context, work_in
from app.services.demo import build_company
from app.services.inbox_view import detail
from app.services.ledger import money_of
from app.services.plans import draw_event, look_at
from app.services.sessions import find_browser, start_session
from app.services.today import today
from app.services.tour import open_step
from app.services.workspaces import create_company, delete_ended, make_copy, shared_company
from tests.helpers import booked, document, on_day, saturday
from tests.web import order_id

# Every weekday once. Among them: both days after a change of the clocks, a leap day, and the days around New Year.
DAYS = [date(2026, 11, 2), date(2028, 2, 29), date(2027, 9, 1), date(2026, 12, 31), date(2027, 1, 1), date(2027, 7, 3), date(2027, 3, 14)]


@pytest.fixture
def thin_papers(monkeypatch: pytest.MonkeyPatch) -> None:
    """Contracts have their own tests. Without drawing 130 of them the story is told twice as fast."""
    monkeypatch.setattr("app.services.contracts.contract_pdf", lambda *args, **more: b"%PDF-1.4 thin paper")


@pytest.mark.story
@pytest.mark.parametrize("day", DAYS, ids=lambda day: day.strftime("%A-%d-%b-%Y"))
def test_every_weekday_has_a_day_full_of_work(day: date, thin_papers: None) -> None:
    before = shared_company()
    company = build_company(day)  # stops with an error when stock, orders and ledger differ
    with work_in(company) as ctx:
        assert ctx.today == day
        page = today(ctx)
        stops = list(ctx.db.scalars(select(Stop).where(Stop.day == day, Stop.state != StopState.CANCELLED)))
        assert sorted(stop.kind for stop in stops) == [StopKind.DELIVERY, StopKind.DELIVERY, StopKind.PICKUP]
        assert all(stop.trip_id for stop in stops)
        kinds = [task["kind"] for task in page["now"]]
        assert kinds == ["payment", "stock", "crew", "truck", "contract", "money", "inquiry", "inquiry", "inquiry"]
        assert ctx.db.scalar(select(func.count()).select_from(Order).where(Order.needs_person != "")) == 1
        assert {task["kind"] for task in page["soon"]} == {"change", "damage", "message", "returns"}
        assert not [trip["warnings"] for trip in page["board"]["trips"] if trip["warnings"]]
        look_at_the_whole(ctx)
        look_at_the_inbox(ctx)
        the_tour_has_everything(ctx)
    assert before is not None
    again = shared_company()
    assert again is not None
    assert again.id == company.id != before.id
    the_tour_can_jump_to_its_end(day)


def look_at_the_whole(ctx: Context) -> None:
    """About 140 orders over nine months, every customer has one, and nothing carries a time that has not come yet."""
    states = dict(ctx.db.execute(select(Order.state, func.count()).group_by(Order.state)).all())
    assert 125 <= sum(states.values()) <= 155
    assert set(states) == set(OrderState)
    assert states[OrderState.HELD] == 1
    assert states[OrderState.QUOTE] >= 5
    assert ctx.db.scalar(select(func.count()).select_from(Customer)) == len(PEOPLE) == 60
    first, last = ctx.db.execute(select(func.min(Order.event_date), func.max(Order.event_date))).one()
    assert 240 <= (last - first).days <= 300
    for moment in (Order.created_at, Activity.at, LedgerEntry.created_at, Email.created_at, Contract.signed_at, CrewAction.happened_at):
        assert local_day(ctx.db.scalar(select(func.max(moment)))) < ctx.today
    assert ctx.db.scalar(select(func.count()).select_from(Email).where(Email.state == "waiting")) == 0
    assert (ctx.db.scalar(select(func.count()).select_from(Refusal)) or 0) >= 8
    assert ctx.db.scalar(select(func.max(func.length(Order.title)))) > 70
    changed = ctx.db.scalars(select(OrderVersion.order_id).group_by(OrderVersion.order_id).having(func.count() == 3)).all()
    assert len(changed) >= 1
    of_ana = select(func.count()).select_from(Order).join(Customer, Customer.id == Order.customer_id).where(Customer.email == ANA.email)
    assert ctx.db.scalar(of_ana) == 2


def look_at_the_inbox(ctx: Context) -> None:
    """Twelve messages: three wait, five became a quote, two got a reply, and two needed no answer."""
    inquiries = list(ctx.db.scalars(select(Inquiry).order_by(Inquiry.received_at)))
    states = [inquiry.state for inquiry in inquiries]
    assert {state: states.count(state) for state in set(states)} == {"new": 3, "quoted": 5, "answered": 2, "closed": 2}
    assert sum(inquiry.language == "es" for inquiry in inquiries) == 2
    assert all(local_day(inquiry.answered_at or inquiry.received_at) < ctx.today for inquiry in inquiries)
    for inquiry in inquiries:
        message = detail(ctx, inquiry)
        assert message["draft"]["label"] == "Written sample" and not message["draft"]["thrown"]
        assert bool(message["order"]) == (inquiry.state == "quoted")
        if message["order"]:
            order = ctx.db.get_one(Order, (ctx.workspace_id, inquiry.order_id))
            said = {field["name"]: field["value"] for field in message["fields"]}
            assert (said["date"], said["kind"]) == (order.event_date.isoformat(), order.event_kind)
    waiting = [detail(ctx, inquiry)["event"] for inquiry in inquiries if inquiry.state == "new"]
    assert [event["usual"] for event in waiting] == [[], ["date"], ["date"]]
    assert waiting[0]["look"]["availability"]["free"] and "below it" in waiting[0]["budget_words"]


def the_tour_has_everything(ctx: Context) -> None:
    """The visitor of the tour brings an event tomorrow. The plan of the first page is free too, and the Saturdays beside it are not."""
    for guests in (80, 120):
        assert is_free(ctx, ctx.today + timedelta(2), guests)
    chosen = first_saturday(ctx.today)
    assert is_free(ctx, chosen)
    assert not is_free(ctx, chosen - timedelta(7))
    assert not is_free(ctx, chosen + timedelta(7))


def the_tour_can_jump_to_its_end(day: date) -> None:
    """In the full company there are other stops on the way, and people who are busy. A fresh browser gets there all the same."""
    company = make_copy()
    browser = start_session(company)
    goal = open_step(browser, 5)
    browser = find_browser(browser.new_token) or browser
    with work_in(browser.company) as ctx:
        order = ctx.db.get_one(Order, (ctx.workspace_id, int(goal.path.split("/")[-1].split("#")[0])))
        assert (order.state, order.event_date, ctx.today) == (OrderState.DELIVERED, day + timedelta(2), day + timedelta(1))
        assert not ctx.db.scalars(select(Stop.id).where(Stop.day == day, Stop.state.not_in([StopState.DONE, StopState.CANCELLED]))).all()
        assert checks.differences(ctx) == []


def is_free(ctx: Context, day: date, guests: int = 120) -> bool:
    return look_at(ctx, draw_event(ctx, Answers.model_validate({"kind": "garden-wedding", "guests": guests, "event_date": day})), ways=False).availability.free


def told(company: CompanyFacts) -> list[Any]:
    """The whole story without the few things that are random: codes and ids."""
    with work_in(company) as ctx:
        orders = select(Order.number, Order.title, Order.state, Order.event_date, Order.guests, func.date(Order.created_at), OrderVersion.total)
        rows = ctx.db.execute(orders.join(OrderVersion, (OrderVersion.order_id == Order.id) & (OrderVersion.number == Order.version)).order_by(Order.number))
        stock = select(Item.code, StockDay.day, StockDay.booked, StockDay.held, StockDay.repair).join(Item, Item.id == StockDay.item_id)
        money = [(number, money_of(ctx, order_id).balance) for number, order_id in ctx.db.execute(select(Order.number, Order.id).order_by(Order.number))]
        return [[tuple(row) for row in rows], sorted(tuple(row) for row in ctx.db.execute(stock)), money]


@pytest.mark.story
def test_the_same_day_always_tells_the_same_story(thin_papers: None) -> None:
    day = date(2027, 5, 11)
    assert told(build_company(day)) == told(build_company(day))


# ---------------------------------------------------------------- the check itself


@pytest.mark.parametrize(
    ("change", "complaint"),
    [
        ("UPDATE stock_day SET booked = booked - 1 WHERE booked = 1", "but the orders say"),
        ("UPDATE reservation SET quantity = 2 WHERE quantity = 1", "1 on the plan, 2 reserved"),
        ("UPDATE order_line SET amount = amount + 1 WHERE position = 1", "version 1: lines"),
        ("UPDATE payment SET amount = amount + 0.01", "payments: the ledger says"),
        ("UPDATE order_version SET total = total + 5", "price: the ledger says"),
    ],
)  # fmt: skip
def test_the_check_notices_every_difference(company: CompanyFacts, change: str, complaint: str) -> None:
    booked(company, document(saturday(date.today())))
    with work_in(company) as ctx:
        assert checks.differences(ctx) == []
        ctx.db.execute(text(change))
        assert complaint in " / ".join(checks.differences(ctx))


# ---------------------------------------------------------------- daily work


def reminders(company: CompanyFacts, code: str) -> int:
    mine = select(func.count()).select_from(Email).where(Email.order_id == order_id(company, code), Email.kind == "reminder")
    with work_in(company) as ctx:
        return ctx.db.scalar(mine) or 0


def test_an_open_balance_is_reminded_twice_and_never_at_night(company: CompanyFacts) -> None:
    event = saturday(date.today())
    code = booked(company, document(event))
    due = event - timedelta(8)  # delivered on Friday, due seven days before
    for day, minute, expected in ((-4, 600, 0), (-3, 180, 0), (-3, 600, 1), (-3, 700, 1), (0, 600, 1), (1, 600, 2), (1, 900, 2), (3, 600, 2)):
        now = on_day(company, due + timedelta(day), minute)
        upkeep.look_after(now)
        assert reminders(now, code) == expected, f"{day} days from the due day, minute {minute}"


def test_a_company_that_is_being_built_is_left_alone() -> None:
    company = create_company(WorkspaceKind.DEMO, date(2027, 4, 6))
    with work_in(company) as ctx:
        enqueue(ctx.db, "send_email", company.id, email_id=1)
    run_all()
    delete_ended()
    with work_in(company) as ctx:
        assert ctx.db.scalar(select(Job.state).where(Job.workspace_id == company.id)) == JobState.WAITING
        ctx.db.get_one(Workspace, company.id).ends_at = utc_now() - timedelta(minutes=1)
    delete_ended()
    with work_in(shared_company()) as ctx:
        assert ctx.db.get(Workspace, company.id) is None
        assert ctx.db.scalar(select(Job.id).where(Job.workspace_id == company.id)) is None


def test_first_saturday_is_half_a_year_ahead() -> None:
    today_here = local_day(utc_now())
    assert first_saturday(today_here).weekday() == 5
    assert 182 <= (first_saturday(today_here) - today_here).days <= 188
