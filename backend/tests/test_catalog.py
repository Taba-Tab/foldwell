"""The owner changes the catalog, and everything follows: website, planner, prices, stock and trucks."""

from collections.abc import Iterator
from io import BytesIO
from typing import Any

import pytest
from PIL import Image
from sqlalchemy import select

from app.data.catalog import ITEMS
from app.domain.planning.layout import Wishes, draw
from app.domain.planning.pieces import MARKS, NEVER_DRAWN, PATTERNS, bill
from app.domain.planning.rules import EventKind, Seating, Style
from app.models import Activity, Item, MemberRole
from app.schemas.office import ItemIn, NewItemIn
from app.schemas.plans import PieceModel, PlanDocument
from app.services import item_editor
from app.services.catalog import load_catalog
from app.services.context import CompanyFacts, Context, work_in
from app.services.orders import document_of, version_of
from app.services.pictures import clean_picture
from app.services.plans import look_at, new_guests, problems
from tests.helpers import booked, get_order, pieces_only, saturday, save_plan
from tests.web import Someone

CODES = {item.code for item in ITEMS}


def velvet(**changes: Any) -> dict[str, Any]:
    """A new chair that is drawn like the wooden one."""
    return {
        "name": "Velvet chair", "group": "chairs", "price": "12.50", "width": "1.6", "depth": "1.7", "height": "3.1", "weight": "11", "volume": "1.4",
        "setup_price": "1", "replace_price": "120", "drawn_like": "chair-chiavari", "owned": 200,
    } | changes  # fmt: skip


def fire_pit(**changes: Any) -> dict[str, Any]:
    """A new thing without a drawing. It is drawn as a box with its size."""
    size = {"width": "3", "depth": "3", "height": "1.5", "weight": "80", "volume": "14", "replace_price": "190"}
    return {"name": "Fire pit", "group": "climate", "price": "95", "owned": 6} | size | changes


@pytest.fixture
def owner(company: CompanyFacts) -> Someone:
    return Someone(company, MemberRole.OWNER)


def add(ctx: Context, **fields: Any) -> Item:
    return item_editor.add_item(ctx, NewItemIn.model_validate(fields))


def picture_file() -> dict[str, Any]:
    data = BytesIO()
    Image.new("RGB", (800, 600), "#ffcf4d").save(data, "PNG")
    return {"file": ("photo.png", data.getvalue(), "image/png")}


# ---------------------------------------------------------------- what the planner needs


def all_drawings() -> Iterator[dict[str, int]]:
    for kind in EventKind:
        for style in Style:
            for seating in (None, *Seating):
                for guests in (10, 45, 120, 215, 300):
                    yield bill(draw(Wishes(kind, guests, style, seating=seating)).pieces)


def test_automatic_drawings_use_only_items_that_cannot_be_taken_out() -> None:
    used = {code for counts in all_drawings() for code in counts}
    assert used <= CODES - NEVER_DRAWN
    assert len(used) > 30


def test_every_pattern_is_an_item_or_a_mark_of_the_drawing() -> None:
    assert PATTERNS <= CODES
    assert not PATTERNS & MARKS


# ---------------------------------------------------------------- items of the owner on the drawing


def test_a_new_chair_can_stand_at_every_table_with_its_own_price(ctx: Context) -> None:
    add(ctx, **velvet())
    day = saturday(ctx)
    table = PieceModel(id="table-1", kind="round-table", x=0, y=0, seats=8, chair="chair-velvet", cloth="cloth-round-120")
    with pytest.raises(Exception, match="We do not rent this any more: chair-velvet"):
        look_at(ctx, PlanDocument(answers=pieces_only(day, {}).answers, pieces=[table]))
    table.chair = "velvet-chair"
    seen = look_at(ctx, PlanDocument(answers=pieces_only(day, {}, guests=10).answers, pieces=[table]))
    line = next(line for line in seen.price.lines if line.code == "velvet-chair")
    assert (line.quantity, str(line.unit_price), str(line.amount)) == (8, "12.50", "100.00")
    assert seen.document["models"] == {"velvet-chair": "chair-chiavari"}
    assert "8 chairs" in seen.words


def test_an_item_without_a_drawing_needs_the_ground_of_its_size(ctx: Context) -> None:
    add(ctx, **fire_pit())
    day = saturday(ctx)
    plan = PlanDocument(
        answers=pieces_only(day, {}).answers,
        pieces=[PieceModel(id=name, kind="single", size="fire-pit", x=x, y=0) for name, x in (("a", 0), ("b", 2.5))],
    )
    seen = look_at(ctx, plan)
    assert seen.document["models"] == {"fire-pit": "box:3x3x1.5"}
    assert any({"a", "b"} == set(found.pieces) for found in problems(ctx, plan))
    plan.pieces[1].x = 9
    assert not any({"a", "b"} == set(found.pieces) for found in problems(ctx, plan))


