"""The owner changes texts, pictures and addresses of the website from the office."""

from io import BytesIO
from typing import Any

import pytest
from PIL import Image
from sqlalchemy import func, select

from app.data.website import ALL_PAGES
from app.models import Activity, MemberRole, PageText
from app.services.context import CompanyFacts, work_in
from tests.pages import Page
from tests.web import Someone

WEDDING = "/api/office/website/pages/idea/wedding"


@pytest.fixture
def owner(company: CompanyFacts) -> Someone:
    return Someone(company, MemberRole.OWNER)


def words(who: Someone, path: str) -> str:
    return Page(who.get(path).text).words()


def texts_of(page: dict[str, Any]) -> dict[str, str]:
    """What the form shows: the draft, or else the published text."""
    return {field["name"]: field["published"] if field["draft"] is None else field["draft"] for field in page["fields"]}


def test_every_page_can_be_opened_from_the_list(owner: Someone) -> None:
    pages = owner.get("/api/office/website")["pages"]
    assert [page["key"] for page in pages] == list(ALL_PAGES)
    assert {page["kind"] for page in pages} == {"page", "idea", "area"}
    for page in pages:
        assert owner.get(page["path"]).status_code == 200, page["path"]
        assert (page["drafts"], page["changed"]) == (0, 0)


def test_a_form_that_nobody_has_changed_writes_nothing(company: CompanyFacts, owner: Someone) -> None:
    for key in ALL_PAGES:
        page = owner.get(f"/api/office/website/pages/{key}")
        # A browser sends line breaks in its own way.
        same = {name: text.replace("\n", "\r\n") for name, text in texts_of(page).items()}
        owner.put(f"/api/office/website/pages/{key}", {"texts": same, "is_public": True})
    with work_in(company) as ctx:
        assert not ctx.db.scalar(select(func.count()).select_from(PageText))


def test_from_the_draft_to_the_website(company: CompanyFacts, owner: Someone) -> None:
    visitor = Someone(company)
    page = owner.get(WEDDING)
    assert (page["path"], page["address"]) == ("/event-ideas/garden-wedding", "garden-wedding")
    page = owner.put(WEDDING, {"texts": texts_of(page) | {"name": "Wedding under oaks", "summary": "Shade is included."}})
    assert {field["name"]: field["draft"] for field in page["fields"] if field["draft"]} == {"name": "Wedding under oaks", "summary": "Shade is included."}

    assert "Wedding under oaks" not in words(visitor, "/event-ideas/garden-wedding?preview=1")
    preview = owner.get("/event-ideas/garden-wedding?preview=1").text
    assert "Wedding under oaks" in preview and "/office/website/idea/wedding" in Page(preview).links
    assert [one["drafts"] for one in owner.get("/api/office/website")["pages"] if one["key"] == "idea/wedding"] == [2]

    page = owner.put(WEDDING, {"texts": texts_of(page) | {"summary": "Shade costs nothing."}, "is_public": True})
    assert not [field for field in page["fields"] if field["draft"] is not None]
    seen = words(visitor, "/event-ideas/garden-wedding")
    assert "Wedding under oaks" in seen and "Shade costs nothing." in seen
    versions = owner.get("/api/office/website/history/idea/wedding/summary")["versions"]
    assert [version["value"] for version in versions] == ["Shade costs nothing.", ALL_PAGES["idea/wedding"].by_name["summary"].text]
    listed = next(one for one in owner.get("/api/office/website")["pages"] if one["key"] == "idea/wedding")
    assert (listed["name"], listed["drafts"], listed["changed"]) == ("Wedding under oaks", 0, 2)
    with work_in(company) as ctx:
        assert len(list(ctx.db.scalars(select(Activity).where(Activity.subject == "page_text")))) == 2


def test_drafts_can_be_thrown_away(owner: Someone) -> None:
    owner.put(WEDDING, {"texts": {"name": "First try", "summary": "Second try."}})
    owner.put("/api/office/website/pages/idea/gala", {"texts": {"name": "Another page"}})
    page = owner.ask("DELETE", "/api/office/website/drafts/idea/wedding")
    assert not [field for field in page["fields"] if field["draft"] is not None]
    assert [one["key"] for one in owner.get("/api/office/website")["pages"] if one["drafts"]] == ["idea/gala"]


def test_all_mistakes_are_named_together_and_nothing_is_saved(company: CompanyFacts, owner: Someone) -> None:
    wrong = {"name": " ", "title": "One\ntwo", "summary": "This one is fine.", "picture": "99999"}
    problem = owner.put(WEDDING, {"texts": wrong, "is_public": True}, 422)["error"]
    assert set(problem["fields"]) == {"name", "title", "picture"}
    assert "This one is fine." not in words(Someone(company), "/event-ideas/garden-wedding")
    assert owner.put(WEDDING, {"texts": {"colour": "blue"}}, 404)
    assert owner.get("/api/office/website/pages/idea/nothing", 404)


def test_an_own_picture_takes_the_place_of_the_paper_model(company: CompanyFacts, owner: Someone) -> None:
    file = BytesIO()
    Image.new("RGB", (1600, 900), "#7fb5ff").save(file, "JPEG")
    sent = owner.client.post("/api/office/uploads", files={"file": ("oaks.jpg", file.getvalue(), "image/jpeg")})
    assert sent.status_code == 201, sent.text
    owner.put(WEDDING, {"texts": {"picture": str(sent.json()["id"])}, "is_public": True})
    visitor = Someone(company)
    assert sent.json()["url"] in visitor.get("/event-ideas/garden-wedding").text
    assert visitor.get(sent.json()["url"]).headers["content-type"] == "image/webp"
    # Nothing in the field means: the paper model again.
    owner.put(WEDDING, {"texts": {"picture": ""}, "is_public": True})
    assert sent.json()["url"] not in visitor.get("/event-ideas/garden-wedding").text


def test_a_new_address_and_the_old_one_still_arrives(company: CompanyFacts, owner: Someone) -> None:
    page = owner.put("/api/office/website/addresses/idea/wedding", {"address": "Wedding under oaks"})
    assert (page["path"], page["address"]) == ("/event-ideas/wedding-under-oaks", "wedding-under-oaks")
    assert Someone(company).get("/event-ideas/garden-wedding", 301).headers["location"] == page["path"]
    taken = owner.put("/api/office/website/addresses/idea/wedding", {"address": "evening-gala"}, 409)["error"]
    assert set(taken["fields"]) == {"address"}
    owner.put("/api/office/website/addresses/prices-and-terms", {"address": "cheap"}, 409)
    with work_in(company) as ctx:
        line = ctx.db.scalars(select(Activity).where(Activity.subject == "page")).one()
        assert (line.old, line.new) == ("garden-wedding", "wedding-under-oaks")


@pytest.mark.parametrize("role", [None, MemberRole.CREW, MemberRole.OFFICE])
def test_only_the_owner_writes_the_website(company: CompanyFacts, role: MemberRole | None) -> None:
    someone = Someone(company, role)
    status = 401 if role is None else 403
    someone.get("/api/office/website", status)
    someone.get(WEDDING, status)
    someone.put(WEDDING, {"texts": {"name": "Mine now"}, "is_public": True}, status)
    someone.ask("DELETE", "/api/office/website/drafts/idea/wedding", None, status)
    someone.put("/api/office/website/addresses/idea/wedding", {"address": "mine"}, status)
