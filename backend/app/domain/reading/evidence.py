"""The check that stands between every reader and the office: no value without the words that prove it.

It does not matter whether the simple rules, a written sample or an outside model has read the message. The words must be
in the message, and the value must be what these words say. Everything else is thrown away and shown as thrown away.
"""

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from datetime import date

from app.domain.planning.rules import Cover, EventKind
from app.domain.reading import rules
from app.domain.reading import vocabulary as say
from app.domain.reading.dates import days, find_date, times
from app.domain.reading.facts import Fact, Name, Reading, Shop, Why, Wish
from app.domain.reading.text import numbers_in, plain, same_words
from app.domain.reading.wishes import find_wishes


@dataclass(frozen=True, slots=True)
class Thrown:
    """A value that did not pass, and why."""

    name: str
    value: str
    words: str
    reason: str


NOT_THERE = "These words are not in the message."
NO_WORDS = "No words from the message were given for it."
DOES_NOT_FIT = "The words do not say this."
UNKNOWN = "This is not one of our values."


@dataclass(frozen=True, slots=True)
class Checked:
    reading: Reading
    thrown: list[Thrown] = field(default_factory=list)


def check(reading: Reading, message: str, today: date, shop: Shop) -> Checked:
    everything = same_words(message)
    thrown: list[Thrown] = []

    def proven(words: str) -> str:
        """An empty answer means that the words are really there."""
        return NO_WORDS if not words.strip() else "" if same_words(words) in everything else NOT_THERE

    facts: dict[Name, Fact] = {}
    for name, fact in reading.facts.items():
        reason = proven(fact.words)
        if not reason and fact.value is not None:
            reason = "" if FITS[name](fact.value, plain(fact.words), today, shop) else DOES_NOT_FIT
        if not reason:
            facts[name] = _explain(name, fact, today, reading.language, shop)
        elif fact.value is not None:
            thrown.append(Thrown(name, str(fact.value), fact.words, reason))
    wishes = []
    for wish in reading.wishes:
        reason = proven(wish.words)
        if reason:
            thrown.append(Thrown("wish", shop.items.get(wish.code, wish.code) or wish.words, wish.words, reason))
        else:
            wishes.append(_known(wish, shop))
    questions = [words for words in reading.questions if not proven(words)]
    return Checked(replace(reading, facts=facts, wishes=wishes, questions=questions), thrown)


def _known(wish: Wish, shop: Shop) -> Wish:
    """A code must be in the catalog, and a number must stand in the words. Things that nobody can rent here lose their code."""
    found = find_wishes(plain(wish.words), wish.words, shop.items)
    not_ours = any(not other.code for other in found) and not any(other.code == wish.code for other in found)
    code = wish.code if wish.code in shop.items and not not_ours else ""
    return replace(wish, code=code, quantity=wish.quantity if wish.quantity in numbers_in(plain(wish.words)) else 0)


def _explain(name: Name, fact: Fact, today: date, language: str, shop: Shop) -> Fact:
    """Adds the reason to a value that came without one, for example "the larger number of a range"."""
    if fact.why:
        return fact
    text = plain(fact.words)
    if name == Name.GUESTS:
        own = rules.find_guests(f"{text} guests", f"{fact.words} guests")
    elif name == Name.DATE and fact.value is None:
        own = find_date(text, fact.words, today, language)
    elif name == Name.PLACE and fact.value not in shop.towns and fact.value not in shop.towns.values():
        own = replace(fact, why=Why.OUTSIDE)
    else:
        own = None
    return replace(fact, why=own.why, options=own.options) if own and own.why and own.value == fact.value else fact


# ---------------------------------------------------------------- does the value say what the words say?

Fits = Callable[[str | int, str, date, Shop], bool]


def _kind(value: str | int, words: str, today: date, shop: Shop) -> bool:
    return value in set(EventKind) and _no_other(str(value), words, [*say.KINDS, *say.CLOSE_KINDS])


def _no_other(value: str, words: str, patterns: Iterable[tuple[str, str]]) -> bool:
    """Words that our own rules know must not stand for something else. "We tie the knot" is new to them and may pass."""
    known = {str(name) for name, pattern in patterns if re.search(rf"\b(?:{pattern})\b", words)}
    return not known or value in known


def _guests(value: str | int, words: str, today: date, shop: Shop) -> bool:
    numbers = numbers_in(words)
    return bool(numbers) and int(value) in {max(numbers), sum(numbers)}


def _date(value: str | int, words: str, today: date, shop: Shop) -> bool:
    return any(day.fits and value in {found.isoformat() for found in day.dates} for day in days(words, today))


def _time(value: str | int, words: str, today: date, shop: Shop) -> bool:
    """'16:00-22:00' fits "4 to 10", because the hours are the same on the face of a clock."""
    if any(found == value for _, _, found in times(words)):
        return True
    hours = {int(hour) % 12 for hour in re.findall(r"(?<!:)\b(\d{1,2})\b", words)} | {number % 12 for number in numbers_in(words)}
    hours |= {0} if re.search(r"noon|midnight|mediodia|medianoche", words) else set()
    wanted = re.fullmatch(r"([01]?\d|2[0-4]):[0-5]\d(?:-([01]?\d|2[0-4]):[0-5]\d)?", str(value))
    return wanted is not None and all(int(hour) % 12 in hours for hour in wanted.groups() if hour)


def _place(value: str | int, words: str, today: date, shop: Shop) -> bool:
    return bool(value) and plain(str(value)) in words


def _ground(value: str | int, words: str, today: date, shop: Shop) -> bool:
    return value in {name for name, _ in say.GROUNDS} and _no_other(str(value), words, [*say.GROUNDS, say.ENGLISH_CONCRETE])


def _cover(value: str | int, words: str, today: date, shop: Shop) -> bool:
    return value in set(Cover) and _no_other(str(value), words, say.COVERS)


def _budget(value: str | int, words: str, today: date, shop: Shop) -> bool:
    found = [amount for amount, _ in rules.amounts(words)] or numbers_in(words)
    return bool(found) and int(value) == max(found)


FITS: dict[Name, Fits] = {
    Name.KIND: _kind, Name.GUESTS: _guests, Name.DATE: _date, Name.TIME: _time, Name.PLACE: _place,
    Name.GROUND: _ground, Name.COVER: _cover, Name.BUDGET: _budget,
}  # fmt: skip
