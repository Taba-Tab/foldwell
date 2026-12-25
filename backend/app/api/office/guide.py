"""The short answers of the company. The office reads them, the owner writes them."""

from typing import Any

from fastapi import APIRouter

from app.api.deps import OfficeRead, OwnerRead, OwnerWrite
from app.schemas.office import ArticleIn
from app.services import guide_editor

router = APIRouter(prefix="/guide")


@router.get("")
def list_articles(ctx: OfficeRead) -> dict[str, Any]:
    return guide_editor.overview(ctx)


@router.get("/choices")
def choices(ctx: OwnerRead) -> dict[str, Any]:
    """The topics, and the words in braces with their numbers of today."""
    return guide_editor.choices(ctx)


@router.post("", status_code=201)
def add_article(form: ArticleIn, ctx: OwnerWrite) -> dict[str, Any]:
    return guide_editor.detail(ctx, guide_editor.add(ctx, form))


@router.get("/{article_id}")
def read_article(article_id: int, ctx: OwnerRead) -> dict[str, Any]:
    return guide_editor.detail(ctx, guide_editor.get_article(ctx, article_id))


@router.put("/{article_id}")
def save_article(article_id: int, form: ArticleIn, ctx: OwnerWrite) -> dict[str, Any]:
    article = guide_editor.get_article(ctx, article_id, lock=True)
    guide_editor.change(ctx, article, form)
    return guide_editor.detail(ctx, article)


@router.delete("/{article_id}")
def delete_article(article_id: int, ctx: OwnerWrite) -> dict[str, bool]:
    guide_editor.delete(ctx, guide_editor.get_article(ctx, article_id, lock=True))
    return {"deleted": True}
