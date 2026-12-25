"""Customers in the office, and the list of everything that somebody has changed."""

from decimal import Decimal
from typing import Any

import pytest

from app.models import MemberRole
from app.services.context import CompanyFacts, work_in
from app.services.office_orders import find_or_add_customer
from tests.helpers import booked, document, saturday, save_plan
from tests.web import Someone, order_id


@pytest.fixture
def office(company: CompanyFacts) -> Someone:
    return Someone(company, MemberRole.OFFICE)


def add(company: CompanyFacts, name: str, email: str, company_name: str = "") -> int:
    with work_in(company) as ctx:
        return find_or_add_customer(ctx, name, email, "(619) 555-0133", company_name).id


def book_for(company: CompanyFacts, email: str, weeks: int = 9, **changes: Any) -> str:
    with work_in(company) as ctx:
        plan = document(saturday(ctx, weeks), **changes)
    return booked(company, plan, email)


def test_the_list_adds_up_the_money_of_every_customer(company: CompanyFacts, office: Someone) -> None:
    first, second = book_for(company, "ines@example.com", guests=40), book_for(company, "ines@example.com", 11, guests=60)
    add(company, "Zora Quill", "zora@example.com", "Quill and Sons")
    listed = {one["email"]: one for one in office.get("/api/office/customers")["customers"]}
    orders = [office.get(f"/api/office/orders/{order_id(company, code)}") for code in (first, second)]
    ines = listed["ines@example.com"]
    assert ines["events"] == 2 and ines["last"] == orders[1]["event_date"]
    assert Decimal(ines["total"]) == sum(Decimal(order["money"]["charged"]) for order in orders)
    assert Decimal(ines["open"]) == sum(Decimal(order["money"]["balance"]) for order in orders) > 0
    assert (listed["zora@example.com"]["events"], listed["zora@example.com"]["total"], listed["zora@example.com"]["last"]) == (0, "0.00", None)


@pytest.mark.parametrize(
    ("query", "names"),
    [
        ("text=quill", ["Zora Quill"]), ("text=555-0133 bram", ["Bram Osei"]), ("text=EXAMPLE.com&sort=name", ["Bram Osei", "Zora Quill"]),
        ("kind=company", ["Zora Quill"]), ("kind=open", []), ("text=%25", []), ("page=2", []),
        ("text=QUÍLL", ["Zora Quill"]), ("text=o_ei", []),
    ],
)  # fmt: skip
def test_customers_are_found_by_words_and_kind(company: CompanyFacts, office: Someone, query: str, names: list[str]) -> None:
    add(company, "Zora Quill", "zora@example.com", "Quill and Sons")
    add(company, "Bram Osei", "bram@example.com")
    assert [one["name"] for one in office.get(f"/api/office/customers?{query}")["customers"]] == names


def test_the_page_of_a_customer_shows_events_messages_and_history(company: CompanyFacts, office: Someone) -> None:
    code = book_for(company, "ines@example.com")
    office.ask("POST", "/api/inquiries", {"name": "Ines", "email": "Ines@Example.com", "text": "Can we also get a tent for the band?"})
    row = office.get("/api/office/customers?text=ines")["customers"][0]
    page = office.get(f"/api/office/customers/{row['id']}")
    assert [order["id"] for order in page["orders"]] == [order_id(company, code)]
    assert [message["start"] for message in page["messages"]] == ["Can we also get a tent for the band?"]
    assert page["history"] == []

    fields = {name: page[name] for name in ("name", "company_name", "email", "phone", "kind", "language", "note")}
    saved = office.put(f"/api/office/customers/{row['id']}", fields | {"kind": "planner", "note": "Always calls before ten.", "phone": "(619) 555-0177"})
    assert (saved["kind"], saved["note"], saved["phone"]) == ("planner", "Always calls before ten.", "(619) 555-0177")
    said = [(line["action"], line["old"], line["new"]) for line in saved["history"]]
    assert ("kind", "Family", "Wedding planner") in said and ("note", "", "Always calls before ten.") in said and len(said) == 3
    office.get("/api/office/customers/999999", 404)


