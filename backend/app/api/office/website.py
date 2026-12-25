"""Texts and pictures of the public website. Drafts are only for the owner, and publishing needs no new build."""

from typing import Any

from fastapi import APIRouter

from app.api.deps import OwnerRead, OwnerWrite
from app.schemas.office import AddressIn, PageTextsIn
from app.services import page_texts

router = APIRouter(prefix="/website")


@router.get("")
def pages(ctx: OwnerRead) -> dict[str, Any]:
    """All pages with the number of drafts and of changed texts."""
    return {"pages": page_texts.pages_for_editing(ctx)}


@router.get("/pages/{key:path}")
def one_page(key: str, ctx: OwnerRead) -> dict[str, Any]:
    return page_texts.page_for_editing(ctx, key)


@router.put("/pages/{key:path}")
def save_page(key: str, form: PageTextsIn, ctx: OwnerWrite) -> dict[str, Any]:
    """Saves drafts, or publishes everything on the page."""
    page_texts.save_page(ctx, key, form.texts, form.is_public)
    return page_texts.page_for_editing(ctx, key)


@router.delete("/drafts/{key:path}")
def drop_drafts(key: str, ctx: OwnerWrite) -> dict[str, Any]:
    page_texts.drop_drafts(ctx, key)
    return page_texts.page_for_editing(ctx, key)


@router.put("/addresses/{key:path}")
def rename(key: str, form: AddressIn, ctx: OwnerWrite) -> dict[str, Any]:
    """Ideas and towns can get a new address. The old one leads to it."""
    page_texts.rename(ctx, key, form.address)
    return page_texts.page_for_editing(ctx, key)


@router.get("/history/{key:path}")
def history(key: str, ctx: OwnerRead) -> dict[str, Any]:
    """Every published version of one text, the newest first and the original last."""
    return {"versions": page_texts.history(ctx, key)}
