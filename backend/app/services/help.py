"""Questions of visitors. The guide is the only source: the three best articles at once, or an answer of the assistant that names them.

A question about the visitor's own order never goes to the assistant. When the guide knows nothing, the page says so and passes the
question on to a person.
"""

from dataclasses import dataclass

from sqlalchemy import select

from app.adapters.assistant import get_assistant
from app.adapters.assistant.base import Sentence
from app.core.errors import CompanyGone
from app.core.security import new_code
from app.domain.reading.hide import PLACEHOLDER, hide
from app.jobs.queue import enqueue, handles
from app.models import GuideArticle, Inquiry, Job, Question
from app.services.assistant import ask, this_month
from app.services.context import Context, work_for
from app.services.guide import is_about_own_order, passages, search
from app.services.inbox import receive

ARTICLES, WAITING, ANSWERED, NOTHING, OWN_ORDER = "articles", "waiting", "answered", "nothing", "own_order"


@dataclass(frozen=True, slots=True)
class Help:
    """What the page shows for one question."""

    text: str
    state: str
    articles: list[GuideArticle]
    answer: list[Sentence]
    code: str = ""
    is_passed_on: bool = False


def look_up(ctx: Context, text: str) -> Help:
    """Without saving anything: which articles fit the question? An address or a phone number in it says nothing about that."""
    found = [hit.article for hit in search(ctx, PLACEHOLDER.sub(" ", hide(text).text))]
    return Help(text, OWN_ORDER if is_about_own_order(text) else ARTICLES if found else NOTHING, found, [])


def ask_guide(ctx: Context, text: str, may_cost: bool = True) -> Question:
    """Keeps the question, so that the owner can see what the guide does not know yet. An assistant answers in the background."""
    found = look_up(ctx, text)
    can_answer = may_cost and found.state == ARTICLES and get_assistant().can_answer and this_month().state != "stopped"
    question = Question(
        workspace_id=ctx.workspace_id, code=new_code(14), text=text, articles=[article.slug for article in found.articles],
        state=WAITING if can_answer else found.state, created_at=ctx.now,
    )  # fmt: skip
    ctx.db.add(question)
    ctx.db.flush()
    if can_answer:
        enqueue(ctx.db, "answer_question", ctx.workspace_id, question_id=question.id)
    return question


def question_by_code(ctx: Context, code: str) -> Question | None:
    return ctx.db.scalar(select(Question).where(Question.code == code))


def shown(ctx: Context, question: Question) -> Help:
    """The question with its articles as they are today. An article that was renamed or deleted is left out."""
    known = {article.slug: article for article in ctx.db.scalars(select(GuideArticle).where(GuideArticle.slug.in_(question.articles)))}
    found = [known[slug] for slug in question.articles if slug in known]
    answer = [Sentence(part["text"], [slug for slug in part["sources"] if slug in known]) for part in question.answer]
    return Help(question.text, question.state, found, answer, question.code, question.inquiry_id is not None)


def proven(sentences: list[Sentence], slugs: list[str]) -> list[Sentence]:
    """Only what names at least one of the articles that we have sent. Everything else is thrown away."""
    return [Sentence(one.text.strip(), known) for one in sentences if one.text.strip() and (known := [slug for slug in one.sources if slug in slugs])]


@handles("answer_question")
def answer_question(job: Job) -> None:
    """Asks outside of any transaction. When nothing usable comes back, the articles themselves are the answer."""
    with work_for(job.workspace_id) as ctx:
        question = ctx.db.get(Question, (ctx.workspace_id, job.data["question_id"]))
        if question is None or question.state != WAITING:
            return
        found = shown(ctx, question)
        text, sent = hide(question.text).text, passages(ctx, found.articles)
    try:
        # When this job runs a second time, it never pays for a second call.
        called = None if job.tries > 1 else ask("question", text + "".join("".join(one.paragraphs) for one in sent), lambda one: one.answer(text, sent))
        with work_for(job.workspace_id) as ctx:
            question = ctx.db.get_one(Question, (ctx.workspace_id, job.data["question_id"]), with_for_update=True)
            question.state = ARTICLES
            if called:
                called.record(ctx)
                if called.result is not None:
                    answer = proven(called.result, [one.slug for one in sent])
                    question.answer = [{"text": one.text, "sources": one.sources} for one in answer]
                    question.state = ANSWERED if answer else NOTHING
    except CompanyGone:
        raise
    except Exception:
        with work_for(job.workspace_id) as ctx:
            ctx.db.get_one(Question, (ctx.workspace_id, job.data["question_id"])).state = ARTICLES
        raise


def pass_on(ctx: Context, text: str, name: str, email: str, question: Question | None = None) -> Inquiry:
    """The question goes to a person in the office, together with what the page has shown."""
    words = [text]
    if question and question.answer:
        words.append("What the help page has answered:\n" + " ".join(part["text"] for part in question.answer))
    elif question and question.articles:
        words.append("Articles that the help page has shown: " + ", ".join(article.title for article in shown(ctx, question).articles))
    inquiry = receive(ctx, "help", "\n\n".join(words), name, email, subject="A question from the help page")
    if question:
        question.inquiry_id = inquiry.id
    return inquiry