def test_what_a_browser_says_about_the_look_of_items_does_not_count(ctx: Context) -> None:
    add(ctx, **fire_pit())
    plan = PlanDocument(
        answers=pieces_only(saturday(ctx), {}).answers, pieces=[PieceModel(id="a", kind="single", size="fire-pit", x=0, y=0)],
        models={"fire-pit": "umbrella", "table-round-60": "sofa"},
    )  # fmt: skip
    assert look_at(ctx, plan).document["models"] == {"fire-pit": "box:3x3x1.5"}


def test_other_guests_keep_the_things_of_the_owner_where_they_are(ctx: Context) -> None:
    add(ctx, **fire_pit())
    said = pieces_only(saturday(ctx), {}, guests=40).answers
    pieces = [
        PieceModel(id="table-1", kind="round-table", x=0, y=0, seats=8, chair="chair-resin"),
        PieceModel(id="pit", kind="single", size="fire-pit", x=12, y=0),
    ]
    more = new_guests(ctx, PlanDocument(answers=said, pieces=pieces, touched=True), said, keep=True)
    pit = next(piece for piece in more.pieces if piece.id == "pit")
    assert (pit.size, pit.x, pit.y) == ("fire-pit", 12, 0)
    assert sum(piece.seats for piece in more.pieces) == 40
    look_at(ctx, more)
    assert not any("pit" in found.pieces for found in problems(ctx, more))


def test_an_order_keeps_an_item_that_is_not_rented_any_more(company: CompanyFacts, owner: Someone) -> None:
    with work_in(company) as ctx:
        add(ctx, **fire_pit())
        day = saturday(ctx)
    order = booked(company, pieces_only(day, {"fire-pit": 2, "table-round-60": 1}))
    owner.post("/api/office/catalog/items/fire-pit/active", {"is_active": False})
    with work_in(company) as ctx:
        with pytest.raises(Exception, match="We do not rent this any more: Fire pit"):
            look_at(ctx, pieces_only(day, {"fire-pit": 1}))
    found = get_order(company, order)
    changed = pieces_only(day, {"fire-pit": 2, "table-round-60": 3})
    seen = owner.post(f"/api/office/orders/{found.id}/look", {"document": changed.stored()})
    assert "fire-pit" in seen["counts"]
    with work_in(company) as ctx:
        assert document_of(version_of(ctx, get_order(company, order))).models == {"fire-pit": "box:3x3x1.5"}


# ---------------------------------------------------------------- the pages of the owner


def test_a_new_item_is_everywhere_at_once(company: CompanyFacts, owner: Someone) -> None:
    made = owner.post("/api/office/catalog/items", velvet(summary="Soft, green and heavier than it looks."), status=201)
    assert (made["code"], made["path"], made["model"], made["is_own"]) == ("velvet-chair", "/rentals/chairs-and-sofas/velvet-chair", "chair-chiavari", False)
    page = owner.get(made["path"])
    assert "Soft, green and heavier than it looks." in page.text
    assert "$12.50" in page.text
    # Without a picture of its own, it never shows the picture of another item. The drawing has its real size.
    assert "/pictures/items/day-chair-chiavari" not in page.text.split("Goes with it")[0]
    assert "19 in" in page.text
    shop = {item["code"]: item for group in owner.get("/api/catalog")["groups"] for item in group["items"]}
    assert shop["velvet-chair"]["model"] == "chair-chiavari"
    assert shop["chair-resin"]["model"] == ""
    assert "velvet-chair" in [item["code"] for item in owner.get("/api/office/stock")["items"]]
    assert "/rentals/chairs-and-sofas/velvet-chair" in owner.get("/sitemap.xml").text


def test_every_change_is_written_down_with_old_and_new_value(owner: Someone) -> None:
    item = owner.get("/api/office/catalog/items/table-round-60")
    fields = item["fields"] | {"price": "14.50", "cleaning_days": 2, "name": "Round table for eight"}
    changed = owner.put("/api/office/catalog/items/table-round-60", fields)
    assert {(one["action"], one["old"], one["new"]) for one in changed["history"]} == {
        ("price", "$13.00", "$14.50"), ("cleaning days", "1", "2"), ("name", "Round table 60 inch", "Round table for eight"),
    }  # fmt: skip
    assert {one["actor"] for one in changed["history"]} == {"Ingrid Solano"}
    assert owner.put("/api/office/catalog/items/table-round-60", fields)["history"] == changed["history"]


