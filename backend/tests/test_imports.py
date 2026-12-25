"""Lists from a spreadsheet: reading files as they really are, clear mistakes, import in one step, undo, and the way out again."""

from decimal import Decimal
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from sqlalchemy import select

from app.core.settings import ROOT
from app.data.catalog import ITEMS
from app.domain.sheets import MOST_ROWS, Unreadable, guess, number, read_sheet, safe, write_sheet
from app.models import Activity, ImportBatch, Item, MemberRole
from app.services import imports, item_editor
from app.services.catalog import forget_catalog, load_catalog
from app.services.context import CompanyFacts, Context, work_in
from tests.helpers import booked, pieces_only, saturday
from tests.web import Someone

EXAMPLES = ROOT / "frontend" / "public" / "examples"
GOOD = (EXAMPLES / "items.csv").read_bytes()
TEN_MISTAKES = (EXAMPLES / "items-ten-mistakes.csv").read_bytes()


@pytest.fixture
def owner(company: CompanyFacts) -> Someone:
    return Someone(company, MemberRole.OWNER)


def send(who: Someone, data: bytes, status: int = 201, name: str = "list.csv") -> Any:
    answer = who.client.post("/api/office/imports", files={"file": (name, data, "text/csv")})
    assert answer.status_code == status, answer.text
    return answer.json()["error"] if status > 299 else answer.json()["id"]


def look(who: Someone, batch: int, query: str = "") -> dict[str, Any]:
    return dict(who.get(f"/api/office/imports/{batch}{query}"))


def catalog_now(company: CompanyFacts) -> dict[str, Any]:
    with work_in(company) as ctx:
        known = load_catalog(ctx)
        return {code: item_editor.fields_of(known, item) | {"owned": item.owned} for code, item in known.items.items()}


# ---------------------------------------------------------------- files


@pytest.mark.parametrize(
    "data",
    [
        "Code;Name\nsofa;Café chair\n".encode("utf-8-sig"),
        "Code,Name\r\nsofa,Café chair\r\n".encode("cp1252"),
        "Code\tName\nsofa\tCafé chair".encode("utf-16"),
        '\n\nCode,Name,,\n"sofa","Café chair",,\n,,,\n'.encode(),
    ],
)
def test_files_from_all_kinds_of_programs_are_read(data: bytes) -> None:
    sheet = read_sheet(data)
    assert sheet.head == ["Code", "Name"] and [cells for _, cells in sheet.rows] == [["sofa", "Café chair"]]


def test_lines_are_counted_as_the_spreadsheet_shows_them() -> None:
    sheet = read_sheet(b'Code,Name\n\nsofa,"Two\nlines"\nchair,One\n')
    assert [line for line, _ in sheet.rows] == [3, 5]


@pytest.mark.parametrize(
    ("data", "words"),
    [
        (b"", "The first line needs"),
        (b"Code,Name\n", "The first line needs"),
        (b"just a text\nwithout columns\n", "The first line needs"),
        (b"PK\x03\x04 anything", "Excel file"),
        (b"\x00\x01\x02\x03,\x00\n1,2", "not a CSV file"),
        (b"Code,Name\n" + b"a,b\n" * (MOST_ROWS + 1), "At most 1,000 rows"),
        (b"a,b\n" + b"x" * 1_000_001, "larger than 1 MB"),
    ],
)
def test_other_files_are_refused_with_a_way_out(data: bytes, words: str) -> None:
    with pytest.raises(Unreadable, match=words):
        read_sheet(data)


@given(st.binary(max_size=400) | st.text(max_size=300).map(str.encode))
def test_no_file_can_make_the_reader_stumble(data: bytes) -> None:
    try:
        sheet = read_sheet(data)
    except Unreadable:
        return
    assert all(len(cells) >= len(sheet.head) for _, cells in sheet.rows)


@pytest.mark.parametrize(
    ("text", "value"), [("4", "4"), ("$1,200.50", "1200.50"), (" 12 000 ", "12000"), ("-5", "-5"), (".5", "0.5"), ("1,234,567", "1234567")]
)
def test_numbers_as_people_write_them(text: str, value: str) -> None:
    assert number(text) == Decimal(value)


