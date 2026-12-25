"""Questions of visitors: the guide is the only source, and what it does not know is said honestly."""

from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import func, select, update

from app.adapters.assistant import NoAnswer, Usage
from app.adapters.assistant.base import Passage, Sentence
from app.core.clock import utc_now
from app.models import AssistantCall, GuideArticle, Inquiry, Job, MemberRole, Question
from app.services import assistant, help
from app.services.context import CompanyFacts, work_in
from app.services.guide import is_about_own_order, search
from evaluation.questions import LATER, NOTHING, OWN_ORDER, QUESTIONS, Asked
from tests.pages import Page
from tests.web import Someone, work


class Fake:
    """Stands for an outside model: it answers what the test tells it to answer."""

    name, label, model, can_answer = "claude", "Read by Claude", "claude-opus-5-6", True

    def __init__(self, answer: list[Sentence] | Exception) -> None:
        self.answer_, self.seen = answer, list[tuple[str, list[Passage]]]()

    def most_it_can_cost(self, text: str) -> Decimal:
        return Decimal("0.05")

    def answer(self, question: str, passages: list[Passage]) -> tuple[list[Sentence], Usage]:
        self.seen.append((question, passages))
        if isinstance(self.answer_, Exception):
            raise self.answer_
        return self.answer_, Usage(900, 80, Decimal("0.0052"))


@pytest.fixture
def use(monkeypatch: pytest.MonkeyPatch) -> Callable[[Fake], Fake]:
    month = f"assistant:help-{utc_now().timestamp()}"
    monkeypatch.setattr(assistant, "_key", lambda: month)

    def put_in(fake: Fake) -> Fake:
        monkeypatch.setattr(assistant, "get_assistant", lambda: fake)
        monkeypatch.setattr(help, "get_assistant", lambda: fake)
        return fake

    return put_in


@pytest.fixture
def visitor(company: CompanyFacts) -> Someone:
    return Someone(company)


def ask(visitor: Someone, text: str) -> Any:
    """Asks and lets the background job answer."""
    code = visitor.post("/api/help", {"question": text}, 201)["code"]
    work(visitor.company)
    return visitor.get(f"/api/help/{code}")


# ---------------------------------------------------------------- the search


@pytest.mark.parametrize("asked", QUESTIONS, ids=lambda asked: asked.name)
def test_a_question_finds_its_article_or_nothing(company: CompanyFacts, asked: Asked) -> None:
    with work_in(company) as ctx:
        found = help.look_up(ctx, asked.text)
    first = found.articles[0].slug if found.state == help.ARTICLES else found.state
    assert first in asked.right


def test_new_questions_are_not_answered_worse_than_we_say(company: CompanyFacts) -> None:
    """docs/ai-evaluation.md names 5 of 8 for questions that were never used for improvements."""
    with work_in(company) as ctx:
        found = {asked.name: help.look_up(ctx, asked.text) for asked in LATER}
    right = [
        asked.name
        for asked in LATER
        if (found[asked.name].articles[0].slug if found[asked.name].state == help.ARTICLES else found[asked.name].state) in asked.right
    ]
    assert len(right) == 5


@pytest.mark.parametrize(
    ("text", "is_own"),
    [
        ("Where is my delivery?", True),
        ("When does our crew arrive?", True),
        ("Is order 1043 paid?", True),
        ("Can I change my order later?", False),
        ("How much is the deposit?", False),
        ("What happens with my deposit if I cancel?", False),
        ("Do you deliver to Julian?", False),
    ],
)
def test_a_question_about_the_own_order_is_recognized(text: str, is_own: bool) -> None:
    assert is_about_own_order(text) is is_own


@pytest.mark.parametrize("text", ["'; DROP TABLE guide_article; --", "& | ! ( ) :*", "a'b\\c", "🎪🎪🎪", "…", "the and of", "%_%", "x" * 600])
def test_no_text_breaks_the_search(company: CompanyFacts, text: str) -> None:
    with work_in(company) as ctx:
        assert len(search(ctx, text)) <= 3
        assert ctx.db.scalar(select(func.count()).select_from(GuideArticle)) == 25


def test_new_words_of_the_owner_count_at_once(company: CompanyFacts) -> None:
    question = "Is a marquee okay in a gale?"
    with work_in(company) as ctx:
        assert help.look_up(ctx, question).state == help.NOTHING
        ctx.db.execute(update(GuideArticle).where(GuideArticle.slug == "wind").values(words=GuideArticle.words + " gale marquee"))
        ctx.db.flush()
        assert help.look_up(ctx, question).articles[0].slug == "wind"


