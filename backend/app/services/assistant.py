"""What all calls to the assistant have in common: the limit of the month, the time, and a record with tokens and price.

All demo copies share one key, so the limit counts over all of them. Before a call, the most that it can cost is taken
out of the budget. Afterwards the real price takes its place. So the limit holds even when many calls start together.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy.dialects.postgresql import insert

from app.adapters.assistant import Assistant, NoAnswer, Usage, get_assistant
from app.core.clock import local_day, utc_now
from app.core.database import Role, open_session
from app.core.logs import log
from app.core.settings import get_settings
from app.models import AssistantCall, SystemNote
from app.services.context import Context

WARN_AT = Decimal("0.8")


@dataclass(frozen=True, slots=True)
class Month:
    """How much of the monthly limit is used."""

    spent: Decimal
    limit: Decimal

    @property
    def percent(self) -> int:
        return int(self.spent / self.limit * 100) if self.limit > 0 else 100

    @property
    def state(self) -> str:
        return "stopped" if self.spent >= self.limit else "warning" if self.spent >= self.limit * WARN_AT else "ok"


def _key() -> str:
    return f"assistant:{local_day(utc_now()):%Y-%m}"


def this_month() -> Month:
    with open_session(Role.APP) as db:
        note = db.get(SystemNote, _key())
        spent = Decimal(note.value["spent"]) if note else Decimal(0)
    return Month(spent, Decimal(str(get_settings().ai_monthly_limit_usd)))


def _spend(amount: Decimal, most: Decimal | None = None) -> bool:
    """Adds to the sum of the month in its own short transaction. With `most`, only when the sum stays below it."""
    with open_session(Role.APP) as db, db.begin():
        db.execute(insert(SystemNote).values(key=_key(), value={"spent": "0"}).on_conflict_do_nothing())
        note = db.get_one(SystemNote, _key(), with_for_update=True)
        spent = Decimal(note.value["spent"]) + amount
        if most is not None and spent > most:
            return False
        note.value, note.at = {"spent": str(spent)}, utc_now()
    return True


@dataclass(frozen=True, slots=True)
class Called[T]:
    """The result of one call, or none, and everything that the record needs."""

    result: T | None
    assistant: Assistant
    purpose: str
    outcome: str
    usage: Usage
    milliseconds: int

    def record(self, ctx: Context) -> None:
        ctx.db.add(
            AssistantCall(
                workspace_id=ctx.workspace_id,
                purpose=self.purpose,
                provider=self.assistant.name,
                model=self.assistant.model,
                input_tokens=self.usage.input_tokens,
                output_tokens=self.usage.output_tokens,
                cost_usd=self.usage.cost_usd,
                milliseconds=self.milliseconds,
                outcome=self.outcome,
                created_at=ctx.now,
            )
        )


def ask[T](purpose: str, text: str, work: Callable[[Assistant], tuple[T, Usage]]) -> Called[T]:
    """One call outside of any database transaction, because it can take many seconds."""
    assistant = get_assistant()
    most = assistant.most_it_can_cost(text)
    if most and not _spend(most, this_month().limit):
        log.warning("The assistant rests: the limit of this month is reached")
        return Called(None, assistant, purpose, "limit", Usage(), 0)
    start = time.perf_counter()
    outcome, result = "ok", None
    usage = Usage(cost_usd=most)  # counts when nobody can say what the call has cost
    try:
        result, usage = work(assistant)
    except NoAnswer as problem:
        outcome, usage = problem.outcome, problem.usage or usage
        log.warning("The assistant gave no usable answer: %s", outcome)
    finally:
        if most:
            _spend(usage.cost_usd - most)
    return Called(result, assistant, purpose, outcome, usage, round((time.perf_counter() - start) * 1000))


def state() -> dict[str, Any]:
    """For the system page and the page of the owner."""
    assistant, month = get_assistant(), this_month()
    return {
        "provider": assistant.name,
        "model": assistant.model,
        "spent": str(month.spent.quantize(Decimal("0.01"))),
        "limit": str(month.limit.quantize(Decimal("0.01"))),
        "percent": month.percent,
        "state": month.state if assistant.model else "off",
    }
