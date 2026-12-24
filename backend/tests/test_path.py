"""One order through the whole company, over the real routes: draw, book, sign, pay, truck, crew, returns, final invoice."""

from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select

from app.adapters.payments.simulator import Button, press
from app.core.clock import local_day, utc_now
from app.models import Email, MemberRole, Payment
from app.services.context import CompanyFacts, moment_of, work_in
from tests.helpers import on_day, saturday
from tests.web import Someone, work

DETAILS = {
    "name": "Imani Okafor", "email": "imani@example.com", "phone": "(619) 555-0117", "address": "48 Paper Lane, Encinitas", "ground": "grass",
    "place": {"gate": "4 ft wide, on the left", "slope": "flat"},
}  # fmt: skip


def report(stop: dict, kind: str, moment, **more) -> dict:
    return {"key": str(uuid4()), "stop_id": stop["id"], "kind": kind, "at": moment.isoformat(), "revision": stop["revision"], **more}


def test_one_order_from_the_drawing_to_the_final_invoice(company: CompanyFacts) -> None:
    visitor, office = Someone(company), Someone(company, MemberRole.OFFICE)
    day = saturday(local_day(utc_now()), 10)

    # The customer draws, saves and books.
    drawn = visitor.post("/api/plans/draw", {"kind": "garden-wedding", "guests": 80, "event_date": day.isoformat(), "zip": "92024"})
    plan = visitor.post("/api/plans", {"document": drawn["document"], "name": "Imani and Theo"})
    booking = visitor.post("/api/bookings", {"plan": plan["code"]})
    assert booking["step"] == "details" and booking["plan"]["total"] == drawn["price"]["total"]
    code, total = booking["code"], Decimal(drawn["price"]["total"])
    booking = visitor.post(f"/api/bookings/{code}/details", DETAILS)
    assert booking["step"] == "contract"
    booking = visitor.post(f"/api/bookings/{code}/sign", {"name": "Imani Okafor", "signature": [[[0.1, 0.5], [0.4, 0.2], [0.8, 0.6]]], "accepted": True})
    assert booking["step"] == "pay"
    assert Decimal(booking["due"]["amount"]) == (total * 40 / 100).quantize(Decimal("0.01"))

    # The page after the payment says "checking" until the message has arrived.
    url = visitor.post(f"/api/bookings/{code}/pay")["url"]
    payment = booking_payment(company)
    assert visitor.post(f"/api/bookings/{code}/check", {"payment": payment})["state"] == "open"
    press(url.rsplit("/", 1)[1], Button.PAY)
    work(company)
    assert visitor.get(f"/api/bookings/{code}")["step"] == "booked"

    # The portal is open at once, because this customer is new.
    events = visitor.get("/api/portal/events")
    assert [event["title"] for event in events] == [booking["title"]]
    order_id = events[0]["id"]
    event = visitor.get(f"/api/portal/events/{order_id}")
    assert event["next"]["action"] == "pay" and event["money"]["balance"] == str(total - Decimal(booking["due"]["amount"]))
    for name in ("contract-1.pdf", "invoice.pdf", f"receipt-{event['money']['entries'][-1]['id']}.pdf"):
        document = visitor.get(f"/api/portal/events/{order_id}/documents/{name}")
        assert document.content.startswith(b"%PDF")

    # The rest is paid, and the office puts both stops on a truck.
    rest = visitor.post(f"/api/portal/events/{order_id}/pay")["url"]
    press(rest.rsplit("/", 1)[1], Button.PAY)
    work(company)
    assert visitor.get(f"/api/portal/events/{order_id}")["money"]["balance"] == "0.00"
    detail = office.get(f"/api/office/orders/{order_id}")
    assert detail["is_signed"] and detail["customer"]["email"] == "imani@example.com"
    crew_member = office.get("/api/office/trucks")["people"][0]
    truck = office.get("/api/office/trucks")["trucks"][0]
    for stop in detail["stops"]:
        office.post(f"/api/office/trucks/stops/{stop['id']}", {"truck_id": truck["id"]})
        office.post("/api/office/trucks/trips", {"truck_id": truck["id"], "day": stop["day"], "crew": [crew_member["id"]]})

    # The morning of the delivery. The crew sees the stop, without any price.
    company = on_day(company, day - timedelta(days=1))
    crew = Someone(company, member_id=crew_member["id"])
    today = crew.get("/api/crew/day")
    assert "price" not in str(today).lower() and str(total) not in str(today)
    stop = today["trips"][0]["stops"][0]
    now = moment_of(company)
    signed = report(stop, "sign", now, name="Imani Okafor", signature=[[[0.1, 0.1], [0.9, 0.9]]])
    line = [report(stop, "loaded", now), report(stop, "leave", now), report(stop, "arrive", now), report(stop, "work_done", now), signed]
    assert {answer["outcome"] for answer in crew.post("/api/crew/actions", {"reports": line})["results"]} == {"saved"}
    assert {answer["outcome"] for answer in crew.post("/api/crew/actions", {"reports": line})["results"]} == {"known"}
    assert visitor.get(f"/api/portal/events/{order_id}")["state"] == "delivered"

    # The pickup, the count of the warehouse and the final invoice.
    company = on_day(company, day + timedelta(days=1))
    stop = next(stop for trip in crew.get("/api/crew/day")["trips"] for stop in trip["stops"] if stop["kind"] == "pickup")
    now = moment_of(company)
    line = [report(stop, "leave", now), report(stop, "arrive", now), report(stop, "work_done", now), report(stop, "sign", now, name="Imani Okafor")]
    crew.post("/api/crew/actions", {"reports": line})
    assert any(task["kind"] == "returns" for task in office.get("/api/office/today")["soon"])
    office.post(f"/api/office/orders/{order_id}/all-back")
    closed = office.post(f"/api/office/orders/{order_id}/close")
    assert closed["state"] == "closed" and closed["money"]["balance"] == "0.00"
    event = visitor.get(f"/api/portal/events/{order_id}")
    assert [document["name"] for document in event["documents"]] == ["Contract, version 1", "Final invoice"]
    assert all(step["done"] for step in event["steps"])
    work(company)
    with work_in(company) as ctx:
        kinds = list(ctx.db.scalars(select(Email.kind).order_by(Email.id)))
    assert kinds == ["confirmation", "receipt", "on_the_way", "on_the_way", "thank_you"]


def booking_payment(company: CompanyFacts) -> int:
    with work_in(company) as ctx:
        return ctx.db.scalars(select(Payment.id).order_by(Payment.id.desc())).first()
