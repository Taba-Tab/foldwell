"""The guide of the company: short articles that the owner can edit. The website shows them, and answers are taken from nowhere else."""

import re
from dataclasses import dataclass

from sqlalchemy import func, literal, literal_column, select

from app.adapters.assistant.base import Passage
from app.models import GuideArticle
from app.services.context import Context
from app.services.page_texts import facts, fill

# A hit below this rank shares only a very common word with the question.
WORTH_READING = 0.05
# Whoever asks this wants to know something about the own order. The guide knows nothing about it, and neither does the assistant.
OWN_ORDER = re.compile(
    r"\b(my|our)\s+(\w+\s+){0,2}(order|booking|invoice|receipt|contract|deposit|balance|payment|refund|event page|delivery|pickup|quote|driver|truck|crew)\b"
    r"|\b(where|when)\s+(is|are|does|do|will)\s+(my|the)\s+(truck|driver|crew)\b|\border\s+(number|#|no\.?)?\s*\d",
    re.IGNORECASE,
)
# "What does the deposit cost in my town" and "can I change my order later" are general questions, although they say "my".
GENERAL = re.compile(
    r"^\s*(can|could|may|how (do|can|much|many|long|early|late)|what (happens|does|is|if)|do i|must i|should i|is it|are there)\b", re.IGNORECASE
)


def articles(ctx: Context) -> list[GuideArticle]:
    return list(ctx.db.scalars(select(GuideArticle).order_by(GuideArticle.position, GuideArticle.id)))


def by_topic(found: list[GuideArticle]) -> dict[str, list[GuideArticle]]:
    topics: dict[str, list[GuideArticle]] = {}
    for article in found:
        topics.setdefault(article.topic, []).append(article)
    return topics


def body_of(ctx: Context, article: GuideArticle) -> str:
    """The text with today's numbers from the settings."""
    return fill(article.body, facts(ctx))


def is_about_own_order(text: str) -> bool:
    return bool(OWN_ORDER.search(text)) and not GENERAL.search(text)


@dataclass(frozen=True, slots=True)
class Hit:
    article: GuideArticle
    rank: float


def search(ctx: Context, text: str, most: int = 3) -> list[Hit]:
    """The best articles for a question. PostgreSQL knows the stems of English words, so "chairs" finds "chair".

    People ask in whole sentences. One word in common is enough to be found, and every further one moves an article up.
    """
    words = func.to_tsvector("english", literal(text[:600]))
    query = func.to_tsquery("english", select(func.string_agg(func.quote_literal(literal_column("word")), " | ")).select_from(
        func.unnest(func.tsvector_to_array(words)).alias("word")
    ).scalar_subquery())  # fmt: skip
    rank = func.ts_rank_cd(GuideArticle.search, query, 1)
    rows = ctx.db.execute(select(GuideArticle, rank).where(GuideArticle.search.op("@@")(query)).order_by(rank.desc(), GuideArticle.position).limit(most))
    return [Hit(article, value) for article, value in rows if value >= WORTH_READING]


def passages(ctx: Context, hits: list[Hit]) -> list[Passage]:
    """The articles as the assistant gets them, paragraph by paragraph."""
    return [
        Passage(hit.article.slug, hit.article.title, [part.strip() for part in re.split(r"\n\s*\n", body_of(ctx, hit.article)) if part.strip()])
        for hit in hits
    ]  # fmt: skip
