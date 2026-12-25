"""The owner writes the guide, and teaches it the questions that it could not answer."""

from typing import Any

import pytest
from sqlalchemy import select

from app.adapters.assistant import SimpleRules
from app.core.clock import utc_now
from app.domain.reading.evidence import check
from app.domain.reading.facts import Fact, Name, Reading
from app.domain.reading.hide import Hidden
from app.models import AssistantCall, GuideArticle, MemberRole, Question
from app.services import help
from app.services.assistant_view import telling_words
from app.services.context import CompanyFacts, work_in
from app.services.drafts import save_draft, shop_of, text_of
from app.services.inbox import receive
from tests.pages import Page
from tests.web import Someone, work

GUIDE, ASSISTANT = "/api/office/guide", "/api/office/assistant"
GUSTS = "It could get really gusty up here in Julian. Who decides whether it stays up?"


@pytest.fixture
def owner(company: CompanyFacts) -> Someone:
    return Someone(company, MemberRole.OWNER)


@pytest.fixture
def visitor(company: CompanyFacts) -> Someone:
    return Someone(company)


def article_id(who: Someone, slug: str) -> int:
    with work_in(who.company) as ctx:
        return ctx.db.scalars(select(GuideArticle.id).where(GuideArticle.slug == slug)).one()


def new_article(**changes: Any) -> dict[str, Any]:
    text = "We bring no toilets ourselves.\n\nAsk **Clean Corner** two weeks before. A tent for {phone} is\n\n- dry\n- light"
    return {"title": "Can you bring toilets?", "topic": "Planning", "body": text, "other_words": "portable restroom"} | changes


# ---------------------------------------------------------------- writing


def test_the_list_holds_all_articles_by_topic(company: CompanyFacts, visitor: Someone) -> None:
    visitor.post("/api/help", {"question": "What happens if it rains?"}, 201)
    topics = Someone(company, MemberRole.OFFICE).get(GUIDE)["topics"]
    assert [topic["name"] for topic in topics][:2] == ["Planning", "Weather and ground"]
    assert sum(len(topic["articles"]) for topic in topics) == 25
    rows = {article["path"]: article for topic in topics for article in topic["articles"]}
    assert rows["/questions/rain"]["asked"] == 1 and rows["/questions/permit"]["asked"] == 0
    # The first line shows the numbers of today, as on the website.
    assert "40%" in rows["/questions/deposit"]["start"]
    # And it is read without the signs for links and lists.
    assert not [article["start"] for article in rows.values() if set(article["start"]) & set("[]{}*") or article["start"].startswith("-")]


def test_a_form_that_nobody_has_changed_writes_nothing(owner: Someone) -> None:
    for topic in owner.get(GUIDE)["topics"]:
        for row in topic["articles"]:
            found = owner.get(f"{GUIDE}/{row['id']}")
            same = found["fields"] | {"body": found["fields"]["body"].replace("\n", "\r\n")}
            assert owner.put(f"{GUIDE}/{row['id']}", same)["history"] == []


def test_a_change_is_on_the_website_at_once_and_the_old_text_is_kept(owner: Someone, visitor: Someone) -> None:
    path = f"{GUIDE}/{article_id(owner, 'rain')}"
    fields = owner.get(path)["fields"]
    owner.put(path, fields | {"body": "Rain is fine. Our roofs are <b>tight</b>.", "title": "And if it rains?"})
    page = Page(visitor.get("/questions/rain").text)
    assert page.headings[0][1] == "And if it rains?" and "Our roofs are <b>tight</b>." in page.words()
    found = owner.put(path, fields | {"body": "Second text about the rain.", "title": "And if it rains?"})
    assert [version["value"] for version in found["versions"]] == ["Second text about the rain.", "Rain is fine. Our roofs are <b>tight</b>.", fields["body"]]
    assert [version["by"] for version in found["versions"]] == ["Ingrid Solano", "Ingrid Solano", ""]
    # In the history the text is only named, because it is long.
    assert [(line["action"], line["old"], line["new"]) for line in found["history"]] == [
        ("text", "", ""), ("text", "", ""), ("title", fields["title"], "And if it rains?"),
    ]  # fmt: skip


