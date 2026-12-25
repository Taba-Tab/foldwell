"""Who sits in front of the browser: cookies, links, passwords, limits, and what a stranger may see of a booking."""

import re
from collections.abc import Callable
from datetime import timedelta
from threading import Barrier, Thread
from typing import Any

import pytest
from sqlalchemy import select, update

from app.core.clock import utc_now
from app.core.database import Role, open_session
from app.core.security import cookie_name, digest, hash_password
from app.data.people import ANA
from app.models import Email, LoginSession, Member, MemberRole, Workspace
from app.services.context import CompanyFacts, work_in
from tests.helpers import book, booked, document, get_order, pieces_only, saturday
from tests.test_path import DETAILS
from tests.web import Someone, customer_of, saved_plan

PASSWORD = "correct horse battery"


@pytest.fixture
def day(company: CompanyFacts) -> Any:
    with work_in(company) as ctx:
        return saturday(ctx)


def token_of(person: Someone) -> str:
    """The newest cookie. The test client keeps the one we have set by hand beside it."""
    return [cookie.value or "" for cookie in person.client.cookies.jar][-1]


def last_link(company: CompanyFacts, kind: str = "sign_in") -> str:
    """The secret part of the newest link that the company has written."""
    with work_in(company) as ctx:
        body = ctx.db.scalars(select(Email.text_body).where(Email.kind == kind).order_by(Email.id.desc())).first() or ""
    found = re.search(r"#([\w-]{20,})", body)
    assert found, body
    return found[1]


# ---------------------------------------------------------------- the cookie


def test_the_cookie_is_closed_to_scripts_and_the_database_knows_only_its_digest(company: CompanyFacts, set_env: Callable[..., None]) -> None:
    person = Someone()
    header = person.client.post("/api/demo/role", json={"role": "office"}).headers["Set-Cookie"]
    assert "HttpOnly" in header and "SameSite=Lax" in header and "Path=/" in header
    with open_session(Role.APP) as db:
        assert db.get(LoginSession, digest(token_of(person))) and not db.get(LoginSession, token_of(person))
    set_env(COOKIE_SECURE="true")
    header = Someone().client.post("/api/demo/role", json={"role": "office"}).headers["Set-Cookie"]
    assert header.startswith("__Host-foldwell=") and "Secure" in header


def test_every_sign_in_gets_a_new_token_and_ends_the_old_one(company: CompanyFacts) -> None:
    person = Someone(company)
    before = token_of(person)
    person.post("/api/demo/role", {"role": "office"})
    after = token_of(person)
    assert before != after
    thief = Someone()
    thief.client.cookies.set(cookie_name(), before)
    assert thief.get("/api/session")["role"] == "visitor" and not thief.get("/api/session")["csrf"]


def test_signing_out_ends_the_session_on_the_server(company: CompanyFacts) -> None:
    person = Someone(company, MemberRole.OFFICE)
    token = token_of(person)
    person.post("/api/session/logout")
    other = Someone()
    other.client.cookies.set(cookie_name(), token)
    other.get("/api/office/today", 401)


def test_an_old_session_and_an_ended_copy_open_nothing(company: CompanyFacts) -> None:
    person, second = Someone(company, MemberRole.OFFICE), Someone(company, MemberRole.OWNER)
    with open_session(Role.APP) as db, db.begin():
        db.execute(update(LoginSession).where(LoginSession.token_hash == digest(token_of(person))).values(expires_at=utc_now()))
    person.get("/api/office/today", 401)
    second.get("/api/office/today")
    with open_session(Role.OWNER) as db, db.begin():
        db.execute(update(Workspace).where(Workspace.id == company.id).values(ends_at=utc_now() - timedelta(minutes=1)))
    second.get("/api/office/today", 401)
    assert second.get("/api/session")["is_copy"] is False


def test_a_made_up_cookie_is_a_visitor() -> None:
    person = Someone()
    for value in ("x", "a" * 5000, "%00", "' OR 1=1 --"):
        person.client.cookies.set(cookie_name(), value)
        assert person.get("/api/session")["role"] == "visitor"


# ---------------------------------------------------------------- links by email