def test_a_new_price_counts_for_new_quotes_only(company: CompanyFacts, owner: Someone) -> None:
    with work_in(company) as ctx:
        plan = pieces_only(saturday(ctx), {"table-round-60": 10})
        code = save_plan(ctx, plan)
    order = booked(company, plan)
    before = get_order(company, order)
    fields = owner.get("/api/office/catalog/items/table-round-60")["fields"]
    owner.put("/api/office/catalog/items/table-round-60", fields | {"price": "20"})
    lines = {line["code"]: line for line in owner.get(f"/api/plans/{code}")["price"]["lines"]}
    assert lines["table-round-60"]["unit_price"] == "20.00"
    agreed = owner.get(f"/api/office/orders/{before.id}")["plan"]["price"]["lines"]
    assert next(line for line in agreed if line["code"] == "table-round-60")["unit_price"] == "13.00"


def test_another_name_and_group_keep_all_old_addresses_alive(owner: Someone) -> None:
    fields = owner.get("/api/office/catalog/items/heater")["fields"]
    first = owner.get("/api/office/catalog/items/heater")["path"]
    second = owner.put("/api/office/catalog/items/heater", fields | {"address": "Gas heater, tall"})["path"]
    assert second == "/rentals/heaters-and-shade/gas-heater-tall"
    third = owner.put("/api/office/catalog/items/heater", fields | {"address": "gas-heater-tall", "group": "lights"})["path"]
    assert third == "/rentals/lights-and-power/gas-heater-tall"
    for old in (first, second):
        answer = owner.get(old, status=301)
        assert answer.headers["location"] == third
    groups = owner.put("/api/office/catalog/groups/lights", {"name": "Lights", "summary": "Bright.", "address": "lights"})["groups"]
    assert next(group for group in groups if group["code"] == "lights")["path"] == "/rentals/lights"
    assert owner.get(first, status=301).headers["location"] == "/rentals/lights/gas-heater-tall"
    assert "Bright." in owner.get("/rentals/lights").text


def test_a_picture_is_on_the_website_at_once_and_can_be_taken_back(owner: Someone) -> None:
    file = owner.client.post("/api/office/uploads", files=picture_file())
    assert file.status_code == 201
    assert owner.get(file.json()["url"]).headers["content-type"] == "image/webp"
    item = owner.post("/api/office/catalog/items/sofa/picture", {"file_id": file.json()["id"]})
    assert item["picture"] == file.json()["url"]
    assert file.json()["url"] in owner.get(item["path"]).text
    owner.post("/api/office/catalog/items/sofa/picture", {"file_id": 999_999_999}, status=422)
    back = owner.post("/api/office/catalog/items/sofa/picture", {"file_id": None})
    assert back["picture"] == "/pictures/items/day-sofa-small.avif"
    assert file.json()["url"] not in owner.get(item["path"]).text


def test_only_real_pictures_can_be_uploaded(owner: Someone) -> None:
    refused = owner.client.post("/api/office/uploads", files={"file": ("photo.png", b"<svg onload=alert(1)>", "image/png")})
    assert (refused.status_code, refused.json()["error"]["code"]) == (422, "no_picture")


def test_items_that_the_planner_draws_with_stay_in_the_catalog(owner: Someone) -> None:
    refused = owner.post("/api/office/catalog/items/table-round-60/active", {"is_active": False}, status=409)
    assert refused["error"]["code"] == "needed_for_drawing"
    path = owner.get("/api/office/catalog/items/fan")["path"]
    owner.post("/api/office/catalog/items/fan/active", {"is_active": False})
    owner.get(path, status=404)
    assert "fan" not in [item["code"] for group in owner.get("/api/catalog")["groups"] for item in group["items"]]
    owner.post("/api/office/catalog/items/fan/active", {"is_active": True})
    owner.get(path)