def test_an_old_address_leads_to_the_new_one(owner: Someone, visitor: Someone) -> None:
    path = f"{GUIDE}/{article_id(owner, 'rain')}"
    assert owner.put(path, owner.get(path)["fields"] | {"address": "Wet Weather"})["path"] == "/questions/wet-weather"
    answer = visitor.client.get("/questions/rain", follow_redirects=False)
    assert (answer.status_code, answer.headers["location"]) == (301, "/questions/wet-weather")
    taken = owner.put(path, owner.get(path)["fields"] | {"address": "permit"}, 409)
    assert taken["error"]["fields"] == {"address": "Please choose another one."}


def test_a_new_article_answers_questions_at_once(owner: Someone, visitor: Someone) -> None:
    question = {"question": "Where can we get a portable toilet?"}
    assert visitor.post("/api/help", question, 201)["state"] == "nothing"
    article = owner.post(GUIDE, new_article(topic="Neighbors"), 201)
    assert article["path"] == "/questions/can-you-bring-toilets" and article["topics"][-1] == "Neighbors"
    assert visitor.post("/api/help", question, 201)["articles"][0]["path"] == article["path"]
    # The second one with the same title gets its own address.
    assert owner.post(GUIDE, new_article(), 201)["path"] == "/questions/can-you-bring-toilets-2"
    assert article["path"] in visitor.get("/sitemap.xml").text


def test_a_deleted_article_leads_to_all_questions(owner: Someone, visitor: Someone) -> None:
    code = visitor.post("/api/help", {"question": "What happens if it rains?"}, 201)["code"]
    owner.ask("DELETE", f"{GUIDE}/{article_id(owner, 'rain')}")
    answer = visitor.client.get("/questions/rain", follow_redirects=False)
    assert (answer.status_code, answer.headers["location"]) == (301, "/questions")
    assert "/questions/rain" not in visitor.get("/sitemap.xml").text
    # An answer from yesterday still opens. It just does not name the article any more.
    assert visitor.get(f"/questions?answer={code}").status_code == 200
    assert "rain" not in [one["slug"] for one in visitor.get(f"/api/help/{code}")["articles"]]
    # Somebody writes it again.
    assert owner.post(GUIDE, new_article(address="rain"), 201)["path"] == "/questions/rain"
    assert visitor.get("/questions/rain").status_code == 200


@pytest.mark.parametrize(
    ("changes", "field"),
    [({"title": "Hm"}, "title"), ({"body": "Too short"}, "body"), ({"topic": ""}, "topic"), ({"other_words": "x" * 1001}, "other_words")],
)
def test_an_article_needs_a_title_a_topic_and_a_text(owner: Someone, changes: dict[str, str], field: str) -> None:
    assert list(owner.post(GUIDE, new_article(**changes), 422)["error"]["fields"]) == [field]


@pytest.mark.parametrize(
    ("text", "mistake"),
    [
        ("We ask for {depositt} when you book.", "{depositt} stands for nothing."),
        ("Read [about the rain](/questions/rian) first.", "There is no page at /questions/rian."),
        ("Look at [the city](sandiego.gov) for it.", "The link to sandiego.gov does not work."),
        ("Everything about it is [here]() for you.", "The link to nothing does not work."),
    ],
)
def test_no_word_and_no_link_leads_nowhere(owner: Someone, text: str, mistake: str) -> None:
    assert owner.post(GUIDE, new_article(body=text), 422)["error"]["fields"]["body"].startswith(mistake)
    website = "/api/office/website/pages/idea/wedding"
    texts = {field["name"]: field["published"] for field in owner.get(website)["fields"]}
    assert owner.put(website, {"texts": texts | {"story": text}, "is_public": True}, 422)["error"]["fields"]["story"].startswith(mistake)


