"""The two-minute tour: every step opens the right page as the right person, and what comes before it is really done."""

from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import func, select

from app.models import CrewAction, Order, Photo, Stop
from app.services.checks import differences
from app.services.context import CompanyFacts, work_in
from app.services.sessions import find_browser
from app.services.tour import finish_booking, first_event
from tests.helpers import document, get_order, saturday
from tests.web import Someone

ROLES = {1: "visitor", 2: "customer", 3: "office", 4: "crew", 5: "office"}


def company_of(person: Someone) -> CompanyFacts:
    browser = find_browser(next(iter(person.client.cookies.values())))
    assert browser is not None
    return browser.company


def go(person: Someone, step: int) -> str:
    goal: str = person.post("/api/demo/tour", {"step": step})["goal"]
    return goal


def strip(person: Someone) -> dict[str, Any]:
    tour: dict[str, Any] = person.get("/api/demo/tour")["tour"]
    return tour


def test_the_five_steps_in_a_fresh_browser() -> None:
    person = Someone()
    assert strip(person) is None
    assert go(person, 1) == "/"
    first = strip(person)
    assert (first["step"], first["is_done"], first["button"]) == (1, False, "Next: book it")
    assert "Change 80 guests to 120" in person.get("/").text

    booking = go(person, 2)
    assert booking.startswith("/booking/")
    facts = person.get(f"/api/bookings/{booking.split('/')[-1]}")
    assert (facts["guests"], facts["state"], facts["is_mine"]) == (120, "held", True)
    assert facts["example"]["details"]["name"] == "Paloma Quintero" and facts["example"]["signature"]

    assert go(person, 3) == "/office"
    third = strip(person)
    assert [step["is_done"] for step in third["steps"]] == [True, True, False, False, False]
    assert third["task"] == f"F-{facts['number']} needs a truck. Find it in the list and put it on one."
    needs = [task for task in person.get("/api/office/today")["now"] if task["kind"] == "truck"]
    assert any(str(facts["number"]) in task["text"] for task in needs)

    stop = go(person, 4)
    assert stop.startswith("/crew/stops/")
    day = person.get("/api/crew/day")
    assert day["today"] == facts["delivery_day"]
    assert int(stop.split("/")[-1]) in [one["id"] for trip in day["trips"] for one in trip["stops"]]

    order = go(person, 5)
    assert order == f"/office/orders/{facts['id']}#road"
    detail = person.get(f"/api/office/orders/{facts['id']}")
    assert detail["state"] == "delivered" and len(detail["photos"]) == 1
    delivery = next(one for one in detail["stops"] if one["kind"] == "delivery")
    assert (delivery["state"], delivery["signed_by"]) == ("done", "Paloma Quintero")
    assert detail["money"]["balance"] == "0.00"
    assert [step["is_done"] for step in strip(person)["steps"]] == [True, True, True, True, False]
    assert strip(person)["is_done"]
    with work_in(company_of(person)) as ctx:
        assert differences(ctx) == []


@pytest.mark.parametrize("step", [2, 3, 4, 5])
def test_every_step_can_be_the_first_one(step: int) -> None:
    person = Someone()
    page = go(person, step).split("#")[0]
    assert person.client.get(page).status_code == 200
    assert person.get("/api/session")["role"] == ("visitor" if step == 2 else ROLES[step])
    now = strip(person)
    assert now["step"] == step
    assert [one["is_done"] for one in now["steps"]] == [i < step for i in range(1, 6)]


def test_opening_a_step_again_does_nothing_twice() -> None:
    person = Someone()
    order = go(person, 5)
    assert go(person, 4).startswith("/crew/stops/")
    assert go(person, 5) == order
    assert go(person, 3).startswith("/office/trucks?day=")
    with work_in(company_of(person)) as ctx:
        assert ctx.db.scalar(select(func.count()).select_from(Order)) == 1
        assert ctx.db.scalar(select(func.count()).select_from(Photo)) == 1
        kinds = list(ctx.db.scalars(select(CrewAction.kind).order_by(CrewAction.id)))
        assert len(kinds) == len(set(kinds)) or kinds.count("signed") == 1
        assert differences(ctx) == []


def test_a_booking_that_was_begun_by_hand_is_only_finished() -> None:
    person = Someone()
    booking = go(person, 2).split("/")[-1]
    details = {"name": "Oskar Lindqvist", "email": "oskar@example.com", "phone": "(619) 555-0155", "address": "12 Example Road, Encinitas", "ground": "gravel"}
    person.post(f"/api/bookings/{booking}/details", details)
    go(person, 3)
    facts = person.get(f"/api/office/orders/{get_order(company_of(person), booking).id}")
    assert (facts["customer"]["name"], facts["ground"], facts["state"]) == ("Oskar Lindqvist", "gravel", "booked")


def test_an_event_in_half_a_year_gets_a_second_order_beside_it() -> None:
    """The clock should not jump over months, so the tour goes on with an order for this week, and says so."""
    person = Someone()
    go(person, 1)
    with work_in(company_of(person)) as ctx:
        day = saturday(ctx)
    plan = person.post("/api/plans", {"document": document(day).model_dump(mode="json"), "name": "Our own"})["code"]
    own = person.post("/api/bookings", {"plan": plan})["code"]
    person.client.get(f"/booking/{own}")
    assert strip(person)["step"] == 2
    go(person, 3)
    company = company_of(person)
    with work_in(company) as ctx:
        orders = list(ctx.db.scalars(select(Order).order_by(Order.id)))
        assert [order.event_date for order in orders] == [day, ctx.today + timedelta(2)]
        # Nobody has signed or paid for the visitor's own event. It stays as it was.
        assert orders[0].state == "held" and orders[1].state == "booked"
    finish_booking(company, own)
    task = strip(person)["task"]
    assert task.startswith("Your own event is on ") and f"F-{orders[1].number}, for tomorrow" in task


def test_leaving_and_starting_over() -> None:
    person = Someone()
    go(person, 3)
    assert go(person, 0) is None
    assert strip(person) is None
    go(person, 4)
    person.post("/api/demo/reset")
    again = strip(person)
    assert again["step"] == 1 and not any(step["is_done"] for step in again["steps"])


def test_nobody_else_pays_when_the_payment_is_a_real_test_card(monkeypatch: pytest.MonkeyPatch) -> None:
    class Stripe:
        name = "stripe"

    monkeypatch.setattr("app.services.tour.get_provider", Stripe)
    person = Someone()
    go(person, 2)
    problem = person.post("/api/demo/tour", {"step": 3}, status=409)
    assert problem["error"]["code"] == "pay_first"


def test_a_real_company_has_no_tour(set_env: Any) -> None:
    set_env(DEMO_MODE="false")
    person = Someone()
    assert person.client.get("/tour").status_code == 404
    person.get("/api/demo/tour", status=404)
    person.post("/api/demo/tour", {"step": 2}, status=404)


def test_the_first_event_of_the_tour_is_the_day_after_tomorrow(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        answers = first_event(ctx)
        assert (answers.guests, answers.event_date) == (80, ctx.today + timedelta(2))
        assert ctx.db.scalar(select(func.count()).select_from(Stop)) == 0
