"""What the app needs from an assistant: read a message, and answer a question from given passages. Nothing else.

An assistant has no tools, no access to the database and no way to send anything. It returns values, and the app checks
every one of them before a person sees it.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Protocol

from app.domain.reading.facts import Reading, Shop


@dataclass(frozen=True, slots=True)
class Usage:
    """What one call has cost."""

    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: Decimal = Decimal(0)


class NoAnswer(Exception):
    """The provider has given nothing that may be used. `outcome` says why: "refusal", "max_tokens", "timeout" and so on."""

    def __init__(self, outcome: str, usage: Usage | None = None) -> None:
        super().__init__(outcome)
        self.outcome = outcome
        self.usage = usage  # None when nobody knows what the call has cost


@dataclass(frozen=True, slots=True)
class Passage:
    """An article of the company guide, cut into paragraphs."""

    slug: str
    title: str
    paragraphs: list[str]


@dataclass(frozen=True, slots=True)
class Sentence:
    """A piece of an answer with the articles that prove it."""

    text: str
    sources: list[str] = field(default_factory=list)


class Assistant(Protocol):
    name: str
    label: str
    model: str
    # The simple rules can read a message, but they cannot answer a question.
    can_answer: bool

    def most_it_can_cost(self, text: str) -> Decimal:
        """Before each call this much is taken out of the budget of the month. So the limit can never be passed."""
        ...

    def read(self, text: str, today: date, shop: Shop) -> tuple[Reading, Usage]:
        """Raises NoAnswer."""
        ...

    def answer(self, question: str, passages: list[Passage]) -> tuple[list[Sentence], Usage]:
        """Raises NoAnswer."""
        ...