def test_links_to_pages_parts_and_old_addresses_are_fine(owner: Someone) -> None:
    path = f"{GUIDE}/{article_id(owner, 'rain')}"
    owner.put(path, owner.get(path)["fields"] | {"address": "wet-weather"})
    text = "[a](/plan) [b](/questions/rain) [c](/questions/wet-weather#top) [d](/rentals/?x=1) [e](https://example.com/x) [f](mailto:a@example.com) {deposit}"
    owner.post(GUIDE, new_article(body=text), 201)


def test_the_preview_shows_the_real_page_and_saves_nothing(company: CompanyFacts, owner: Someone, visitor: Someone) -> None:
    form = new_article() | {"body": "A **strong** word, a [link](/plan) and <script>alert(1)</script>"}
    page = owner.client.post("/preview/article", data=form)
    assert page.status_code == 200 and "Nobody else can see this page yet" in page.text
    assert "<strong>strong</strong>" in page.text and "<script>alert" not in page.text and "/plan" in Page(page.text).links
    assert visitor.client.post("/preview/article", data=form).status_code == 401
    assert Someone(company, MemberRole.OFFICE).client.post("/preview/article", data=form).status_code == 403
    with work_in(company) as ctx:
        assert len(list(ctx.db.scalars(select(GuideArticle)))) == 25


def test_only_the_owner_writes(company: CompanyFacts, owner: Someone) -> None:
    office, path = Someone(company, MemberRole.OFFICE), f"{GUIDE}/{article_id(owner, 'rain')}"
    office.post(GUIDE, new_article(), 403)
    office.put(path, new_article(), 403)
    office.ask("DELETE", path, None, 403)
    office.get(ASSISTANT, 403)


# ---------------------------------------------------------------- questions without an answer


def test_only_words_that_say_something_are_offered(company: CompanyFacts) -> None:
    texts = [GUSTS, "Do you have a bouncy castle? Call me: (619) 555-0123, dee@example.com", "and of the", "¿Hay baños portátiles?"]
    with work_in(company) as ctx:
        assert telling_words(ctx, texts) == [
            ["gusty", "decides", "whether", "stays"], ["bouncy", "castle", "call"], [], ["hay", "baños", "portátiles"],
        ]  # fmt: skip


def test_the_owner_teaches_the_guide_a_question(owner: Someone, visitor: Someone) -> None:
    code = visitor.post("/api/help", {"question": GUSTS}, 201)["code"]
    visitor.post("/api/help", {"question": "What happens if it rains?"}, 201)
    [question] = owner.get(f"{ASSISTANT}/questions")["questions"]
    assert question["text"] == GUSTS and question["words"] == "gusty decides whether stays"

    wind = article_id(owner, "wind")
    result = owner.post(f"{ASSISTANT}/questions/{question['id']}/teach", {"article": wind, "other_words": "gusty Gusty decides stays"})
    assert result["is_settled"] and result["finds"][0] == "How much wind can a tent take?"
    assert owner.get(f"{ASSISTANT}/questions")["count"] == 0
    assert owner.get(f"{GUIDE}/{wind}")["fields"]["other_words"].endswith("gusty Gusty decides stays")
    # The visitor who has kept the address of the answer sees it now, and so does the next one.
    assert visitor.get(f"/api/help/{code}")["articles"][0]["slug"] == "wind"
    assert visitor.post("/api/help", {"question": GUSTS}, 201)["articles"][0]["slug"] == "wind"


def test_too_few_words_do_not_settle_a_question(owner: Someone, visitor: Someone) -> None:
    visitor.post("/api/help", {"question": "Do you rent bouncy castles, fog machines and carousels?"}, 201)
    [question] = owner.get(f"{ASSISTANT}/questions")["questions"]
    path = f"{ASSISTANT}/questions/{question['id']}"
    assert owner.post(f"{path}/teach", {"article": article_id(owner, "rain"), "other_words": "fog"}) == {
        "text": question["text"],
        "is_settled": False,
        "finds": [],
    }
    assert owner.get(f"{ASSISTANT}/questions")["count"] == 1
    owner.post(f"{path}/put-away")
    assert owner.get(f"{ASSISTANT}/questions")["count"] == 0
    owner.post(f"{ASSISTANT}/questions/999999/put-away", None, 404)