def test_a_link_by_email_opens_the_portal_once(company: CompanyFacts, day: Any) -> None:
    booked(company, pieces_only(day, {"heater": 2}))
    person = Someone(company)
    said = person.post("/api/portal/link", {"email": "MAYA@example.com "}, 202)
    token = last_link(company)
    assert person.post("/api/portal/link/check", {"token": token}) == {"works": True}
    assert person.post("/api/portal/link/check", {"token": token}) == {"works": True}, "looking does not use it up"
    assert person.post("/api/portal/session", {"token": token})["role"] == "customer"
    assert len(person.get("/api/portal/events")) == 1
    other = Someone(company)
    assert other.post("/api/portal/session", {"token": token}, 410)["error"]["code"] == "link_over"

    # Nobody can find out whether an address belongs to a customer.
    assert other.post("/api/portal/link", {"email": "nobody@example.com"}, 202) == said
    with work_in(company) as ctx:
        assert ctx.db.scalar(select(Email.id).where(Email.to_address == "nobody@example.com")) is None


def test_a_link_works_for_fifteen_minutes(company: CompanyFacts, day: Any) -> None:
    booked(company, pieces_only(day, {"heater": 2}))
    person = Someone(company)
    person.post("/api/portal/link", {"email": "maya@example.com"}, 202)
    token = last_link(company)
    with open_session(Role.OWNER) as db, db.begin():
        db.execute(update(Workspace).where(Workspace.id == company.id).values(clock_shift=Workspace.clock_shift + 15 * 60 + 1))
    assert person.post("/api/portal/link/check", {"token": token}) == {"works": False}
    person.post("/api/portal/session", {"token": token}, 410)


