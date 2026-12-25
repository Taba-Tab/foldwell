"""What the office does with one order, over the real routes: discounts, holds, wishes, refunds, and two people at the same time."""

from decimal import Decimal
from typing import Any

import pytest

from app.adapters.payments.simulator import Button
from app.models import MemberRole, OpenPoint, OrderState
from app.services.checks import differences
from app.services.context import CompanyFacts, work_in
from tests.helpers import book, booked, document, get_order, pay, pieces_only, saturday
from tests.test_path import DETAILS
from tests.web import Someone, customer_of, order_id, saved_plan, work

NEW = {"name": "Ravi Menon", "email": "ravi@example.com", "phone": "(619) 555-0119"}


@pytest.fixture
def day(company: CompanyFacts) -> Any:
    with work_in(company) as ctx:
        return saturday(ctx)


@pytest.fixture
def office(company: CompanyFacts) -> Someone:
    return Someone(company, MemberRole.OFFICE)


def stored(plan: Any) -> dict[str, Any]:
    facts: dict[str, Any] = plan.model_dump(mode="json")
    return facts


# ---------------------------------------------------------------- quotes and discounts


def test_a_quote_becomes_a_booking_of_the_customer(company: CompanyFacts, office: Someone, day: Any) -> None:
    quote = office.post("/api/office/orders", NEW | {"document": stored(document(day)), "title": "Menon wedding"})
    assert (quote["state"], quote["title"], quote["customer"]["email"]) == ("quote", "Menon wedding", NEW["email"])
    customer = Someone(company)
    seen = customer.get(f"/api/bookings/{quote['code']}")
    assert seen["step"] == "quote" and "Ravi" not in str(seen)
    booking = customer.post("/api/bookings", {"quote": quote["code"]})
    assert booking["step"] in ("details", "contract") and booking["plan"]["total"] == quote["plan"]["total"]
    # A second click, and a second person with the same link, find the same order.
    assert customer.post("/api/bookings", {"quote": quote["code"]})["code"] == booking["code"]


def test_only_the_owner_gives_more_than_the_limit(company: CompanyFacts, office: Someone, day: Any) -> None:
    wish = NEW | {"document": stored(document(day))}
    looked = office.post("/api/office/orders/look", {"document": wish["document"], "discount": "10"})
    assert office.post("/api/office/orders", wish | {"discount": "15.01", "discount_reason": "A friend"}, 403)["error"]["code"] == "too_much_discount"
    assert office.post("/api/office/orders", wish | {"discount": "10"}, 422)["error"]["code"] == "no_reason"
    quote = office.post("/api/office/orders", wish | {"discount": "10", "discount_reason": "A school"})
    assert quote["plan"]["total"] == looked["price"]["total"] and Decimal(quote["discount"]["percent"]) == 10
    owner = Someone(company, MemberRole.OWNER)
    path = f"/api/office/orders/{quote['id']}/plan"
    change = {"document": wish["document"], "reason": "Agreed on the phone", "discount": "30", "discount_reason": "Fifth event", "revision": quote["revision"]}
    office.post(path, change, 403)
    assert owner.post(path, change)["discount"]["reason"] == "Fifth event"


def test_a_price_in_the_request_is_refused(office: Someone, day: Any) -> None:
    office.post("/api/office/orders", NEW | {"document": stored(document(day)), "total": "1.00"}, 422)
    office.post("/api/office/orders/look", {"document": stored(document(day)), "discount": "-5"}, 422)


# ---------------------------------------------------------------- holding


def test_the_office_holds_a_quote_for_some_days(company: CompanyFacts, office: Someone, day: Any) -> None:
    quote = office.post("/api/office/orders", NEW | {"document": stored(pieces_only(day, {"tent-40x80": 2}))})
    path = f"/api/office/orders/{quote['id']}/hold"
    assert office.post(path, {"days": 6, "reason": "They ask the family"}, 422)["error"]["code"] == "too_long"
    held = office.post(path, {"days": 3, "reason": "They ask the family"})
    assert held["state"] == "held" and held["hold"]["kind"] == "office"
    refused = Someone(company).post("/api/bookings", {"plan": saved_plan(company, pieces_only(day, {"tent-40x80": 1}))}, 409)
    assert refused["error"]["code"] == "not_free"
    booked(company, pieces_only(day, {"heater": 1}))
    other = office.get("/api/office/orders?state=booked")["orders"][0]
    office.post(f"/api/office/orders/{other['id']}/hold", {"days": 1, "reason": "Too late"}, 409)


