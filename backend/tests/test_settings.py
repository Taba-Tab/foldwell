"""The owner changes numbers. New quotes follow, and everything that was agreed before stays as it was."""

from dataclasses import fields
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.errors import AppError
from app.domain.planning.rules import EventKind
from app.models import Activity, DrivingTime, MemberRole, Order, Truck, Zone
from app.schemas.plans import Answers
from app.services.booking import cancel_terms
from app.services.catalog import zones
from app.services.company_settings import NORMAL, Terms
from app.services.context import CompanyFacts, work_in
from app.services.documents import terms_of
from app.services.orders import order_by_code
from app.services.plans import draw_event, problems
from app.services.pricing import quote_for
from app.services.settings_editor import ALL_FACTS, PARTS, save, with_values
from tests.helpers import book, document, pay, saturday
from tests.pages import Page
from tests.web import Someone, order_id

URL = "/api/office/settings"


@pytest.fixture
def owner(company: CompanyFacts) -> Someone:
    return Someone(company, MemberRole.OWNER)


def a_booking(company: CompanyFacts, weeks: int = 12) -> str:
    with work_in(company) as ctx:
        plan = document(saturday(ctx, weeks))
    code = book(company, plan, "rowan.ellis@example.com")
    pay(company, code)
    return code


def test_every_value_has_a_sentence_and_limits_that_hold_the_normal_value() -> None:
    assert set(ALL_FACTS) == {f"{section.name}.{one.name}" for section in fields(Terms) for one in fields(getattr(NORMAL, section.name))}
    assert {key.partition(".")[0] for key in ALL_FACTS} == {section for _, sections in PARTS.values() for section in sections}
    for key, fact in ALL_FACTS.items():
        section, _, name = key.partition(".")
        value = getattr(getattr(NORMAL, section), name)
        assert isinstance(value, str) or fact.low <= value <= fact.high, key
    # A mistake is shown at the field with this name, so no page may have the same name twice.
    for _, sections in PARTS.values():
        names = [key.partition(".")[2] for key in ALL_FACTS if key.partition(".")[0] in sections]
        assert len(names) == len(set(names))


def test_new_quotes_follow_and_old_orders_keep_everything(company: CompanyFacts, owner: Someone) -> None:
    code = a_booking(company)
    with work_in(company) as ctx:
        order = order_by_code(ctx, code)
        words, day = terms_of(ctx, order), order.event_date
        back = cancel_terms(ctx, order)
        before = quote_for(ctx, document(day)).total
    detail = owner.get(f"/api/office/orders/{order_id(company, code)}")
    owner.put(URL, {"values": {
        "prices.tax_percent": "8.875", "booking.deposit_percent": "60", "booking.balance_due_days": "20", "booking.full_payment_days": "30",
        "cancel.full_refund_days": "200", "cancel.half_deposit_days": "150",
    }})  # fmt: skip
    with work_in(company) as ctx:
        order = order_by_code(ctx, code)
        assert terms_of(ctx, order) == words
        assert cancel_terms(ctx, order) == back
        quote = quote_for(ctx, document(day))
        assert quote.total > before
        assert quote.deposit == (quote.total * Decimal("0.6")).quantize(Decimal("0.01"))
    after = owner.get(f"/api/office/orders/{order_id(company, code)}")
    assert after["money"]["due_on"] == detail["money"]["due_on"]
    assert after["plan"] == detail["plan"]
    assert after["cancel"] == detail["cancel"]


def test_the_history_names_old_and_new_with_their_units(owner: Someone) -> None:
    owner.put(URL, {"values": {"prices.exact_window": "95", "prices.tax_percent": "8", "trucks.start_minute": "06:30", "business.phone": "(619) 555-0199"}})
    lines = {line["action"]: (line["old"], line["new"]) for line in owner.get(URL)["history"]}
    assert lines == {
        "exact delivery hour": ("$85.00", "$95.00"), "sales tax": ("7.75%", "8%"), "trucks leave at": ("7 am", "6:30 am"),
        "phone": ("(619) 555-0142", "(619) 555-0199"),
    }  # fmt: skip
    # The website uses the same numbers.
    assert "(619) 555-0199" in Page(owner.client.get("/contact").text).text


def test_saving_the_same_value_changes_nothing(company: CompanyFacts, owner: Someone) -> None:
    owner.put(URL, {"values": {"prices.tax_percent": "7.750", "booking.quote_days": " 14 "}})
    assert owner.get(URL)["history"] == []