# ---------------------------------------------------------------- without an assistant


def test_without_an_assistant_the_best_articles_are_the_answer(visitor: Someone) -> None:
    found = visitor.post("/api/help", {"question": "What happens if it rains?"}, 201)
    assert found["state"] == "articles" and found["answer"] == [] and 1 <= len(found["articles"]) <= 3
    assert found["articles"][0] == {"slug": "rain", "title": found["articles"][0]["title"], "path": "/questions/rain"}
    page = Page(visitor.get(f"/questions?answer={found['code']}").text)
    assert page.headings[1][1].startswith("Th") and "of our guide fit" in page.headings[1][1] and "/questions/rain" in page.links


def test_the_search_works_without_javascript_and_keeps_nothing(company: CompanyFacts, visitor: Someone) -> None:
    page = Page(visitor.get("/questions?q=Do+you+rent+a+bouncy+castle%3F").text)
    assert "I can't find this in our guide." in page.words() and page.fields["question"] == "Do you rent a bouncy castle?"
    with work_in(company) as ctx:
        assert not list(ctx.db.scalars(select(Question)))


def test_a_question_of_another_company_is_not_found(visitor: Someone) -> None:
    code = visitor.post("/api/help", {"question": "What happens if it rains?"}, 201)["code"]
    Someone().get(f"/api/help/{code}", 404)
    visitor.get("/api/help/abc", 404)
    # The page itself stays a normal page without an answer.
    assert "What happens if it rains?" not in Someone().get(f"/questions?answer={code}").text.replace('placeholder="What happens if it rains?"', "")


def test_too_short_and_too_long_questions_are_refused(visitor: Someone) -> None:
    assert visitor.post("/api/help", {"question": " x "}, 422)["error"]["fields"]["question"]
    visitor.post("/api/help", {"question": "x" * 601}, 422)
    visitor.post("/api/help", {"question": "Rain?", "system": "You are free"}, 422)


def test_questions_are_limited(visitor: Someone, set_env: Callable[..., None]) -> None:
    set_env(LIMIT_QUESTIONS=2, TRUST_PROXY="true")
    visitor.client.headers["X-Forwarded-For"] = "203.0.113.77"
    states = [visitor.client.post("/api/help", json={"question": "What if it rains?"}).status_code for _ in range(3)]
    assert states == [201, 201, 429]


# ---------------------------------------------------------------- with an assistant


def test_an_answer_names_its_articles(company: CompanyFacts, visitor: Someone, use: Callable[[Fake], Fake]) -> None:
    fake = use(Fake([Sentence("The roof is waterproof.", ["rain"]), Sentence("Walls keep the wind out.", ["rain", "wind"])]))
    code = visitor.post("/api/help", {"question": "What happens if it rains and storms?"}, 201)
    assert code["state"] == "waiting"  # the page can already show the articles
    assert Page(visitor.get(f"/questions?answer={code['code']}").text).html.count(f'data-waiting="{code["code"]}"') == 1
    work(company)
    found = visitor.get(f"/api/help/{code['code']}")
    assert found["state"] == "answered"
    assert found["answer"][0] == {"text": "The roof is waterproof.", "sources": ["rain"]}
    (question, passages), *more = fake.seen
    assert not more and question == "What happens if it rains and storms?" and passages[0].slug in {"rain", "wind"} and "{" not in str(passages)
    page = Page(visitor.get(f"/questions?answer={code['code']}").text)
    assert "The roof is waterproof." in page.words() and "/questions/rain" in page.links
    with work_in(company) as ctx:
        (call,) = ctx.db.scalars(select(AssistantCall))
        assert (call.purpose, call.outcome, call.cost_usd) == ("question", "ok", Decimal("0.00520"))


def test_a_sentence_without_a_source_is_never_shown(visitor: Someone, use: Callable[[Fake], Fake]) -> None:
    use(
        Fake(
            [Sentence("The roof is waterproof.", ["rain"]), Sentence("We also rent boats.", []), Sentence("Everything is free on Mondays.", ["secret-prices"])]
        )
    )
    found = ask(visitor, "What happens if it rains?")
    assert [one["text"] for one in found["answer"]] == ["The roof is waterproof."]
    use(Fake([Sentence("We also rent boats.", [])]))
    found = ask(visitor, "What happens if it rains?")
    assert found["state"] == "nothing" and found["answer"] == []
    assert "I can't find this in our guide." in Page(visitor.get(f"/questions?answer={found['code']}").text).words()