# ---------------------------------------------------------------- two people in one order


def test_two_people_in_one_order_and_nobody_overwrites_the_other(company: CompanyFacts, office: Someone, day: Any) -> None:
    code = booked(company, document(day))
    owner, path = Someone(company, MemberRole.OWNER), f"/api/office/orders/{order_id(company, code)}"
    first, second = office.get(path), owner.get(path)
    place = {"name": "Maya Lindqvist", "phone": "(619) 555-0111", "title": "Lindqvist wedding", "address": "14 Paper Lane, Encinitas", "place": {}}
    office.post(f"{path}/contact", place | {"revision": first["revision"]})
    for name, data in (
        ("plan", {"document": stored(document(day, guests=90)), "reason": "More guests"}), ("contact", place | {"title": "Something else"}),
        ("cancel", {"reason": "Called off"}),
    ):  # fmt: skip
        conflict = owner.post(f"{path}/{name}", data | {"revision": second["revision"]}, 409)["error"]
        assert conflict["code"] == "changed_meanwhile" and conflict["revision"] == first["revision"] + 1
        assert {line["new"] for line in conflict["news"]} >= {"Lindqvist wedding", "14 Paper Lane, Encinitas"}
    now = owner.get(path)
    assert (now["title"], now["state"], now["version"]) == ("Lindqvist wedding", "booked", first["version"])


# ---------------------------------------------------------------- wishes of the customer


def test_a_wish_changes_nothing_before_the_office_says_yes(company: CompanyFacts, office: Someone, day: Any) -> None:
    code = booked(company, document(day))
    customer, number = customer_of(company, code), order_id(company, code)
    path = f"/api/portal/events/{number}"
    before = customer.get(path)
    after = customer.post(f"{path}/changes", {"document": stored(document(day, guests=100)), "note": "Twenty more friends"})
    assert after["plan"]["total"] == before["plan"]["total"] and after["changes"][0]["state"] == "open"
    first = after["changes"][0]["id"]
    # A second wish takes the place of the first one.
    second = customer.post(f"{path}/changes", {"document": stored(document(day, guests=90)), "note": ""})["changes"]
    change = next(wish["id"] for wish in second if wish["state"] == "open")
    assert len([wish for wish in second if wish["state"] == "open"]) == 1
    if first != change:
        office.post(f"/api/office/orders/{number}/changes/{first}", {"accept": True}, 409)
    answered = office.post(f"/api/office/orders/{number}/changes/{change}", {"accept": True, "answer": "With pleasure"})
    assert (answered["guests"], answered["version"]) == (90, 2)
    assert office.post(f"/api/office/orders/{number}/changes/{change}", {"accept": False}, 409)["error"]["code"] == "answered"
    new = customer.get(path)
    assert Decimal(new["money"]["balance"]) > Decimal(before["money"]["balance"]) and new["next"]["action"] == "sign"
    with work_in(company) as ctx:
        assert differences(ctx) == []


# ---------------------------------------------------------------- money back


def test_a_refund_by_the_office_has_a_limit_and_a_reason(company: CompanyFacts, office: Someone, day: Any) -> None:
    code = booked(company, document(day))
    path = f"/api/office/orders/{order_id(company, code)}"
    possible = Decimal(office.get(path)["money"]["can_refund"])
    office.post(f"{path}/refund", {"amount": str(possible + 1), "reason": "Too much"}, 422)
    office.post(f"{path}/refund", {"amount": "50.00", "reason": ""}, 422)
    office.post(f"{path}/refund", {"amount": "-50.00", "reason": "Wrong way"}, 422)
    office.post(f"{path}/refund", {"amount": "50.00", "reason": "One umbrella was torn"})
    work(company)
    money = office.get(path)["money"]
    assert (money["refunded"], Decimal(money["can_refund"])) == ("50.00", possible - 50)
    assert any(entry["kind"] == "refund" and entry["amount"] == "50.00" for entry in money["entries"])


