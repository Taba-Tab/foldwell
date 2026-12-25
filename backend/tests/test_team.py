"""The owner looks after the team: invitations, rights, and people who leave."""

import re
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models import Email, Member, MemberRole, Trip, TripCrew, Truck
from app.services.context import CompanyFacts, work_in
from tests.web import Someone

URL = "/api/office/team"
NEW = {"name": "Nia Castellanos", "email": "nia@example.com", "phone": "(619) 555-0148", "role": "crew"}
PASSWORD = "three yellow folding chairs"


@pytest.fixture
def owner(company: CompanyFacts) -> Someone:
    return Someone(company, MemberRole.OWNER)


def person(answer: dict, name: str) -> dict:
    return next(row for row in answer["people"] if row["name"] == name)


def token_of(company: CompanyFacts, address: str) -> str:
    with work_in(company) as ctx:
        letter = ctx.db.scalars(select(Email).where(Email.kind == "invitation", Email.to_address == address).order_by(Email.id.desc())).first()
        assert letter
        found = re.search(r"/office/invitation#([\w-]+)", letter.text_body)
    assert found
    return found[1]


def body(row: dict, **changes: object) -> dict:
    return {key: row[key] for key in ("name", "phone", "role")} | {"is_active": row["state"] != "left"} | changes


def test_an_invited_person_chooses_a_password_and_comes_in(company: CompanyFacts, owner: Someone) -> None:
    nia = person(owner.post(URL, NEW, 201), "Nia Castellanos")
    assert nia["state"] == "waiting"
    assert owner.post(URL, NEW, 409)["error"]["fields"]["email"]

    guest = Someone(company)
    assert guest.post("/api/session/invitation", {"token": token_of(company, "nia@example.com"), "password": "short"}, 422)
    assert guest.post("/api/session/invitation", {"token": token_of(company, "nia@example.com"), "password": PASSWORD}, 200)["role"] == "crew"
    guest.get("/api/crew/day", 200)
    guest.get(URL, 403)
    after = owner.get(URL)
    assert person(after, "Nia Castellanos")["state"] == "active"
    assert [line["action"] for line in after["history"][:2]] == ["joined", "invited"]
    # The link works once.
    Someone(company).post("/api/session/invitation", {"token": token_of(company, "nia@example.com"), "password": PASSWORD}, 410)


def test_a_new_invitation_ends_the_old_one(company: CompanyFacts, owner: Someone) -> None:
    nia = person(owner.post(URL, NEW, 201), "Nia Castellanos")
    old = token_of(company, "nia@example.com")
    owner.post(f"{URL}/{nia['id']}/link", {}, 200)
    Someone(company).post("/api/session/invitation", {"token": old, "password": PASSWORD}, 410)
    Someone(company).post("/api/session/invitation", {"token": token_of(company, "nia@example.com"), "password": PASSWORD}, 200)


def test_a_forgotten_password_is_replaced_and_old_browsers_are_out(company: CompanyFacts, owner: Someone) -> None:
    nia = person(owner.post(URL, NEW, 201), "Nia Castellanos")
    first, second = Someone(company), Someone(company)
    first.post("/api/session/invitation", {"token": token_of(company, "nia@example.com"), "password": PASSWORD}, 200)
    owner.post(f"{URL}/{nia['id']}/link", {}, 200)
    first.get("/api/crew/day", 200)
    second.post("/api/session/invitation", {"token": token_of(company, "nia@example.com"), "password": "another long password"}, 200)
    first.get("/api/crew/day", 401)
    second.get("/api/crew/day", 200)
    assert owner.get(URL)["history"][0]["action"] == "new password"
    owner.put(f"{URL}/{nia['id']}", body(nia, is_active=False), 200)
    assert owner.post(f"{URL}/{nia['id']}/link", {}, 409)["error"]["code"] == "not_in_team"