@pytest.mark.parametrize(
    ("text", "words"),
    [("4,50", "write 4.50"), ("62 lb", "only the number 62"), ("ask us", "enter a number"), ("1.200,50", "only the number 1.200"), ("", "enter a number")],
)
def test_an_unclear_number_is_never_guessed(text: str, words: str) -> None:
    with pytest.raises(ValueError, match=words):
        number(text)


@pytest.mark.parametrize("text", ["=1+1", "+1 619", "-2", "@SUM(A1)", "\t=1"])
def test_a_cell_that_looks_like_a_formula_becomes_harmless(text: str) -> None:
    assert safe(text) == f"'{text}"
    again = read_sheet(write_sheet(["Code", "Name"], [["x", text]]))
    assert again.rows[0][1] == ["x", text.strip()]


def test_columns_are_found_by_many_names_but_only_once() -> None:
    assert guess(["Qty.", "SKU", "Item", "item"], {"code": ("Code", "sku"), "name": ("Name", "item"), "owned": ("qty",), "price": ("Price",)}) == {
        "code": 1, "name": 2, "owned": 0,
    }  # fmt: skip


# ---------------------------------------------------------------- the two example files


def test_the_good_example_is_imported_and_undone(company: CompanyFacts, owner: Someone) -> None:
    before = catalog_now(company)
    batch = send(owner, GOOD, name="items.csv")
    preview = look(owner, batch)
    assert not [one["label"] for one in preview["fields"] if one["column"] is None], "every column is found by its name"
    assert preview["counts"] == {"new": 6, "change": 2}
    assert catalog_now(company) == before, "a preview changes nothing"
    changes = {row["code"]: row["changes"] for row in preview["rows"] if row["action"] == "change"}
    assert changes == {"sofa": [["number owned", "8", "10"]], "chafing-dish": [["price", "$16.00", "$17.50"]]}

    done = owner.post(f"/api/office/imports/{batch}/run", {"rows": 8})
    assert (done["state"], done["counts"], done["by"]) == ("done", {"new": 6, "change": 2}, "Ingrid Solano")
    now = catalog_now(company)
    assert len(now) == len(before) + 6 and now["sofa"] == before["sofa"] | {"owned": 10} and now["fire-pit"]["price"] == "45.00"
    visitor = Someone(company)
    assert "Fire pit, 30 inch" in visitor.get("/rentals/heaters-and-shade").text
    assert "fire-pit" in [item["code"] for group in visitor.get("/api/catalog")["groups"] for item in group["items"]]

    undone = owner.post(f"/api/office/imports/{batch}/undo")
    assert undone["state"] == "undone" and catalog_now(company) == before
    assert owner.post(f"/api/office/imports/{batch}/undo", status=409)["error"]["code"] == "not_imported"
    with work_in(company) as ctx:
        said = [line.action for line in ctx.db.scalars(select(Activity).where(Activity.subject == "import").order_by(Activity.id))]
    assert said == ["list imported", "import undone"]


def test_all_ten_mistakes_of_the_example_are_found(company: CompanyFacts, owner: Someone) -> None:
    batch = send(owner, TEN_MISTAKES)
    preview = look(owner, batch)
    assert not [one["label"] for one in preview["fields"] if one["column"] is None], "the names of another program are known"
    found = {row["line"]: row["problems"] for row in preview["rows"] if row["problems"]}
    assert all(len(problems) == 1 for problems in found.values()), found
    wanted = {
        3: ("Product", "This is missing."),
        4: ("Rate", "Please write 4.50 with a point."),
        5: ("Category", "We have no group Carpets."),
        6: ("SKU", "The code bench-wood is already in line 2."),
        7: ("Qty", "At least 0, please."),
        8: ("Qty", "Please enter a whole number."),
        9: ("Weight", "Please write only the number 62."),
        10: ("The whole line", "This line has 18 cells, but the first line has 17."),
        11: ("SKU", "Small letters, numbers and hyphens, for example popcorn-machine-2."),
        12: ("Replacement cost", "This is missing."),
    }
    assert found.keys() == wanted.keys()
    for line, (column, words) in wanted.items():
        assert found[line][0]["column"] == column and found[line][0]["text"].startswith(words), (line, found[line])
    assert look(owner, batch, "?wrong=true")["rows"] == [row for row in preview["rows"] if row["problems"]]

    # The two good rows can be imported without the others, and the list remembers what was left out.
    done = owner.post(f"/api/office/imports/{batch}/run", {"rows": 2})
    assert done["counts"] == {"new": 1, "change": 1, "wrong": 10}
    assert catalog_now(company).keys() - {item.code for item in ITEMS} == {"bench-wood"}


