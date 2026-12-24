"""The proof page: eight attacks that visitors can start themselves."""

from typing import Annotated, Any

from fastapi import APIRouter, Request

from app.api.deps import PublicRead, Visitor
from app.api.session import Strict
from app.core.errors import not_found
from app.core.limits import visitor_of
from app.core.settings import get_settings
from app.schemas.orders import words
from app.services import proof

router = APIRouter(prefix="/proof", tags=["Proof"])


class AttackIn(Strict):
    """Only the attack on the assistant reads the message. All others get an empty form."""

    message: Annotated[str, words(600)] = ""


def demo_only() -> None:
    if not get_settings().demo_mode:
        raise not_found("page")


@router.get("")
def cards(ctx: PublicRead) -> dict[str, Any]:
    """The attacks, and how often each one has run and held on this server."""
    demo_only()
    known = proof.records(ctx.db)
    return {
        "attacks": [
            {name: getattr(card, name) for name in ("slug", "title", "attack", "wanted", "reason", "test", "code")} | known[card.slug] for card in proof.CARDS
        ]
    }


@router.post("/{scenario}")
def run(scenario: str, wish: AttackIn, browser: Visitor, request: Request) -> dict[str, Any]:
    """Runs one attack with real requests in a temporary copy of the company. It never touches the company of the visitor."""
    demo_only()
    return proof.start(request.app, scenario, visitor_of(request), wish.message)
