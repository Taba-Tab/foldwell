"""Starts a run in a temporary copy of the company, and remembers how it ended. Good and bad runs are counted in the same way."""

from threading import BoundedSemaphore
from time import perf_counter
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.types import ASGIApp

from app.core.clock import local_day, utc_now
from app.core.database import Role, open_session
from app.core.errors import AppError, not_found
from app.core.limits import EVERYBODY, limit
from app.core.logs import log
from app.core.settings import get_settings
from app.models import ProofRun, WorkspaceKind
from app.services.proof.cards import BY_SLUG, CARDS, Card
from app.services.proof.stage import Protocol, Stage, Unexpected
from app.services.workspaces import end_copy, make_copy

# A run books, pays and reads like 20 customers. More than two at the same time would slow down everybody else.
STAGES = BoundedSemaphore(2)
WAIT = 10  # seconds
BUSY = "Two other visitors are trying to break it right now. Please press the button again in a few seconds."
ENOUGH = "You have done enough damage for this hour. Please come back later, the tests named here never get tired."
ALL_ENOUGH = "Many people have tried to break it in this hour, so the page rests. Please come back in an hour."


def start(app: ASGIApp, slug: str, visitor: str, words: str = "") -> dict[str, Any]:
    card = BY_SLUG.get(slug)
    if card is None:
        raise not_found("attack")
    limit(visitor, "proof", get_settings().limit_proof_runs, ENOUGH)
    limit(EVERYBODY, "proof", get_settings().limit_proof_runs_total, ALL_ENOUGH)
    if not STAGES.acquire(timeout=WAIT):
        raise AppError(503, "busy", BUSY)
    try:
        return remember(card, *play(app, card, words))
    finally:
        STAGES.release()


def play(app: ASGIApp, card: Card, words: str) -> tuple[Protocol, int, int]:
    """Returns the protocol and the milliseconds of the preparation and of the attack."""
    begun = perf_counter()
    stage = Stage(app, make_copy(WorkspaceKind.PROOF, hours=1), words)
    try:
        card.run(stage)
    except Exception as problem:
        # A broken run is a failed run, and the page says so. It must never look like a page that could not be loaded.
        log.exception("A run on the proof page has stopped", exc_info=problem)
        stage.count("The run", "comes to its end", str(problem) if isinstance(problem, Unexpected) else "stops in the middle, because something is broken")
    finally:
        end_copy(stage.company.id)
    return stage.protocol, round((stage.started - begun) * 1000), round(stage.now())


def remember(card: Card, protocol: Protocol, prepared: int, took: int) -> dict[str, Any]:
    """Keeps numbers only. What a visitor has typed disappears together with the copy."""
    now = utc_now()
    with open_session(Role.APP) as db, db.begin():
        counts = [{name: count[name] for name in ("what", "ok")} for count in protocol.counts]
        db.add(ProofRun(scenario=card.slug, ok=protocol.ok, milliseconds=took, result={"counts": counts}, day=local_day(now), at=now))
        db.flush()
        record = records(db)[card.slug]
    return protocol.out() | {"scenario": card.slug, "prepared": prepared, "milliseconds": took, "at": now.isoformat(), "record": record}


def records(db: Session) -> dict[str, dict[str, Any]]:
    """How often each attack has run on this server, how often it held, and when it ran last."""
    rows = select(ProofRun.scenario, func.count(), func.count().filter(ProofRun.ok), func.max(ProofRun.at)).group_by(ProofRun.scenario)
    found = {scenario: {"runs": runs, "held": held, "last": last} for scenario, runs, held, last in db.execute(rows)}
    return {card.slug: found.get(card.slug, {"runs": 0, "held": 0, "last": None}) for card in CARDS}
