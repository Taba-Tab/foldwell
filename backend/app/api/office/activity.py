"""Who changed what in the whole company."""

from typing import Annotated, Any

from fastapi import APIRouter, Query

from app.api.deps import OwnerRead
from app.services.activity import listing

router = APIRouter(prefix="/activity")


@router.get("")
def list_activity(ctx: OwnerRead, area: str = "", actor: str = "", text: str = "", page: Annotated[int, Query(ge=1, le=10_000)] = 1) -> dict[str, Any]:
    return listing(ctx, area, actor, text, page)