# ---------------------------------------------------------------- the rules


def test_the_exported_catalog_can_be_imported_again(company: CompanyFacts, owner: Someone) -> None:
    answer = owner.post("/api/office/exports/catalog")
    assert answer.headers["content-type"] == "text/csv; charset=utf-8" and "catalog-" in answer.headers["content-disposition"]
    preview = look(owner, send(owner, answer.content))
    assert preview["counts"] == {"same": 46}
    assert owner.post(f"/api/office/imports/{preview['id']}/run", {"rows": 0}, 422)["error"]["code"] == "nothing_to_import"
    # One price changed in the spreadsheet changes one price here.
    cheaper = answer.content.replace(b"chair-resin,", b"chair-resin,Plain chair", 1)
    preview = look(owner, send(owner, cheaper))
    assert preview["counts"] == {"same": 45, "change": 1}
    with work_in(company) as ctx:
        line = ctx.db.scalars(select(Activity).where(Activity.subject == "export")).one()
        assert (line.action, line.new, line.actor) == ("catalog exported", "46 rows", "Ingrid Solano")


def test_an_order_that_uses_a_new_item_keeps_the_import_for_good(company: CompanyFacts, owner: Someone) -> None:
    batch = send(owner, GOOD)
    owner.post(f"/api/office/imports/{batch}/run", {"rows": 8})
    with work_in(company) as ctx:
        plan = pieces_only(saturday(ctx, 8), {"fire-pit": 2})
    booked(company, plan, "fire@example.com")
    before = catalog_now(company)
    refused = owner.post(f"/api/office/imports/{batch}/undo", status=409)["error"]
    assert refused["code"] == "item_is_used" and "Fire pit, 30 inch" in refused["message"]
    assert catalog_now(company) == before and look(owner, batch)["state"] == "done"


def test_undo_keeps_what_somebody_has_changed_since(company: CompanyFacts, owner: Someone) -> None:
    batch = send(owner, b"Code,Price,Owned,Description\nsofa,99,9,Soft.\narmchair,55,,Softer.\n")
    before = catalog_now(company)
    owner.post(f"/api/office/imports/{batch}/run", {"rows": 2})
    page = owner.get("/api/office/catalog/items/sofa")
    owner.put("/api/office/catalog/items/sofa", page["fields"] | {"price": "111"})
    owner.post(f"/api/office/imports/{batch}/undo")
    now = catalog_now(company)
    assert now["sofa"] == before["sofa"] | {"price": "111.00"} and now["armchair"] == before["armchair"]


def test_a_list_never_takes_something_away_from_orders(company: CompanyFacts, owner: Someone) -> None:
    with work_in(company) as ctx:
        day = saturday(ctx, 9)
    booked(company, pieces_only(day, {"sofa": 6}), "sofa@example.com")
    preview = look(owner, send(owner, b"Code,Owned\nsofa,5\narmchair,1\n"))
    problem = preview["rows"][0]["problems"][0]
    assert problem["column"] == "Owned" and problem["text"].startswith("Orders need 6 of these on")
    assert [row["action"] for row in preview["rows"]] == ["wrong", "change"]
    assert look(owner, send(owner, b"Code,Owned\nsofa,6\n"))["counts"] == {"change": 1}


def test_the_catalog_of_this_moment_counts_and_not_the_one_of_the_preview(company: CompanyFacts, owner: Someone) -> None:
    batch = send(owner, b"Code,Price\nsofa,99\narmchair,55\n")
    assert look(owner, batch)["counts"] == {"change": 2}
    page = owner.get("/api/office/catalog/items/sofa")
    owner.put("/api/office/catalog/items/sofa", page["fields"] | {"price": "99"})
    refused = owner.post(f"/api/office/imports/{batch}/run", {"rows": 2}, 409)["error"]
    assert refused["code"] == "changed_meanwhile"
    assert look(owner, batch)["counts"] == {"change": 1, "same": 1}
    owner.post(f"/api/office/imports/{batch}/run", {"rows": 1})
    assert owner.post(f"/api/office/imports/{batch}/run", {"rows": 1}, 409)["error"]["code"] == "already_imported"


