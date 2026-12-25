"""The page of the owner about the assistant: cost, corrections, and questions without an answer."""

from typing import Annotated, Any

from fastapi import APIRouter, Query

from app.api.deps import OwnerRead, OwnerWrite
from app.schemas.office import TeachIn
from app.services import assistant_view
from app.services.guide_editor import get_article

router = APIRouter(prefix="/assistant")


@router.get("")
def overview(ctx: OwnerRead) -> dict[str, Any]:
    return assistant_view.overview(ctx)


@router.get("/questions")
def questions(ctx: OwnerRead, page: Annotated[int, Query(ge=1, le=10_000)] = 1) -> dict[str, Any]:
    """Questions of visitors that the guide could not answer, or not well enough."""
    return assistant_view.open_questions(ctx, page)


@router.post("/questions/{question_id}/teach")
def teach(question_id: int, wish: TeachIn, ctx: OwnerWrite) -> dict[str, Any]:
    """Adds words to an article and says which articles the question finds now."""
    question = assistant_view.get_question(ctx, question_id)
    return assistant_view.teach(ctx, question, get_article(ctx, wish.article, lock=True), wish.other_words)


@router.post("/questions/{question_id}/put-away")
def put_away(question_id: int, ctx: OwnerWrite) -> dict[str, bool]:
    """It is no question for a guide."""
    assistant_view.put_away(ctx, assistant_view.get_question(ctx, question_id))
    return {"done": True}
