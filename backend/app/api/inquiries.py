"""A message from the website. A person answers it."""

from fastapi import APIRouter

from app.api.deps import PublicWrite, limited
from app.core.settings import get_settings
from app.schemas.orders import InquiryIn
from app.services.inbox import receive

router = APIRouter(prefix="/inquiries", tags=["Messages"])


@router.post("", status_code=201, dependencies=[limited("message", lambda: get_settings().limit_messages)])
def write_to_us(wish: InquiryIn, ctx: PublicWrite) -> dict[str, bool]:
    answers = wish.answers.model_dump(mode="json", exclude_none=True) if wish.answers else {}
    receive(ctx, "website", wish.text, wish.name, wish.email, wish.phone, wish.subject, answers)
    return {"saved": True}
