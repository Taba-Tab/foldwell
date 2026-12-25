"""The owner writes the guide. Every article is a page of the website, and the only source of the answers on the help page."""

from collections import Counter
from datetime import timedelta
from textwrap import shorten
from typing import Any

from sqlalchemy import func, select

from app.core.errors import AppError, not_found
from app.models import Activity, GuideArticle, Question
from app.schemas.office import ArticleIn
from app.services import addresses
from app.services.activity import history_of
from app.services.context import Context
from app.services.guide import articles, body_of, by_topic
from app.services.links import mistake_in
from app.services.page_texts import facts, plain

# The fields of the form with their columns and their names in the history
FIELDS = {"title": ("title", "title"), "topic": ("topic", "topic"), "body": ("body", "text"), "other_words": ("words", "other words")}
TEXT = "text"


def overview(ctx: Context) -> dict[str, Any]:
    """All articles, each with the number of questions that have led to it in the last 90 days."""
    lately = select(Question.articles).where(Question.created_at > ctx.now - timedelta(days=90))
    asked = Counter(slug for found in ctx.db.scalars(lately) for slug in found)
    return {
        "topics": [
            {"name": topic, "articles": [
                {
                    "id": article.id, "title": article.title, "path": addresses.path_of(ctx, article), "asked": asked[article.slug],
                    "start": shorten(plain(body_of(ctx, article)), 160, placeholder=" …"),
                }
                for article in found
            ]}
            for topic, found in by_topic(articles(ctx)).items()
        ]
    }  # fmt: skip


def get_article(ctx: Context, article_id: int, lock: bool = False) -> GuideArticle:
    found = select(GuideArticle).where(GuideArticle.id == article_id)
    article = ctx.db.scalar(found.with_for_update() if lock else found)
    if article is None:
        raise not_found("article")
    return article


def choices(ctx: Context) -> dict[str, Any]:
    """What the form offers: the topics, and the words in braces with the numbers of today."""
    return {"topics": list(by_topic(articles(ctx))), "facts": facts(ctx)}


def detail(ctx: Context, article: GuideArticle) -> dict[str, Any]:
    fields = {name: getattr(article, column) for name, (column, _) in FIELDS.items()} | {"address": article.slug}
    history = [line | {"old": "", "new": ""} if line["action"] == TEXT else line for line in history_of(ctx, "article", article.id, 20)]
    return {
        "id": article.id, "path": addresses.path_of(ctx, article), "fields": fields, "versions": versions(ctx, article), "history": history,
    } | choices(ctx)  # fmt: skip


def versions(ctx: Context, article: GuideArticle) -> list[dict[str, Any]]:
    """Every text that the article ever had, the newest first. The activity has kept them all."""
    mine = select(Activity).where(Activity.subject == "article", Activity.subject_id == article.id, Activity.action == TEXT)
    rows = list(ctx.db.scalars(mine.order_by(Activity.id.desc()).limit(20)))
    first = [{"value": rows[-1].old, "at": None, "by": ""}] if rows else []
    return [*({"value": row.new, "at": row.at.isoformat(), "by": row.actor} for row in rows), *first]


def check(ctx: Context, form: ArticleIn) -> None:
    if mistake := mistake_in(ctx, form.body, facts(ctx)):
        raise AppError(422, "wrong_text", mistake, {"body": mistake})


def add(ctx: Context, form: ArticleIn) -> GuideArticle:
    check(ctx, form)
    slug = addresses.free_slug(form.address or form.title, set(ctx.db.scalars(select(GuideArticle.slug))))
    article = GuideArticle(
        workspace_id=ctx.workspace_id, slug=slug, position=(ctx.db.scalar(select(func.max(GuideArticle.position))) or 0) + 1, updated_at=ctx.now,
        **{column: getattr(form, name) for name, (column, _) in FIELDS.items()},
    )  # fmt: skip
    ctx.db.add(article)
    ctx.db.flush()
    ctx.record("article", article.id, "added", "", article.title)
    return article


def change(ctx: Context, article: GuideArticle, form: ArticleIn) -> None:
    """A saved change is on the website at once."""
    check(ctx, form)
    if form.address and form.address != article.slug:
        old = article.slug
        addresses.rename(ctx, article, form.address)
        if article.slug != old:
            ctx.record("article", article.id, "address", old, article.slug)
    for name, (column, label) in FIELDS.items():
        before, value = getattr(article, column), getattr(form, name)
        if before != value:
            setattr(article, column, value)
            article.updated_at = ctx.now
            ctx.record("article", article.id, label, before, value)
    ctx.db.flush()


def delete(ctx: Context, article: GuideArticle) -> None:
    """Its address leads to the list of all questions from now on, because links to it may stand in old emails."""
    path = addresses.path_of(ctx, article)
    ctx.record("article", article.id, "deleted", article.title, "")
    ctx.db.delete(article)
    ctx.db.flush()
    addresses.lead(ctx, path, "/questions")