def test_an_address_belongs_to_one_customer(company: CompanyFacts, office: Someone) -> None:
    add(company, "Zora Quill", "zora@example.com")
    bram = add(company, "Bram Osei", "bram@example.com")
    fields = {"name": "Bram Osei", "email": "ZORA@example.com", "phone": ""}
    refused = office.put(f"/api/office/customers/{bram}", fields, 409)["error"]
    assert refused["code"] == "email_taken" and refused["fields"]["email"].startswith("Zora Quill")
    assert office.get(f"/api/office/customers/{bram}")["email"] == "bram@example.com"


def test_a_new_address_closes_the_portal_for_the_old_one(company: CompanyFacts, office: Someone) -> None:
    book_for(company, "ines@example.com")
    row = office.get("/api/office/customers?text=ines")["customers"][0]
    customer, other = Someone(company, customer_id=row["id"]), Someone(company, customer_id=add(company, "Zora Quill", "zora@example.com"))
    assert len(customer.get("/api/portal/events")) == 1
    fields = {"name": row["name"], "email": row["email"], "phone": row["phone"]}
    office.put(f"/api/office/customers/{row['id']}", fields | {"name": "Ines Duarte"})
    customer.get("/api/portal/events")
    office.put(f"/api/office/customers/{row['id']}", fields | {"email": "new@example.com"})
    customer.get("/api/portal/events", 401)
    other.get("/api/portal/events")


def test_the_owner_sees_everything_that_was_changed(company: CompanyFacts, office: Someone) -> None:
    owner = Someone(company, MemberRole.OWNER)
    bram = add(company, "Bram Osei", "bram@example.com")
    office.put(f"/api/office/customers/{bram}", {"name": "Bram Osei-Mensah", "email": "bram@example.com", "phone": ""})
    page = owner.get("/api/office/catalog/items/sofa")
    owner.put("/api/office/catalog/items/sofa", page["fields"] | {"price": "150"})
    owner.post("/api/office/exports/catalog")
    everything = owner.get("/api/office/activity")
    assert [(line["name"], line["link"]) for line in everything["lines"][:2]] == [("", "/office/settings"), ("Sofa for three", "/office/catalog/sofa")]
    assert everything["actors"] == ["Ingrid Solano", "Tomás Beltrán"]
    lines = owner.get("/api/office/activity?area=customers")["lines"]
    assert [(line["name"], line["link"], line["action"]) for line in lines] == [
        ("Bram Osei-Mensah", f"/office/customers/{bram}", "phone"), ("Bram Osei-Mensah", f"/office/customers/{bram}", "name"),
    ]  # fmt: skip
    assert owner.get("/api/office/activity?actor=Ingrid Solano")["count"] == 2
    assert owner.get("/api/office/activity?text=$150")["lines"][0]["name"] == "Sofa for three"
    office.get("/api/office/activity", 403)


@pytest.mark.parametrize("role", [None, MemberRole.CREW])
def test_customers_are_for_the_office_only(company: CompanyFacts, role: MemberRole | None) -> None:
    bram, someone, status = add(company, "Bram Osei", "bram@example.com"), Someone(company, role), 401 if role is None else 403
    someone.get("/api/office/customers", status)
    someone.get(f"/api/office/customers/{bram}", status)
    someone.put(f"/api/office/customers/{bram}", {"name": "Me", "email": "me@example.com"}, status)


def test_a_customer_never_reads_the_note_about_them(company: CompanyFacts, office: Someone) -> None:
    code = book_for(company, "ines@example.com")
    row = office.get("/api/office/customers?text=ines")["customers"][0]
    office.put(f"/api/office/customers/{row['id']}", {"name": row["name"], "email": row["email"], "phone": row["phone"], "note": "Slow payer"})
    customer = Someone(company, customer_id=row["id"])
    for path in ("/api/portal/events", f"/api/portal/events/{order_id(company, code)}", f"/api/bookings/{code}", "/api/session"):
        assert "Slow payer" not in str(customer.get(path))


def test_saved_plans_do_not_need_a_customer(company: CompanyFacts, office: Someone) -> None:
    with work_in(company) as ctx:
        save_plan(ctx, document(saturday(ctx, 9)))
    assert office.get("/api/office/customers")["count"] == 0