def test_money_that_came_too_late_books_as_soon_as_something_is_free(company: CompanyFacts, office: Someone, day: Any) -> None:
    from app.services.holds import release_expired
    from app.services.workspaces import move_clock

    late = book(company, pieces_only(day, {"tent-40x80": 2}), "late@example.com")
    from app.services.context import SYSTEM
    from app.services.payments import start_payment

    reference = start_payment(company, SYSTEM, late).rsplit("/", 1)[1]
    company = move_clock(company, 36 * 60)
    release_expired(company)
    fast = booked(company, pieces_only(day, {"tent-40x80": 2}), "fast@example.com")
    from app.adapters.payments.simulator import press

    press(reference, Button.PAY)
    work(company)
    path = f"/api/office/orders/{order_id(company, late)}"
    assert office.get(path)["needs_person"] == "paid_too_late"
    assert office.post(f"{path}/book-again", None, 409)["error"]["code"] == "not_free"
    rival = office.get(f"/api/office/orders/{order_id(company, fast)}")
    office.post(f"/api/office/orders/{rival['id']}/cancel", {"reason": "They moved away", "revision": rival["revision"]})
    done = office.post(f"{path}/book-again")
    assert (done["state"], done["needs_person"]) == ("booked", "")
    with work_in(company) as ctx:
        assert differences(ctx) == []


# ---------------------------------------------------------------- small things


def test_a_note_a_message_and_a_point(company: CompanyFacts, office: Someone, day: Any) -> None:
    code = booked(company, document(day))
    customer, number = customer_of(company, code), order_id(company, code)
    path = f"/api/office/orders/{number}"
    office.post(f"{path}/notes", {"text": "The gate squeaks"})
    office.post(f"{path}/messages", {"text": "Your plan is ready."})
    seen = customer.get(f"/api/portal/events/{number}")
    assert "squeaks" not in str(seen) and seen["messages"][-1]["text"] == "Your plan is ready."
    customer.post(f"/api/portal/events/{number}/messages", {"text": "Thank you!"})
    office.post(f"{path}/seen")
    assert all(message["seen"] for message in office.get(path)["messages"] if message["author"] == "customer")
    with work_in(company) as ctx:
        point = OpenPoint(workspace_id=ctx.workspace_id, order_id=number, kind="broken", text="A pole is bent", created_at=ctx.now)
        ctx.db.add(point)
        ctx.db.flush()
        point_id = point.id
    office.post(f"/api/office/points/{point_id}/solve", {"text": "New pole is on the truck"})
    detail = office.get(path)
    assert all(row["is_solved"] for row in detail["points"]) and "New pole is on the truck" in str(detail["history"])


def test_details_that_were_typed_with_a_known_email_stay_with_the_order(company: CompanyFacts, office: Someone, day: Any) -> None:
    """The office sees both, and decides. The record of the real customer never changes by itself."""
    booked(company, pieces_only(day, {"heater": 2}))
    person = Someone(company)
    code = person.post("/api/bookings", {"plan": saved_plan(company, document(day, guests=40))})["code"]
    person.post(f"/api/bookings/{code}/details", DETAILS | {"email": "maya@example.com"})
    person.post(f"/api/bookings/{code}/sign", {"name": DETAILS["name"], "accepted": True})
    pay(company, code)
    path = f"/api/office/orders/{order_id(company, code)}"
    detail = office.get(path)
    assert detail["customer"]["name"] == "Maya Lindqvist" and detail["contact"]["name"] == DETAILS["name"]
    wish = {"name": "Imani O.", "phone": DETAILS["phone"], "title": detail["title"], "address": detail["address"], "place": {}, "revision": detail["revision"]}
    changed = office.post(f"{path}/contact", wish)
    assert changed["contact"]["name"] == "Imani O." and changed["customer"]["name"] == "Maya Lindqvist"
    assert get_order(company, code).state == OrderState.BOOKED


def test_searching_and_filters_of_the_list(company: CompanyFacts, office: Someone, day: Any) -> None:
    code = booked(company, document(day))
    number = get_order(company, code).number
    for text in ("lindqvist", f"F-{number}", str(number), "MAYA@example.com"):
        assert [row["number"] for row in office.get(f"/api/office/orders?text={text}")["orders"]] == [number], text
    assert office.get("/api/office/orders?text=nobody")["orders"] == []
    assert office.get("/api/office/orders?text=%25")["count"] == 0
    assert office.get("/api/office/orders?state=booked&when=coming")["count"] == 1
    office.get("/api/office/orders?page=0", 422)


def test_the_office_opens_every_document_of_an_order(company: CompanyFacts, office: Someone, day: Any) -> None:
    code = booked(company, document(day))
    detail = office.get(f"/api/office/orders/{order_id(company, code)}")
    assert len(detail["documents"]) >= 2
    for paper in detail["documents"]:
        assert office.get(f"/api/office/orders/{detail['id']}/documents/{paper['file']}").content.startswith(b"%PDF")
    office.get(f"/api/office/orders/{detail['id']}/documents/../../../.env", 404)
    office.get(f"/api/office/orders/{detail['id']}/documents/contract-9.pdf", 404)