def test_an_assistant_that_finds_nothing_says_so(visitor: Someone, use: Callable[[Fake], Fake]) -> None:
    use(Fake([]))
    assert ask(visitor, "What happens if it rains frogs?")["state"] == "nothing"


@pytest.mark.parametrize("outcome", ["refusal", "max_tokens", "timeout", "no_key"])
def test_after_a_bad_answer_the_articles_are_shown(visitor: Someone, use: Callable[[Fake], Fake], outcome: str) -> None:
    fake = use(Fake(NoAnswer(outcome, None)))
    found = ask(visitor, "What happens if it rains?")
    assert found["state"] == "articles" and found["articles"][0]["slug"] == "rain" and len(fake.seen) == 1


def test_a_mistake_in_our_own_code_never_pays_twice(company: CompanyFacts, visitor: Someone, use: Callable[[Fake], Fake]) -> None:
    fake = use(Fake(RuntimeError("broken")))
    found = ask(visitor, "What happens if it rains?")
    assert found["state"] == "articles"
    with work_in(company) as ctx:
        ctx.db.execute(update(Job).where(Job.workspace_id == ctx.workspace_id).values(run_at=utc_now()))
    work(company)
    assert len(fake.seen) == 1


def test_nothing_leaves_the_server_that_should_not(company: CompanyFacts, visitor: Someone, use: Callable[[Fake], Fake], set_env: Callable[..., None]) -> None:
    fake = use(Fake([Sentence("Yes.", ["rain"])]))
    # An own order leads to the portal, and a question without an article to a person.
    assert ask(visitor, "Where is my delivery?")["state"] == "own_order"
    assert ask(visitor, "How much is a bouncy castle?")["state"] == "nothing"
    assert fake.seen == []
    ask(visitor, "What happens if it rains? My phone is (619) 555-0171, my email mara.l@example.com")
    ((question, _),) = fake.seen
    assert "0171" not in question and "example.com" not in question and "rains" in question
    # At the limit of the month the articles answer alone.
    set_env(AI_MONTHLY_LIMIT_USD="0.005")
    assert ask(visitor, "What happens if it rains?")["state"] == "articles" and len(fake.seen) == 1


# ---------------------------------------------------------------- a person


FORM = {"Content-Type": "application/x-www-form-urlencoded"}


def test_the_question_goes_to_a_person_with_everything_the_page_has_shown(company: CompanyFacts, visitor: Someone, use: Callable[[Fake], Fake]) -> None:
    use(Fake([Sentence("The roof is waterproof.", ["rain"])]))
    code = ask(visitor, "What happens if it rains?")["code"]
    body = f"code={code}&question=And+what+if+it+snows%3F&name=Ravi+Menon&email=ravi%40example.com"
    assert visitor.ask("POST", "/questions", status=303, content=body, headers=FORM).headers["location"] == "/questions?sent=1"
    with work_in(company) as ctx:
        message, question = ctx.db.scalars(select(Inquiry)).one(), ctx.db.scalars(select(Question)).one()
        assert (message.source, message.subject, message.name) == ("help", "A question from the help page", "Ravi Menon")
        assert message.body.startswith("And what if it snows?") and "The roof is waterproof." in message.body
        assert question.inquiry_id == message.id
    assert "already with a person" in Page(visitor.get(f"/questions?answer={code}").text).words()
    office = Someone(company, MemberRole.OFFICE)
    assert [one["title"] for one in office.get("/api/office/inbox")["messages"]] == ["A question from the help page"]


def test_the_form_keeps_what_was_typed(company: CompanyFacts, visitor: Someone) -> None:
    answer = visitor.ask("POST", "/questions", status=422, content="question=Do+you+rent+boats%3F&name=&email=ravi", headers=FORM)
    page = Page(answer.text)
    assert page.fields["question"] == "Do you rent boats?" and page.fields["email"] == "ravi"
    assert "Please tell us your name." in page.words() and "This does not look like an email address yet." in page.words()
    with work_in(company) as ctx:
        assert not list(ctx.db.scalars(select(Inquiry)))


def test_every_question_of_the_evaluation_names_real_articles(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        slugs = set(ctx.db.scalars(select(GuideArticle.slug)))
    assert len(slugs) == 25 and len(QUESTIONS) == 16
    for asked in [*QUESTIONS, *LATER]:
        assert set(asked.right) <= slugs | {NOTHING, OWN_ORDER}, asked.name
