"""Signed messages of the payment provider."""

from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool

from app.adapters.payments import BadSignature
from app.core.errors import AppError, not_found
from app.services.payments import receive

router = APIRouter(prefix="/payments", tags=["Payments"])


@router.post("/messages/{provider}")
async def message(provider: str, request: Request) -> dict[str, bool]:
    """Checks the signature over the untouched body, stores the message and answers at once. A job does the work."""
    if provider not in ("simulator", "stripe"):
        raise not_found("address")
    body = await request.body()
    try:
        await run_in_threadpool(receive, provider, body, request.headers.get("stripe-signature", ""))
    except BadSignature as error:
        raise AppError(400, "bad_signature", "This message cannot be trusted.") from error
    return {"received": True}