@pytest.mark.parametrize(("key", "text", "hint"), [
    ("prices.tax_percent", "7,75", "with a point"), ("prices.tax_percent", "21", "Between 0 and 20"), ("prices.tax_percent", "NaN", "enter a number"),
    ("booking.quote_days", "7.5", "whole number"), ("prices.tax_percent", "7.12345", "Three decimals"), ("trucks.start_minute", "25:00", "07:00"),
    ("trucks.start_minute", "02:00", "Between 4 am"), ("business.email", "office", "email address"), ("business.phone", "call me", "seven digits"),
    ("business.name", "", "Between 2"), ("booking.checkout_hold_minutes", "31", ""), ("booking.payment_page_minutes", "35", ""),
])  # fmt: skip
def test_a_wrong_value_gets_a_hint_at_its_field(owner: Someone, key: str, text: str, hint: str) -> None:
    if not hint:
        # 31 minutes are fine beside a payment page of 30. A page of 35 is not, because the hold is as long.
        if key == "booking.checkout_hold_minutes":
            owner.put(URL, {"values": {key: text}})
            return
        assert "longer" in owner.put(URL, {"values": {key: text}}, 422)["error"]["fields"]["checkout_hold_minutes"]
        return
    problem = owner.put(URL, {"values": {key: text}}, 422)["error"]
    assert hint in problem["fields"][key.partition(".")[2]]
    assert owner.get(URL)["history"] == []


def test_values_that_do_not_go_together_are_refused(owner: Someone) -> None:
    for values, field in (
        ({"cancel.half_deposit_days": "40"}, "half_deposit_days"), ({"booking.balance_due_days": "14"}, "full_payment_days"),
        ({"planning.round_spacing_min": "13"}, "round_spacing_min"), ({"planning.long_spacing": "8", "planning.long_spacing_min": "9"}, "long_spacing_min"),
    ):  # fmt: skip
        assert field in owner.put(URL, {"values": values}, 422)["error"]["fields"]
    owner.put(URL, {"values": {"booking.nothing": "1"}}, 404)


def test_an_example_shows_the_change_before_it_is_saved(owner: Someone) -> None:
    seen = owner.post(f"{URL}/look", {"values": {"planning.round_spacing": "14", "prices.tax_percent": "0"}, "example": "wedding"})
    assert Decimal(seen["then"]["total"]) != Decimal(seen["now"]["total"])
    assert seen["then"]["document"]["pieces"] != seen["now"]["document"]["pieces"]
    assert owner.get(URL)["history"] == []


def test_every_limit_still_gives_a_plan_that_can_be_built(company: CompanyFacts) -> None:
    """The owner may turn every drawing rule to its end. The automatic plan must still follow the rules it is checked with."""
    keys = [key for key in ALL_FACTS if key.startswith("planning.")]
    events = [(EventKind.GARDEN_WEDDING, 120), (EventKind.COMPANY_PICNIC, 90), (EventKind.CONFERENCE_LUNCH, 60), (EventKind.SCHOOL_FESTIVAL, 150)]
    with work_in(company) as ctx:
        usual = ctx.terms
        for key in keys:
            for limit in (ALL_FACTS[key].low, ALL_FACTS[key].high):
                try:
                    ctx.terms = with_values(usual, {key: f"{limit:g}"})
                except AppError as refused:
                    assert "Cannot be more" in str(refused.fields)
                    continue
                for kind, guests in events:
                    drawn = draw_event(ctx, Answers(kind=kind, guests=guests, event_date=saturday(ctx, 10)))
                    assert [problem.message for problem in problems(ctx, drawn) if problem.level == "error"] == [], (key, limit, kind)


# ---------------------------------------------------------------- towns

DEL_MAR = {"name": "Del Mar", "zips": ["92014"], "price": "130", "minutes": 22}


def test_a_new_town_has_a_price_a_page_and_ways_for_the_trucks(company: CompanyFacts, owner: Someone) -> None:
    town = owner.post(f"{URL}/towns", DEL_MAR)["towns"][-1]
    assert (town["name"], town["path"]) == ("Del Mar", "/areas/del-mar")
    page = Page(owner.client.get("/areas/del-mar").text)
    assert "Our trucks come to Del Mar too." in page.text
    assert "$130" in page.text
    assert "{" not in page.text
    assert "/areas/del-mar" in Page(owner.client.get("/areas").text).links
    with work_in(company) as ctx:
        quote = quote_for(ctx, document(saturday(ctx, 12), zip="92014"))
        assert next(line.amount for line in quote.price.lines if line.kind == "delivery") == 130
        assert ctx.db.scalar(select(DrivingTime.minutes).where(DrivingTime.start == "la-jolla", DrivingTime.goal == "del-mar")) == round((20 + 22) * 0.92)
    # Its texts can be edited like all others.
    assert "area/del-mar" in [one["key"] for one in owner.get("/api/office/website")["pages"]]


def test_a_zip_code_belongs_to_one_town(owner: Someone) -> None:
    taken = owner.post(f"{URL}/towns", DEL_MAR | {"zips": ["92014", "92037"]}, 409)["error"]
    assert "92037 belongs to La Jolla" in taken["fields"]["zips"]
    owner.post(f"{URL}/towns", DEL_MAR | {"name": "la jolla"}, 409)
    owner.post(f"{URL}/towns", DEL_MAR | {"zips": []}, 422)
    owner.post(f"{URL}/towns", DEL_MAR | {"zips": ["9201"]}, 422)


