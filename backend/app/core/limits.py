"""Limits per visitor and hour. The visitor is a keyed hash of the address, and it is forgotten after an hour."""

from datetime import timedelta

from fastapi import Request
from sqlalchemy import delete, func, select

from app.core.clock import utc_now
from app.core.database import Role, open_session
from app.core.errors import AppError
from app.core.security import pseudonym
from app.core.settings import get_settings
from app.models import RateHit

WINDOW = timedelta(hours=1)
EVERYBODY = "everybody"


def visitor_of(request: Request) -> str:
    address = request.client.host if request.client else "unknown"
    if get_settings().trust_proxy:
        # The last entry was written by our own proxy. Everything before it can be invented.
        address = request.headers.get("x-forwarded-for", address).split(",")[-1].strip()
    return pseudonym(address)


def limit(visitor: str, action: str, most: int, message: str = "That was a lot in a short time. Please try again in an hour.") -> None:
    """Counts one action. Saved at once, so a request that fails afterwards counts too."""
    now = utc_now()
    with open_session(Role.APP) as db, db.begin():
        used = db.scalar(select(func.count()).select_from(RateHit).where(RateHit.visitor == visitor, RateHit.action == action, RateHit.at > now - WINDOW)) or 0
        if used < most:
            db.add(RateHit(visitor=visitor, action=action, at=now))
    if used >= most:
        raise AppError(429, "too_many", message)


def forget_old_hits() -> None:
    with open_session(Role.APP) as db, db.begin():
        db.execute(delete(RateHit).where(RateHit.at < utc_now() - WINDOW))