def test_an_item_can_be_deleted_only_while_nobody_has_used_it(company: CompanyFacts, owner: Someone) -> None:
    owner.post("/api/office/catalog/items", fire_pit(), status=201)
    owner.post("/api/office/catalog/items", velvet(substitutes=["chair-resin", "chair-chiavari"]), status=201)
    fields = owner.get("/api/office/catalog/items/chair-resin")["fields"]
    owner.put("/api/office/catalog/items/chair-resin", fields | {"substitutes": ["velvet-chair", "chair-folding"]})
    with work_in(company) as ctx:
        day = saturday(ctx)
    booked(company, pieces_only(day, {"fire-pit": 1, "table-round-60": 1}))
    assert owner.ask("DELETE", "/api/office/catalog/items/fire-pit", status=409)["error"]["code"] == "item_is_used"
    assert owner.ask("DELETE", "/api/office/catalog/items/sofa", status=409)["error"]["code"] == "own_item"
    owner.ask("DELETE", "/api/office/catalog/items/velvet-chair")
    owner.get("/api/office/catalog/items/velvet-chair", status=404)
    assert owner.get("/api/office/catalog/items/chair-resin")["fields"]["substitutes"] == ["chair-folding"]


@pytest.mark.parametrize(("changes", "field"), [
    ({"code": "tent-50x80"}, "code"), ({"code": "box"}, "code"), ({"code": "Fire Pit"}, "code"), ({"code": "sofa"}, "code"), ({"group": "fireworks"}, "group"),
    ({"drawn_like": "tent-40x60"}, "drawn_like"), ({"drawn_like": "string"}, "drawn_like"), ({"price": "-1"}, "price"), ({"width": "0"}, "width"),
    ({"name": "?"}, "name"), ({"substitutes": ["dragon"]}, "substitutes"),
])  # fmt: skip
def test_wrong_values_name_their_field(owner: Someone, changes: dict[str, Any], field: str) -> None:
    refused = owner.post("/api/office/catalog/items", fire_pit(**changes), status=(409, 422))
    assert any(field in name for name in refused["error"]["fields"]), refused


def test_two_items_with_the_same_name_get_two_codes_and_addresses(ctx: Context) -> None:
    first, second = add(ctx, **fire_pit()), add(ctx, **fire_pit())
    assert (first.code, second.code) == ("fire-pit", "fire-pit-2")
    assert (first.slug, second.slug) == ("fire-pit", "fire-pit-2")


def test_the_form_and_the_table_have_the_same_fields(ctx: Context) -> None:
    catalog = load_catalog(ctx)
    for item in catalog.items.values():
        assert set(item_editor.fields_of(catalog, item)) == set(ItemIn.model_fields)
        assert item_editor.change_item(ctx, item, ItemIn.model_validate(item_editor.fields_of(catalog, item))) == []
    assert ctx.db.scalars(select(Activity).where(Activity.subject == "item")).all() == []


def test_the_list_finds_items_by_words_codes_and_groups(owner: Someone) -> None:
    def found(query: str) -> list[str]:
        return [item["code"] for group in owner.get(f"/api/office/catalog?{query}")["groups"] for item in group["items"]]

    assert found("text=round+table") == ["table-round-60", "table-round-48"]
    assert found("text=TABLE-LONG") == ["table-long-8", "table-long-6"]
    assert found("group=floors&text=ramp") == ["access-ramp"]
    assert found("text=dragon") == []
    owner.post("/api/office/catalog/items/fan/active", {"is_active": False})
    assert found("text=fan") == []
    assert found("text=fan&old=true") == ["fan"]
    whole = owner.get("/api/office/catalog")
    assert (whole["count"], whole["old"], len(whole["names"])) == (45, 1, 8)


def test_a_picture_without_a_background_gets_a_white_one() -> None:
    data = BytesIO()
    Image.new("RGBA", (40, 40), (0, 0, 0, 0)).save(data, "PNG")
    with Image.open(BytesIO(clean_picture(data.getvalue()))) as painted:
        assert painted.convert("RGB").getpixel((20, 20)) == (255, 255, 255)


def test_the_office_looks_at_the_catalog_and_only_the_owner_changes_it(company: CompanyFacts) -> None:
    office = Someone(company, MemberRole.OFFICE)
    fields = office.get("/api/office/catalog/items/sofa")["fields"]
    assert len(office.get("/api/office/catalog")["groups"]) == 8
    for method, path, data in (
        ("PUT", "/items/sofa", fields), ("POST", "/items", fire_pit()), ("POST", "/items/fan/active", {"is_active": False}),
        ("POST", "/items/sofa/picture", {"file_id": None}), ("DELETE", "/items/sofa", None),
        ("PUT", "/groups/lights", {"name": "Lights"}), ("GET", "/choices", None),
    ):  # fmt: skip
        office.ask(method, f"/api/office/catalog{path}", data, status=403)
    assert office.client.post("/api/office/uploads", files=picture_file()).status_code == 403
