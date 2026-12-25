"""Things that customers ask for: words of our catalog, things nobody can rent here, and how many of them."""

import re
from collections.abc import Mapping

from app.domain.reading.facts import Wish
from app.domain.reading.text import number, plain
from app.domain.reading.vocabulary import ARRANGED, CATALOG, COUNT_BEFORE, NOT_OURS, NOT_WANTED, PLAIN_THINGS


def find_wishes(text: str, original: str, names: Mapping[str, str]) -> list[Wish]:
    """Everything from the catalog and everything from the other list, each thing once and in the order of the message."""
    found: list[tuple[int, Wish]] = []
    taken: list[tuple[int, int]] = []

    def look(pattern: str, code: str, only_with_more: bool = False) -> None:
        for match in re.finditer(rf"\b(?:{pattern})\b", text):
            start, end = match.span()
            if any(start < last and end > first for first, last in taken):
                continue
            before = text[max(0, start - 45) : start]
            count = COUNT_BEFORE.search(before)
            quantity = number(count[1]) if count and count[1] not in {"a", "un", "una"} else 0
            refused, arranged = NOT_WANTED.search(before), ARRANGED.match(text, end)
            if only_with_more and not quantity and not refused:
                continue
            taken.append((start, end))
            begin = start - len(before) + (count.start(1) if count else refused.start() if refused else len(before))
            last = arranged.end() if arranged else end
            found.append((begin, Wish(original[begin:last], code, quantity, not refused and not arranged)))

    look(NOT_OURS, "")
    for code, pattern in CATALOG:
        if code in names:
            look(pattern, code)
    known = {code for code, _ in CATALOG}
    for code, name in names.items():  # items that the owner has added
        if code not in known and not code.startswith("tent-"):
            look(re.escape(plain(name)) + "s?", code)
    for code, pattern in PLAIN_THINGS:
        look(pattern, code, only_with_more=True)
    return _once([wish for _, wish in sorted(found, key=lambda pair: pair[0])])


def _once(wishes: list[Wish]) -> list[Wish]:
    """The same thing named twice is one wish. The mention with a number is the better one."""
    result: dict[str, Wish] = {}
    for wish in wishes:
        key = wish.code or plain(wish.words)
        if key not in result or (wish.quantity and not result[key].quantity):
            result[key] = wish
    return list(result.values())