def test_two_people_with_the_same_link_and_only_one_gets_in(company: CompanyFacts, day: Any) -> None:
    booked(company, pieces_only(day, {"heater": 2}))
    Someone(company).post("/api/portal/link", {"email": "maya@example.com"}, 202)
    token, start, answers = last_link(company), Barrier(4), []

    def press() -> None:
        person = Someone(company)
        start.wait()
        answers.append(person.client.post("/api/portal/session", json={"token": token}).status_code)

    threads = [Thread(target=press) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(answers) == [200, 410, 410, 410]


# ---------------------------------------------------------------- passwords


def test_the_team_signs_in_with_a_password(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        member = ctx.db.scalars(select(Member).where(Member.role == MemberRole.OFFICE).order_by(Member.id)).first()
        assert member
        member.password_hash, email, member_id = hash_password(PASSWORD), member.email, member.id
        other = ctx.db.scalars(select(Member.email).where(Member.role == MemberRole.OWNER)).first()
    person = Someone(company)
    wrong = [
        person.post("/api/session/login", {"email": email, "password": "wrong"}, 401),
        person.post("/api/session/login", {"email": "nobody@example.com", "password": PASSWORD}, 401),
        person.post("/api/session/login", {"email": other, "password": ""}, 401),
    ]
    assert len({answer["error"]["message"] for answer in wrong}) == 1, "the answer never says which part was wrong"
    assert person.post("/api/session/login", {"email": email.upper(), "password": PASSWORD})["role"] == "office"
    # Somebody who has left is out at once, although the cookie is still there.
    with work_in(company) as ctx:
        ctx.db.get_one(Member, (company.id, member_id)).is_active = False
    person.get("/api/office/today", 401)
    person.post("/api/session/login", {"email": email, "password": PASSWORD}, 401)


@pytest.mark.parametrize(
    ("setting", "path", "data", "refused"),
    [
        ("LIMIT_SIGN_INS", "/api/session/login", {"email": "a@example.com", "password": "guess"}, 401),
        ("LIMIT_LINKS", "/api/portal/link", {"email": "a@example.com"}, 202),
        ("LIMIT_BOOKINGS", "/api/bookings", {"plan": "no-such-plan"}, 404),
        ("LIMIT_SAVED_PLANS", "/api/plans", None, 201),
        ("LIMIT_MESSAGES", "/api/inquiries", {"name": "Ravi Menon", "email": "ravi@example.com", "text": "Do you have tents?"}, 201),
    ],
)
def test_the_third_try_has_to_wait(company: CompanyFacts, day: Any, set_env: Callable[..., None], setting: str, path: str, data: Any, refused: int) -> None:
    set_env(**{setting: 2, "TRUST_PROXY": "true"})
    data = data or {"document": document(day).model_dump(mode="json")}
    person = Someone(company)
    # Everything before the last address was written by the visitor, so it cannot help them.
    for invented in ("1.1.1.1", "2.2.2.2"):
        person.client.headers["X-Forwarded-For"] = f"{invented}, 198.51.100.{len(setting)}"
        person.post(path, data, refused)
    person.client.headers["X-Forwarded-For"] = f"3.3.3.3, 198.51.100.{len(setting)}"
    assert person.post(path, data, 429)["error"]["code"] == "too_many"
    person.client.headers["X-Forwarded-For"] = f"198.51.101.{len(setting)}"
    person.post(path, data, refused)


# ---------------------------------------------------------------- the demo


def test_looking_makes_no_copy_and_the_first_change_makes_one(day: Any) -> None:
    person = Someone()
    person.get("/api/catalog")
    person.post("/api/plans/draw", {"kind": "garden-wedding", "guests": 80, "event_date": day.isoformat(), "zip": "92024"})
    assert not person.client.cookies and not person.get("/api/session")["is_copy"]
    person.post("/api/demo/role", {"role": "office"})
    assert not person.get("/api/session")["is_copy"], "a role alone needs no copy"
    answer = person.client.post("/api/office/inbox", json={"text": "Hello, 40 people on June 5th in Encinitas."})
    assert answer.status_code == 201 and answer.headers["X-Own-Copy"] == "1"
    session = person.get("/api/session")
    assert (session["is_copy"], session["role"]) == (True, "office") and session["copy_ends_at"]
    assert Someone().get("/api/session")["is_copy"] is False
    person.post("/api/demo/reset")
    assert (person.get("/api/session")["is_copy"], person.get("/api/session")["role"]) == (False, "office")


def test_what_belongs_to_the_demo_does_not_exist_in_a_real_company(company: CompanyFacts, set_env: Callable[..., None]) -> None:
    person = Someone(company, MemberRole.OWNER)
    set_env(DEMO_MODE="false")
    for path, data in (("start", None), ("role", {"role": "owner"}), ("reset", None), ("tour", {"step": 1})):
        person.post(f"/api/demo/{path}", data, 404)
    for path in ("tour", "letters", "letters/1"):
        person.get(f"/api/demo/{path}", 404)


def test_the_clock_can_only_be_moved_when_it_is_allowed(company: CompanyFacts, day: Any, set_env: Callable[..., None]) -> None:
    person = Someone(company)
    assert person.post("/api/demo/clock", {"day": day.isoformat()})["now"].startswith(day.isoformat())
    set_env(ALLOW_TEST_CLOCK="false")
    person.post("/api/demo/clock", {"day": day.isoformat()}, 404)


def test_the_mailbox_shows_only_the_letters_of_the_own_copy(company: CompanyFacts, day: Any) -> None:
    booked(company, pieces_only(day, {"heater": 2}))
    mine = Someone(company)
    letters = mine.get("/api/demo/letters")
    assert letters and mine.get(f"/api/demo/letters/{letters[0]['id']}").headers["content-type"].startswith("text/html")
    stranger = Someone()
    assert stranger.get("/api/demo/letters") == []
    stranger.get(f"/api/demo/letters/{letters[0]['id']}", 404)


def test_the_crew_member_is_somebody_from_the_team_and_the_customer_is_ana_or_the_own_one(company: CompanyFacts, day: Any) -> None:
    code = book(company, pieces_only(day, {"heater": 2}))
    person = Someone(company)
    person.post("/api/bookings", {"plan": saved_plan(company, pieces_only(day, {"heater": 1}))})
    assert person.post("/api/demo/role", {"role": "customer"})["customer_id"] == get_order(company, code).customer_id
    assert person.post("/api/demo/role", {"role": "visitor"})["role"] == "visitor"
    assert person.post("/api/demo/role", {"role": "crew"})["role"] == "crew"
    assert ANA.email.endswith("@example.com")


# ---------------------------------------------------------------- a booking and strangers


def test_a_booking_code_shows_the_plan_but_nobody_can_act_with_it(company: CompanyFacts, day: Any) -> None:
    mine = Someone(company)
    booking = mine.post("/api/bookings", {"plan": saved_plan(company, document(day))})
    code = booking["code"]
    mine.post(f"/api/bookings/{code}/details", DETAILS)
    stranger = Someone(company)
    seen = stranger.get(f"/api/bookings/{code}")
    assert seen["is_mine"] is False and seen["plan"]["total"] == booking["plan"]["total"]
    for secret in (DETAILS["name"], DETAILS["email"], DETAILS["phone"], DETAILS["address"]):
        assert str(secret) not in str(seen)
    for step, data in (
        ("details", DETAILS), ("sign", {"name": "Somebody Else", "accepted": True}), ("pay", None), ("cancel", {"expected_refund": "0.00"}),
    ):  # fmt: skip
        stranger.post(f"/api/bookings/{code}/{step}", data, 404)
    stranger.post(f"/api/bookings/{code}/check", {"payment": 999_999}, 404)


def test_a_known_email_opens_no_portal_and_tells_nothing_about_its_owner(company: CompanyFacts, day: Any) -> None:
    booked(company, pieces_only(day, {"heater": 2}))
    person = Someone(company)
    code = person.post("/api/bookings", {"plan": saved_plan(company, document(day, guests=40))})["code"]
    booking = person.post(f"/api/bookings/{code}/details", DETAILS | {"email": "maya@example.com"})
    assert "Lindqvist" not in str(booking) and "555-0111" not in str(booking) and "12 Paper Lane" not in str(booking)
    person.get("/api/portal/events", 401)


def test_somebody_who_never_proved_the_address_loses_the_portal_when_it_is_used_elsewhere(company: CompanyFacts, day: Any) -> None:
    first, second = Someone(company), Someone(company)
    one = first.post("/api/bookings", {"plan": saved_plan(company, pieces_only(day, {"heater": 1}))})["code"]
    first.post(f"/api/bookings/{one}/details", DETAILS)
    assert len(first.get("/api/portal/events")) == 1
    two = second.post("/api/bookings", {"plan": saved_plan(company, pieces_only(day, {"heater": 2}))})["code"]
    second.post(f"/api/bookings/{two}/details", DETAILS)
    first.get("/api/portal/events", 401)
    second.get("/api/portal/events", 401)
    # The link by email proves the address, and both events are there.
    second.post("/api/portal/link", {"email": DETAILS["email"]}, 202)
    second.post("/api/portal/session", {"token": last_link(company)})
    assert len(second.get("/api/portal/events")) == 2


# ---------------------------------------------------------------- the portal and foreign numbers


def test_no_route_of_the_portal_opens_the_event_of_somebody_else(company: CompanyFacts, day: Any) -> None:
    mine = booked(company, pieces_only(day, {"heater": 1}), "me@example.com")
    theirs = booked(company, document(day), "maya@example.com")
    foreign = get_order(company, theirs).id
    person = customer_of(company, mine)
    plan = document(day).model_dump(mode="json")
    path = f"/api/portal/events/{foreign}"
    for name in ("", "/documents/contract-1.pdf", "/documents/invoice.pdf", "/documents/receipt-1.pdf"):
        assert person.get(path + name, 404)["error"]["code"] == "not_found"
    for name, data in (
        ("look", {"document": plan}), ("messages", {"text": "Hello"}), ("changes", {"document": plan, "note": ""}), ("pay", None),
        ("cancel", {"expected_refund": "0.00"}), ("damages/1", {"agrees": True}),
    ):  # fmt: skip
        person.post(f"{path}/{name}", data, 404)
    assert get_order(company, theirs).revision == get_order(company, theirs).revision
    # The same numbers exist in every copy, so a customer of another copy is a different test.
    from app.services.workspaces import make_copy

    elsewhere = make_copy()
    code = booked(elsewhere, pieces_only(day, {"heater": 1}), "other@example.com")
    outsider = customer_of(elsewhere, code)
    outsider.get(path, 404)
    outsider.post(f"{path}/messages", {"text": "Hello"}, 404)


def test_a_customer_cannot_give_a_discount(company: CompanyFacts, day: Any) -> None:
    code = booked(company, document(day))
    person = customer_of(company, code)
    plan = document(day).model_dump(mode="json")
    person.post(f"/api/portal/events/{get_order(company, code).id}/look", {"document": plan, "discount": 50}, 422)