def test_who_leaves_is_out_at_once_and_off_the_trucks(company: CompanyFacts, owner: Someone) -> None:
    dele = person(owner.get(URL), "Dele Okoro")
    with work_in(company) as ctx:
        truck = ctx.db.scalars(select(Truck)).first()
        assert truck
        for days in (-1, 3):
            trip = Trip(workspace_id=ctx.workspace_id, truck_id=truck.id, day=ctx.today + timedelta(days=days))
            ctx.db.add(trip)
            ctx.db.flush()
            ctx.db.add(TripCrew(workspace_id=ctx.workspace_id, trip_id=trip.id, member_id=dele["id"]))
    phone = Someone(company, MemberRole.CREW, member_id=dele["id"])
    phone.get("/api/crew/day", 200)
    assert person(owner.get(URL), "Dele Okoro")["days"] == 1

    after = person(owner.put(f"{URL}/{dele['id']}", body(dele, is_active=False), 200), "Dele Okoro")
    assert (after["state"], after["days"]) == ("left", 0)
    phone.get("/api/crew/day", 401)
    with work_in(company) as ctx:
        # Yesterday keeps its people, because the past does not change.
        assert ctx.db.scalars(select(Trip.day).join(TripCrew, TripCrew.trip_id == Trip.id)).all() == [ctx.today - timedelta(days=1)]
    assert person(owner.put(f"{URL}/{dele['id']}", body(dele), 200), "Dele Okoro")["state"] == "active"


def test_who_leaves_before_joining_can_not_use_the_invitation(company: CompanyFacts, owner: Someone) -> None:
    nia = person(owner.post(URL, NEW, 201), "Nia Castellanos")
    owner.put(f"{URL}/{nia['id']}", body(nia, is_active=False), 200)
    Someone(company).post("/api/session/invitation", {"token": token_of(company, "nia@example.com"), "password": PASSWORD}, 410)


def test_a_new_role_counts_at_once(company: CompanyFacts, owner: Someone) -> None:
    priya = person(owner.get(URL), "Priya Raman")
    clerk = Someone(company, MemberRole.OFFICE, member_id=priya["id"])
    clerk.get("/api/office/today", 200)
    clerk.get(URL, 403)
    owner.put(f"{URL}/{priya['id']}", body(priya, role="owner"), 200)
    clerk.get(URL, 200)
    owner.put(f"{URL}/{priya['id']}", body(priya, role="crew"), 200)
    clerk.get("/api/office/today", 403)


def test_the_last_owner_can_not_lock_everybody_out(company: CompanyFacts, owner: Someone) -> None:
    me = next(row for row in owner.get(URL)["people"] if row["is_me"])
    for change in ({"role": "office"}, {"is_active": False}):
        assert owner.put(f"{URL}/{me['id']}", body(me, **change), 409)["error"]["code"] == "own_rights"
    renamed = owner.put(f"{URL}/{me['id']}", body(me, name="Ingrid Solano-Reyes"), 200)
    assert person(renamed, "Ingrid Solano-Reyes")["is_me"]
    assert renamed["history"][0]["old"] == "Ingrid Solano"


def test_two_owners_can_not_send_each_other_away(company: CompanyFacts, owner: Someone) -> None:
    people = owner.get(URL)["people"]
    me, priya = next(row for row in people if row["is_me"]), next(row for row in people if row["name"] == "Priya Raman")
    owner.put(f"{URL}/{priya['id']}", body(priya, role="owner"), 200)
    second = Someone(company, MemberRole.OWNER, member_id=priya["id"])
    owner.put(f"{URL}/{priya['id']}", body(priya, role="owner", is_active=False), 200)
    second.put(f"{URL}/{me['id']}", body(me, is_active=False), 401)
    with work_in(company) as ctx:
        assert ctx.db.scalars(select(Member.name).where(Member.role == MemberRole.OWNER, Member.is_active)).all() == ["Ingrid Solano"]


def test_foreign_ids_and_wrong_answers(owner: Someone) -> None:
    owner.put(f"{URL}/999999", {"name": "Nobody", "phone": "", "role": "crew", "is_active": True}, 404)
    owner.post(URL, NEW | {"role": "king"}, 422)
    owner.post(URL, NEW | {"email": "no address"}, 422)
