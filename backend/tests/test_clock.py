"""The two days a year on which the clocks change. The company works by the wall clock, the database counts in UTC."""

from datetime import UTC, date, datetime, timedelta

import pytest

from app.core import clock
from app.core.clock import at_local, local, local_day, moment_text, seconds_to
from app.services.context import CompanyFacts, work_in

from .helpers import booked, get_order, on_day, pieces_only, stock_differs

SPRING, AUTUMN = date(2027, 3, 14), date(2027, 11, 7)


@pytest.mark.parametrize(("day", "hour"), [(SPRING - timedelta(days=1), 16), (SPRING, 15), (AUTUMN - timedelta(days=1), 15), (AUTUMN, 16)])
def test_eight_in_the_morning_stays_eight_in_the_morning(day: date, hour: int) -> None:
    moment = at_local(day, 8 * 60)
    assert moment == datetime(day.year, day.month, day.day, hour, tzinfo=UTC)
    assert moment_text(moment) == "8 am"


@pytest.mark.parametrize(("day", "hours"), [(SPRING, 23), (SPRING + timedelta(days=1), 24), (AUTUMN, 25)])
def test_a_day_ends_at_midnight_however_long_it_was(day: date, hours: int) -> None:
    start, end = at_local(day, 0), at_local(day, 24 * 60)
    assert end - start == timedelta(hours=hours)
    assert local_day(end - timedelta(seconds=1)) == day
    assert local_day(end) == day + timedelta(days=1)


@pytest.mark.parametrize("day", [SPRING, SPRING + timedelta(days=1), AUTUMN, AUTUMN + timedelta(days=1)])
def test_another_day_of_the_demo_has_the_same_time_on_the_wall(day: date, monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime(2026, 12, 25, 18, 20, tzinfo=UTC)
    monkeypatch.setattr(clock, "utc_now", lambda: now)
    there = local(now + timedelta(seconds=seconds_to(day)))
    assert (there.date(), there.hour, there.minute) == (day, 10, 20)


@pytest.mark.parametrize("day", [SPRING, AUTUMN])
def test_an_event_on_such_a_day_is_booked_like_any_other(company: CompanyFacts, day: date) -> None:
    here = on_day(company, day - timedelta(days=60))
    order = get_order(here, booked(here, pieces_only(day, {"heater": 2})))
    assert order.delivery_day < day < order.pickup_day
    with work_in(here) as ctx:
        assert stock_differs(ctx) == []
