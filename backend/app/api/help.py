"""Questions to the guide. Only the articles of the company answer, and the page always says which ones."""

from typing import Annotated

from fastapi import APIRouter
from pydantic import Field

from app.api.deps import PublicRead, PublicWrite, limited
from app.core.errors import not_found
from app.core.settings import get_settings
from app.schemas.orders import Strict, words
from app.services.help import Help, ask_guide, question_by_code, shown

router = APIRouter(prefix="/help", tags=["Help"])


class QuestionIn(Strict):
    question: Annotated[str, words(600, 3)]


class SentenceOut(Strict):
    text: str
    sources: list[str] = Field(description="The slugs of the articles that prove this sentence")


class ArticleOut(Strict):
    slug: str
    title: str
    path: str


class HelpOut(Strict):
    code: str
    state: str = Field(description="articles, waiting, answered, nothing or own_order")
    answer: list[SentenceOut]
    articles: list[ArticleOut]


def help_out(found: Help) -> HelpOut:
    return HelpOut(
        code=found.code, state=found.state, answer=[SentenceOut(text=one.text, sources=one.sources) for one in found.answer],
        articles=[ArticleOut(slug=one.slug, title=one.title, path=f"/questions/{one.slug}") for one in found.articles],
    )  # fmt: skip


@router.post("", status_code=201, dependencies=[limited("question", lambda: get_settings().limit_questions)])
def ask(wish: QuestionIn, ctx: PublicWrite) -> HelpOut:
    """Without an assistant the best articles come back at once. With one, the state is "waiting" until it has answered."""
    return help_out(shown(ctx, ask_guide(ctx, wish.question)))


@router.get("/{code}")
def answer(code: str, ctx: PublicRead) -> HelpOut:
    question = question_by_code(ctx, code)
    if question is None:
        raise not_found("question")
    return help_out(shown(ctx, question))