def test_a_new_delivery_price_leaves_old_orders_alone(company: CompanyFacts, owner: Someone) -> None:
    code = a_booking(company)
    with work_in(company) as ctx:
        town = ctx.db.scalars(select(Zone).where(Zone.code == "encinitas")).one()
        town_id, total = town.id, quote_for(ctx, document(saturday(ctx, 12))).total
    owner.put(f"{URL}/towns/{town_id}", {"name": "Encinitas", "zips": ["92024", "92007"], "price": "240", "minutes": 33})
    with work_in(company) as ctx:
        assert quote_for(ctx, document(saturday(ctx, 12))).total == total + Decimal("107.75")
        ways = {way.goal if way.start == "encinitas" else way.start: way.minutes for way in ctx.db.scalars(
            select(DrivingTime).where((DrivingTime.start == "encinitas") | (DrivingTime.goal == "encinitas")))}  # fmt: skip
    # The way from the warehouse is new, a measured short way stays, and an estimate follows.
    assert (ways["warehouse"], ways["carlsbad"], ways["coronado"]) == (33, 14, round((33 + 25) * 0.92))
    assert owner.get(f"/api/office/orders/{order_id(company, code)}")["plan"]["total"] == str(total)


def test_a_town_without_zip_codes_leaves_the_website_and_keeps_its_orders(company: CompanyFacts, owner: Someone) -> None:
    code = a_booking(company)
    with work_in(company) as ctx:
        town_id = ctx.db.scalars(select(Zone.id).where(Zone.code == "encinitas")).one()
    owner.put(f"{URL}/towns/{town_id}", {"name": "Encinitas", "zips": [], "price": "140", "minutes": 30})
    gone = owner.client.get("/areas/encinitas", follow_redirects=False)
    assert (gone.status_code, gone.headers["location"]) == (302, "/areas")
    for path in ("/", "/areas", "/prices-and-terms", "/areas/la-jolla", "/sitemap.xml"):
        answer = owner.client.get(path)
        assert answer.status_code == 200
        assert "/areas/encinitas" not in answer.text
    assert owner.get(f"/api/office/orders/{order_id(company, code)}")["stops"]
    with work_in(company) as ctx:
        assert len(zones(ctx)) == 7


# ---------------------------------------------------------------- trucks


def test_trucks_come_and_go(company: CompanyFacts, owner: Someone) -> None:
    trucks = owner.post(f"{URL}/trucks", {"name": "Hem", "volume": 1200, "weight": 7000})["trucks"]
    hem = trucks[-1]
    assert (hem["name"], hem["is_active"]) == ("Hem", True)
    owner.post(f"{URL}/trucks", {"name": "crease", "volume": 1200, "weight": 7000}, 409)
    code = a_booking(company)
    with work_in(company) as ctx:
        order = ctx.db.scalars(select(Order).where(Order.code == code)).one()
        day = order.delivery_day
    stop = next(one for one in owner.get(f"/api/office/trucks?day={day}")["waiting"] if one["order_id"] == order.id)
    owner.post(f"/api/office/trucks/stops/{stop['id']}", {"truck_id": hem["id"], "day": str(day), "position": 0})
    off = {"name": "Hem", "volume": 1200, "weight": 7000, "is_active": False}
    assert "1 stop is still planned" in owner.put(f"{URL}/trucks/{hem['id']}", off, 409)["error"]["message"]
    owner.post(f"/api/office/trucks/stops/{stop['id']}", {"truck_id": None, "day": str(day), "position": 0})
    owner.put(f"{URL}/trucks/{hem['id']}", off)
    assert "Hem" not in [truck["name"] for truck in owner.get(f"/api/office/trucks?day={day + timedelta(days=30)}")["trucks"]]
    owner.post(f"/api/office/trucks/stops/{stop['id']}", {"truck_id": hem["id"], "day": str(day), "position": 0}, 404)


def test_the_last_truck_stays(company: CompanyFacts, owner: Someone) -> None:
    trucks = owner.get(f"{URL}")["trucks"]
    for truck in trucks[:-1]:
        owner.put(f"{URL}/trucks/{truck['id']}", {key: truck[key] for key in ("name", "volume", "weight")} | {"is_active": False})
    last = trucks[-1]
    owner.put(f"{URL}/trucks/{last['id']}", {key: last[key] for key in ("name", "volume", "weight")} | {"is_active": False}, 409)
    with work_in(company) as ctx:
        assert len(list(ctx.db.scalars(select(Truck).where(Truck.is_active)))) == 1


def test_only_the_owner_sees_and_changes_settings(company: CompanyFacts) -> None:
    office = Someone(company, MemberRole.OFFICE)
    office.get(URL, 403)
    office.put(URL, {"values": {"prices.tax_percent": "0"}}, 403)
    office.post(f"{URL}/towns", DEL_MAR, 403)
    Someone(company).get(URL, 401)


def test_a_setting_that_was_put_back_leaves_no_row(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        save(ctx, {"booking.quote_days": "21"})
        save(ctx, {"booking.quote_days": "14"})
        assert ctx.terms == NORMAL
        assert len(list(ctx.db.scalars(select(Activity).where(Activity.subject == "setting")))) == 2
