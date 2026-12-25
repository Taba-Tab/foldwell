"""What the owner sees about the assistant: its cost, how often somebody had to correct it, and which questions the guide could not answer."""

import re
from typing import Any

from sqlalchemy import ColumnElement, and_, func, literal, or_, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.types import Text

from app.core.clock import at_local
from app.core.errors import not_found
from app.core.settings import get_settings
from app.domain.reading.facts import Name
from app.domain.reading.hide import PLACEHOLDER, hide
from app.models import AssistantCall, Draft, GuideArticle, Inquiry, Question
from app.services import assistant
from app.services.catalog import zones
from app.services.context import Context
from app.services.drafts import corrected, shop_of
from app.services.guide import FILLERS
from app.services.help import ANSWERED, ARTICLES, NOTHING, look_up
from app.services.inbox_view import LABELS, facts_of, value_text

PAGE = 20
PURPOSES = {"message": "Messages read", "question": "Questions answered"}
# Somebody has filled in everything alone, so there is nothing to compare.
BY_HAND = "person"


def overview(ctx: Context) -> dict[str, Any]:
    return {"state": assistant.state() | {"is_demo": get_settings().demo_mode}, "calls": calls(ctx), "readers": readers(ctx), "corrections": corrections(ctx)}


def calls(ctx: Context) -> list[dict[str, Any]]:
    """The calls of this company in this month, by purpose."""
    start = at_local(ctx.today.replace(day=1), 0)
    failed = func.count().filter(AssistantCall.outcome != "ok")
    columns = AssistantCall.purpose, func.count(), failed, func.sum(AssistantCall.cost_usd), func.avg(AssistantCall.milliseconds)
    rows = ctx.db.execute(select(*columns).where(AssistantCall.created_at >= start).group_by(AssistantCall.purpose).order_by(AssistantCall.purpose))
    return [
        {"name": PURPOSES.get(purpose, purpose), "count": count, "failed": wrong, "cost": f"{cost:.2f}", "seconds": round(float(milliseconds) / 1000, 1)}
        for purpose, count, wrong, cost, milliseconds in rows
    ]


# ---------------------------------------------------------------- what a person has corrected


def readers(ctx: Context) -> list[dict[str, Any]]:
    """Who has read the messages, how many values were found, and how many of them a person had to change or to add."""
    found: dict[str, dict[str, Any]] = {}
    for draft in ctx.db.scalars(select(Draft).where(Draft.provider != BY_HAND).order_by(Draft.id)):
        label = draft.label.partition(",")[0]  # "Found by simple rules, because the limit of this month is reached"
        reader = found.setdefault(label, {"label": label, "messages": 0, "values": 0, "wrong": 0, "missed": 0})
        reader["messages"] += 1
        reader["values"] += sum(fact["value"] is not None for fact in draft.facts.values())
        for change in corrected(draft).values():
            reader["missed" if change["read"] is None else "wrong"] += 1
    return list(found.values())


def corrections(ctx: Context, most: int = 30) -> list[dict[str, Any]]:
    """The newest corrections, one line for each value. They show where the reading is weak."""
    shop = shop_of(ctx)
    rows = ctx.db.execute(
        select(Draft, Inquiry)
        .join(Inquiry, Inquiry.id == Draft.inquiry_id)
        .where(Draft.corrections != {}, Draft.provider != BY_HAND)
        .order_by(Draft.id.desc())
        .limit(most)
    )
    return [
        {
            "inquiry": inquiry.id, "title": facts_of(inquiry)["title"], "at": inquiry.received_at.isoformat(), "field": LABELS[Name(name)],
            "read": value_text(Name(name), change["read"], shop), "right": value_text(Name(name), change["right"], shop),
        }
        for draft, inquiry in rows for name, change in corrected(draft).items()
    ]  # fmt: skip


# ---------------------------------------------------------------- questions for the guide


def _is_open() -> ColumnElement[bool]:
    """The guide knew nothing, or it had something, and the visitor asked a person all the same."""
    still_asked = and_(Question.state.in_((ARTICLES, ANSWERED)), Question.inquiry_id.is_not(None))
    return and_(Question.settled_at.is_(None), or_(Question.state == NOTHING, still_asked))


def open_questions(ctx: Context, page: int = 1) -> dict[str, Any]:
    count = ctx.db.scalar(select(func.count()).select_from(Question).where(_is_open())) or 0
    rows = list(ctx.db.scalars(select(Question).where(_is_open()).order_by(Question.id.desc()).limit(PAGE).offset((page - 1) * PAGE)))
    telling = telling_words(ctx, [row.text for row in rows])
    titles = dict(ctx.db.execute(select(GuideArticle.slug, GuideArticle.title)).tuples().all())
    return {
        "count": count, "page": page, "pages": max(1, -(-count // PAGE)),
        "questions": [
            {
                "id": row.id, "text": row.text, "at": row.created_at.isoformat(), "words": " ".join(words), "inquiry": row.inquiry_id,
                "shown": [titles[slug] for slug in row.articles if slug in titles],
            }
            for row, words in zip(rows, telling, strict=True)
        ],
    }  # fmt: skip


def telling_words(ctx: Context, texts: list[str]) -> list[list[str]]:
    """The words of each text that say something about its subject.

    Names, phone numbers and addresses are left out, and our towns too: an article about wind must not answer every question from Julian.
    """
    towns = {word for zone in zones(ctx) for word in re.findall(r"\w+", zone.name.lower())}
    split = [list(dict.fromkeys(re.findall(r"[^\W_]+(?:['’-][^\W_]+)*", PLACEHOLDER.sub(" ", hide(text).text).lower()))) for text in texts]
    everything = sorted({word for words in split for word in words})
    word = func.unnest(literal(everything, ARRAY(Text))).column_valued("word")
    stems = dict(ctx.db.execute(select(word, func.tsvector_to_array(func.to_tsvector("english", word)))).tuples().all()) if everything else {}
    return [[word for word in words if word not in towns and set(stems[word]) - FILLERS] for words in split]


def get_question(ctx: Context, question_id: int) -> Question:
    question = ctx.db.scalar(select(Question).where(Question.id == question_id).with_for_update())
    if question is None:
        raise not_found("question")
    return question


def teach(ctx: Context, question: Question, article: GuideArticle, words: str) -> dict[str, Any]:
    """The article gets the words of the question. Then the question looks into the guide once more."""
    known, old = set(article.words.lower().split()), article.words
    fresh = [word for word in dict.fromkeys(words.split()) if word.lower() not in known]
    if fresh:
        article.words = " ".join([old, *fresh]).strip()
        ctx.record("article", article.id, "other words", old, article.words)
        ctx.db.flush()
    return look_again(ctx, question)


def look_again(ctx: Context, question: Question) -> dict[str, Any]:
    """A question that finds an article now leaves the list, and its own page shows the visitor what was found."""
    found = look_up(ctx, question.text)
    if found.state == ARTICLES and question.state == NOTHING:
        question.state, question.articles = ARTICLES, [article.slug for article in found.articles]
    if question.state != NOTHING:
        question.settled_at = ctx.now
    return {"text": question.text, "is_settled": question.settled_at is not None, "finds": [article.title for article in found.articles]}


def put_away(ctx: Context, question: Question) -> None:
    question.settled_at = question.settled_at or ctx.now
