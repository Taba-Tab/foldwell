"""The version that runs without a key: simple rules inside the project. It costs nothing and sends nothing."""

from datetime import date
from decimal import Decimal

from app.adapters.assistant.base import NoAnswer, Passage, Sentence, Usage
from app.domain.reading.facts import Reading, Shop
from app.domain.reading.rules import read


class SimpleRules:
    name = "rules"
    label = "Found by simple rules"
    model = ""
    can_answer = False

    def most_it_can_cost(self, text: str) -> Decimal:
        return Decimal(0)

    def read(self, text: str, today: date, shop: Shop) -> tuple[Reading, Usage]:
        return read(text, today, shop), Usage()

    def answer(self, question: str, passages: list[Passage]) -> tuple[list[Sentence], Usage]:
        raise NoAnswer("no_assistant", Usage())
