"""The guide of the company: short articles that the owner can edit. The website shows them, and answers are taken from nowhere else."""

import re
from collections import defaultdict
from dataclasses import dataclass
from math import log

from sqlalchemy import func, literal, select

from app.adapters.assistant.base import Passage
from app.data.guide import TOPICS
from app.models import GuideArticle
from app.services.context import Context
from app.services.page_texts import facts, fill

# How much a word counts that stands in the text of an article and not in its title or among its other words
IN_THE_TEXT = 0.6
# How much a word counts that no article knows, compared with the rarest known one
UNKNOWN = 0.5
# An article that covers less of the question than this has only a word in common with it by chance.
WORTH_READING = 0.3
# The second and the third article have to be almost as good as the first one.
ALMOST = 0.6
# Stems of words that stand in every second question and say nothing about its subject
FILLERS = {
    "much", "mani", "need", "want", "get", "put", "say", "said", "come", "go", "tell", "know", "somebodi", "anyth", "someth", "possibl", "pleas", "also",
    "still", "realli", "thing", "way", "day", "use", "like", "us", "one", "two", "guest", "peopl", "event", "parti", "even", "would", "could",
    "photo",  # "Send us a photo" stands in several articles, but none of them is about photos.
}  # fmt: skip
# Whoever asks this wants to know something about the own order. The guide knows nothing about it, and neither does the assistant.
OWN_ORDER = re.compile(
    r"\b(my|our)\s+(\w+\s+){0,2}(order|booking|invoice|receipt|contract|deposit|balance|payment|refund|event page|delivery|pickup|quote|driver|truck|crew)\b"
    r"|\b(where|when)\s+(is|are|does|do|will)\s+(my|the)\s+(truck|driver|crew)\b",
    re.IGNORECASE,
)
# With a number there is no doubt
ORDER_NUMBER = re.compile(r"\b(order|booking|invoice|contract|quote)\s+(number\s+|no\.?\s*|#\s*)?\d{3,}", re.IGNORECASE)
# "What does the deposit cost in my town" and "can I change my order later" are general questions, although they say "my".
GENERAL = re.compile(
    r"^\s*(can|could|may|how (do|can|much|many|long|early|late)|what (happens|does|is|if)|do i|must i|should i|is it|are there)\b", re.IGNORECASE
)


def articles(ctx: Context) -> list[GuideArticle]:
    return list(ctx.db.scalars(select(GuideArticle).order_by(GuideArticle.position, GuideArticle.id)))


def by_topic(found: list[GuideArticle]) -> dict[str, list[GuideArticle]]:
    """In the order of the guide. A topic that the owner has added comes at the end."""
    topics: dict[str, list[GuideArticle]] = {name: [] for name in TOPICS}
    for article in found:
        topics.setdefault(article.topic, []).append(article)
    return {name: among for name, among in topics.items() if among}


def article_by_slug(ctx: Context, slug: str) -> GuideArticle | None:
    return ctx.db.scalar(select(GuideArticle).where(GuideArticle.slug == slug))


def body_of(ctx: Context, article: GuideArticle) -> str:
    """The text with today's numbers from the settings."""
    return fill(article.body, facts(ctx))


def is_about_own_order(text: str) -> bool:
    return bool(ORDER_NUMBER.search(text)) or (bool(OWN_ORDER.search(text)) and not GENERAL.search(text))


@dataclass(frozen=True, slots=True)
class Hit:
    article: GuideArticle
    rank: float  # between 0 and 1: how much of the question the article covers


def search(ctx: Context, text: str, most: int = 3) -> list[Hit]:
    """The best articles for a question. PostgreSQL knows the stems of English words, so "chairs" finds "chair".

    A rare word says more than a common one: "candles" stands in one article, "tent" in almost every one. A word that no
    article knows counts against all of them, so a question about something else finds nothing.
    """
    word = func.unnest(func.tsvector_to_array(func.to_tsvector("english", literal(text[:600])))).table_valued("word").render_derived()
    alone = func.to_tsquery("simple", func.quote_literal(word.c.word))
    in_title = GuideArticle.search.op("@@")(func.to_tsquery("simple", func.quote_literal(word.c.word).concat(":A")))
    rows = ctx.db.execute(select(word.c.word, GuideArticle.id, in_title).select_from(word).outerjoin(GuideArticle, GuideArticle.search.op("@@")(alone))).all()
    known = {article.id: article for article in articles(ctx)}
    places: dict[str, dict[int, float]] = defaultdict(dict)
    for name, article_id, is_in_title in rows:
        if name not in FILLERS:
            places[name] |= {article_id: 1.0 if is_in_title else IN_THE_TEXT} if article_id else {}
    says = {name: log((len(known) + 1) / len(found)) if found else log(len(known) + 1) * UNKNOWN for name, found in places.items()}
    scores: dict[int, float] = defaultdict(float)
    for name, found in places.items():
        for article_id, share in found.items():
            scores[article_id] += says[name] * share / sum(says.values())
    best = sorted(scores, key=lambda article_id: (-scores[article_id], known[article_id].position))[:most]
    least = max(WORTH_READING, scores[best[0]] * ALMOST) if best else 1
    return [Hit(known[article_id], scores[article_id]) for article_id in best if scores[article_id] >= least]


def passages(ctx: Context, found: list[GuideArticle]) -> list[Passage]:
    """The articles as the assistant gets them, paragraph by paragraph."""
    return [Passage(article.slug, article.title, [part.strip() for part in re.split(r"\n\s*\n", body_of(ctx, article)) if part.strip()]) for article in found]