def test_columns_can_be_matched_by_hand(company: CompanyFacts, owner: Someone) -> None:
    batch = send(owner, b"Thing,Our fee\nsofa,99\n")
    preview = look(owner, batch)
    assert preview["columns"] == [{"title": "Thing", "sample": "sofa"}, {"title": "Our fee", "sample": "99"}]
    assert preview["rows"][0]["problems"][0] == {"column": "Code", "text": "Every item needs its own code."}
    preview = owner.put(f"/api/office/imports/{batch}/columns", {"columns": {"code": 0, "price": 1, "name": None}})
    assert preview["counts"] == {"change": 1} and preview["rows"][0]["changes"] == [["price", "$145.00", "$99.00"]]
    for wrong in ({"code": 2}, {"code": -1}, {"colour": 0}):
        assert owner.put(f"/api/office/imports/{batch}/columns", {"columns": wrong}, 422)["error"]["code"] == "unknown_column"


def test_a_new_file_replaces_the_one_that_was_never_imported(company: CompanyFacts, owner: Someone) -> None:
    first, second = send(owner, GOOD), send(owner, TEN_MISTAKES)
    owner.get(f"/api/office/imports/{first}", 404)
    assert [one["id"] for one in owner.get("/api/office/imports")["lists"]] == [second]
    assert send(owner, b"PK\x03\x04", 422)["fields"]["file"].startswith("This is an Excel file")


def test_the_largest_list_is_checked_and_imported_in_one_go(ctx: Context) -> None:
    rows = "".join(f"item-{i},Thing {i},Tables,{i % 50 + 1},5,20,2,2,2,10,3\n" for i in range(MOST_ROWS))
    data = "Code,Name,Group,Price,Owned,Replacement price,Width,Depth,Height,Weight,Volume\n" + rows
    batch = imports.upload(ctx, data.encode(), "large.csv")
    imports.run(ctx, batch, MOST_ROWS)
    forget_catalog(ctx)
    assert len(load_catalog(ctx).items) == 46 + MOST_ROWS
    assert len({item.position for item in ctx.db.scalars(select(Item))}) == 46 + MOST_ROWS
    imports.undo(ctx, batch)
    assert len(load_catalog(ctx).items) == 46


TRICKY = ["", "sofa", "SOFA", "tents", "Tents", "-1", "0", "1e9", "NaN", "Infinity", "12", "4.505", "=1+1", "tent-90x90", "chair", "x" * 500, "é", "\u200b"]
# A file with a zero character is refused before it gets here.
CELL = st.sampled_from(TRICKY) | st.text(st.characters(exclude_characters="\0", exclude_categories=["Cs"]), max_size=12)


@settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(st.lists(st.lists(CELL, min_size=17, max_size=17), min_size=1, max_size=6))
def test_no_cell_can_break_the_check(ctx: Context, rows: list[list[str]]) -> None:
    batch = ImportBatch(
        workspace_id=ctx.workspace_id, file_name="x.csv", state="open", columns=[column.label for column in imports.COLUMNS],
        mapping={column.key: i for i, column in enumerate(imports.COLUMNS)}, member_id=None, created_at=ctx.now,
    )  # fmt: skip
    ctx.db.add(batch)
    ctx.db.flush()
    ctx.db.add_all(imports.ImportRow(workspace_id=ctx.workspace_id, batch_id=batch.id, number=i, cells=cells) for i, cells in enumerate(rows, 2))
    ctx.db.flush()
    found = imports.check(ctx, batch)
    assert len(found) == len(rows) and all(one.action in ("new", "change", "same", "wrong") for one in found)
    assert all(bool(one.problems) == (one.action == "wrong") for one in found)


@pytest.mark.parametrize("role", [None, MemberRole.CREW, MemberRole.OFFICE])
def test_only_the_owner_imports_and_exports(company: CompanyFacts, owner: Someone, role: MemberRole | None) -> None:
    batch, someone, status = send(owner, GOOD), Someone(company, role), 401 if role is None else 403
    send(someone, GOOD, status)
    someone.get("/api/office/imports", status)
    someone.get(f"/api/office/imports/{batch}", status)
    someone.post(f"/api/office/imports/{batch}/run", {"rows": 8}, status)
    someone.post(f"/api/office/imports/{batch}/undo", None, status)
    someone.post("/api/office/exports/catalog", None, status)
    owner.post("/api/office/exports/secrets", None, 404)