def test_an_answer_that_was_not_enough_is_a_hint_too(company: CompanyFacts, owner: Someone, visitor: Someone) -> None:
    code = visitor.post("/api/help", {"question": "What happens if it rains?"}, 201)["code"]
    form = {"code": code, "question": "And who dries the chairs after the rain?", "name": "Dee Hollis", "email": "dee@example.com"}
    assert visitor.client.post("/questions", data=form, follow_redirects=False).status_code == 303
    [question] = owner.get(f"{ASSISTANT}/questions")["questions"]
    assert question["shown"] == ["What happens when it rains?"] and question["inquiry"]
    # Its article has learned something, so the question is dealt with, even when the search has not changed.
    assert owner.post(f"{ASSISTANT}/questions/{question['id']}/teach", {"article": article_id(owner, "rain")})["is_settled"]
    with work_in(company) as ctx:
        assert ctx.db.scalars(select(Question)).one().state == help.ARTICLES


# ---------------------------------------------------------------- corrections and cost


def test_corrected_values_stand_beside_the_read_ones(company: CompanyFacts, owner: Someone) -> None:
    text = "A birthday for 40 people in Ramona at 3 pm"
    with work_in(company) as ctx:
        inquiry = receive(ctx, "email", text, "Dee Hollis", "dee@example.com", subject="Birthday", is_read=False)
        facts = {Name.GUESTS: Fact(40, "40 people"), Name.TIME: Fact("15:00", "at 3 pm"), Name.PLACE: Fact("Ramona", "Ramona")}
        checked = check(Reading("en", facts), text_of(inquiry), ctx.today, shop_of(ctx))
        save_draft(ctx, inquiry, checked, Hidden(text_of(inquiry)), "rules", f"{SimpleRules.label}, because the limit of this month is reached")
        number = inquiry.id
    for name, value in (("time", "15:00-20:00"), ("cover", "tent"), ("guests", "40")):
        owner.put(f"/api/office/inbox/{number}/facts/{name}", {"value": value})
    found = owner.get(ASSISTANT)
    assert found["readers"] == [{"label": "Found by simple rules", "messages": 1, "values": 3, "wrong": 1, "missed": 1}]
    assert {(line["field"], line["read"], line["right"]) for line in found["corrections"]} == {("Time", "3 pm", "3 pm to 8 pm"), ("Cover", "", "Tent")}
    assert found["corrections"][0]["title"] == "Birthday"


def test_the_calls_of_the_month(company: CompanyFacts, owner: Someone) -> None:
    with work_in(company) as ctx:
        for outcome, cost, milliseconds in (("ok", "0.0300", 2000), ("refusal", "0.0100", 1000)):
            ctx.db.add(
                AssistantCall(
                    workspace_id=ctx.workspace_id, purpose="message", provider="claude", model="m", input_tokens=1, output_tokens=1, cost_usd=cost,
                    milliseconds=milliseconds, outcome=outcome, created_at=utc_now(),
                )
            )  # fmt: skip
    found = owner.get(ASSISTANT)
    assert found["calls"] == [{"name": "Messages read", "count": 2, "failed": 1, "cost": "0.04", "seconds": 1.5}]
    assert (found["state"]["state"], found["state"]["is_demo"]) == ("off", True)


def test_building_the_demo_never_asks_a_paid_assistant(company: CompanyFacts, monkeypatch: pytest.MonkeyPatch) -> None:
    class Paid:
        can_answer = True

    monkeypatch.setattr(help, "get_assistant", Paid)
    with work_in(company) as ctx:
        assert help.ask_guide(ctx, "What happens if it rains?", may_cost=False).state == help.ARTICLES
        assert help.ask_guide(ctx, "What happens if it rains?").state == help.WAITING
    work(company)
