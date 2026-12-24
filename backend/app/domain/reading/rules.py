"""Finds the facts of a message with simple rules, in English and Spanish. It needs no outside service.

Nothing here guesses. A value counts only when the message says it once and clearly. Two different dates, a month without
a day or a weekday that does not fit leave the field empty and say why, so that a person or the prepared reply can ask.
"""

import re
from collections.abc import Iterable
from datetime import date

from app.domain.reading import vocabulary as say
from app.domain.reading.dates import find_date, find_time
from app.domain.reading.facts import Fact, Name, Reading, Shop, Why
from app.domain.reading.text import number, plain
from app.domain.reading.wishes import find_wishes

MOST_QUESTIONS = 6
# "On Jan 8 you wrote:" and the like stand above an older email, and their day is not the day of an event.
_HEADER = re.compile(r"^[> ]*(?:(?:on|el) [^\n]{4,80}(?:wrote|escribio):?|-{2,} ?(?:original message|forwarded message|mensaje original).*)\s*$")


def language_of(text: str) -> str:
    words = re.findall(r"[a-z]+", plain(text))
    spanish = sum(word in say.SPANISH for word in words) + 3 * (text.count("¿") + text.count("¡"))
    return "es" if spanish > sum(word in say.ENGLISH for word in words) else "en"


def read(original: str, today: date, shop: Shop) -> Reading:
    """What the message itself says counts first. An older email below it only fills the gaps."""
    lines = original.split("\n")
    first = next((at for at, line in enumerate(lines) if line.startswith(">") or _HEADER.match(plain(line))), len(lines))
    message, older = "\n".join(lines[:first]), "\n".join(line for line in lines[first:] if not _HEADER.match(plain(line)))
    if not message.strip() or not older.strip():
        return _read(original, today, shop)
    new, old = _read(message, today, shop), _read(older, today, shop)
    known = {wish.code or wish.words for wish in new.wishes}
    wishes = [*new.wishes, *(wish for wish in old.wishes if (wish.code or wish.words) not in known)]
    return Reading(new.language, old.facts | new.facts, wishes, new.questions)


def _read(original: str, today: date, shop: Shop) -> Reading:
    text, language = plain(original), language_of(original)
    found = {
        Name.KIND: find_kind(text, original),
        Name.GUESTS: find_guests(text, original),
        Name.DATE: find_date(text, original, today, language),
        Name.TIME: find_time(text, original),
        Name.PLACE: find_place(text, original, shop),
        Name.GROUND: find_ground(text, original, language),
        Name.COVER: find_cover(text, original),
        Name.BUDGET: find_budget(text, original),
    }
    facts = {name: fact for name, fact in found.items() if fact}
    return Reading(language, facts, find_wishes(text, original, shop.items), find_questions(original))


def _cut(original: str, match: re.Match[str]) -> str:
    return original[match.start() : match.end()].strip()


def _all(patterns: Iterable[tuple[str, str]], text: str) -> Iterable[tuple[str, re.Match[str]]]:
    return ((value, match) for value, pattern in patterns for match in re.finditer(rf"\b(?:{pattern})\b", text))


def _decide(found: Iterable[tuple[str | int, re.Match[str]]], original: str) -> Fact | None:
    """One clear value, or a fact without a value when the message names two different ones."""
    first: dict[str | int, re.Match[str]] = {}
    for value, match in found:
        first.setdefault(value, match)
    if not first:
        return None
    matches = sorted(first.items(), key=lambda pair: pair[1].start())
    if len(matches) == 1:
        return Fact(matches[0][0], _cut(original, matches[0][1]))
    return Fact(None, _cut(original, matches[0][1]), Why.TWO, tuple(str(value) for value, _ in matches[:3]))


def find_kind(text: str, original: str) -> Fact | None:
    # The first line is the subject. When it names the kind, the rest of the message does not change it.
    subject = text.split("\n", 1)[0]
    found = _decide(_all(say.KINDS, subject), original)
    if found is None or found.value is None:
        found = _decide(_all(say.KINDS, text), original)
    if found:
        return found
    close = _decide(_all(say.CLOSE_KINDS, text), original)
    return Fact(close.value, close.words, Why.CLOSEST) if close and close.value else close


def find_guests(text: str, original: str) -> Fact | None:
    everybody = next((match for pattern in say.TOTALS for match in pattern.finditer(text)), None)
    if everybody:
        return Fact(number(everybody[1]), _cut(original, everybody))
    total = say.SUM.search(text)
    if total:
        a, b = (part for part in total.groups() if part)
        return Fact(number(a) + number(b), _cut(original, total), Why.SUM)
    for span in (match for pattern in say.RANGES for match in pattern.finditer(text)):
        low, high = sorted(number(part) for part in span.groups())
        if 1 < low < high:
            return Fact(high, _cut(original, span), Why.RANGE, (str(low), str(high)))
    people, *others = say.COUNTS
    named = [match for match in people.finditer(text) if not say.HELPERS.search(text[match.end() :])]
    # The same number can be found twice. Words with "guests" prove the most, and after them the longest words.
    rest = sorted((match for pattern in others for match in pattern.finditer(text)), key=lambda match: -len(match[0]))
    return _decide(((number(match[1]), match) for match in [*named, *rest] if number(match[1]) > 1), original)


_ZIP = re.compile(r"(?<![\d$#-])(9\d{4})(?:-\d{4})?(?!\d)(?!\s*(?:sq|people|dollars))")


def find_place(text: str, original: str, shop: Shop) -> Fact | None:
    """A ZIP code, or the name of a town. Towns outside of our areas are kept too, so that somebody can ask."""
    zips = list(_ZIP.finditer(text))
    if zips:
        found = _decide(((match[1], match) for match in zips), original)
        return Fact(found.value, found.words, Why.OUTSIDE) if found and found.value and found.value not in shop.towns else found
    matches = []
    for town in dict.fromkeys(shop.towns.values()):
        before = rf"\b{say.AT} " if plain(town) in say.ALSO_NAMES else r"\b"
        matches += [(town, match) for match in re.finditer(rf"{before}(?P<town>{re.escape(plain(town))})\b", text)]
    found = _decide(matches, original)
    if found:
        # "in Julian" proves the place, but only the town itself is marked.
        return Fact(found.value, re.sub(rf"^{say.AT} ", "", found.words, flags=re.IGNORECASE), found.why, found.options)
    other = re.search(rf"\b{say.AT} (?P<town>{say.NEIGHBORS})\b", text)
    words = original[other.start("town") : other.end("town")] if other else ""
    return Fact(words, words, Why.OUTSIDE) if words else None


def find_ground(text: str, original: str, language: str) -> Fact | None:
    return _decide(_all([*say.GROUNDS, say.ENGLISH_CONCRETE] if language == "en" else say.GROUNDS, text), original)


def find_cover(text: str, original: str) -> Fact | None:
    for value, pattern in say.COVERS:
        match = re.search(rf"\b(?:{pattern})\b", text)
        if match:
            return Fact(value, _cut(original, match))
    return None


# ---------------------------------------------------------------- money and questions

_FIGURE = r"\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?"
_MONEY = re.compile(rf"\$ ?({_FIGURE})(?:\.\d\d)? ?(k|mil)?\b|\b({_FIGURE}) ?(k|mil)?(?: (?:dollars|dolares|usd|bucks)|(?<=k)\b)")
_PER_PIECE = re.compile(r" ?(?:/|each|apiece|a piece|per|a head|a person|cada|por)\b")
_SENTENCE_ENDS = (". ", "!", "?", "\n")


def amounts(text: str) -> list[tuple[int, re.Match[str]]]:
    result = []
    for match in _MONEY.finditer(text):
        figure, thousand = (match[1], match[2]) if match[1] else (match[3], match[4])
        result.append((round(float(figure.replace(",", "")) * (1000 if thousand else 1)), match))
    return result


def find_budget(text: str, original: str) -> Fact | None:
    """Only an amount in a sentence about spending. The price of a chair is not a budget."""
    found = []
    for amount, match in amounts(text):
        if _PER_PIECE.match(text, match.end()):
            continue
        start = max(text.rfind(mark, 0, match.start()) for mark in _SENTENCE_ENDS) + 1
        end = min((at for mark in _SENTENCE_ENDS if (at := text.find(mark, match.end())) >= 0), default=len(text))
        if say.ABOUT_MONEY.search(text[start:end]):
            found.append((amount, match))
    if len(found) == 2 and re.fullmatch(r" ?(?:-|to|and|or|a|y|o) ?", text[found[0][1].end() : found[1][1].start()]):
        low, high = found
        return Fact(max(low[0], high[0]), original[low[1].start() : high[1].end()].strip(), Why.RANGE, (str(low[0]), str(high[0])))
    return _decide(found, original)


def find_questions(original: str) -> list[str]:
    """What the customer wants to know, in their own words. A person answers it."""
    found = [" ".join(part.split()) for part in re.findall(r"¿?[^.!?¿\n]*[^.!?¿\n\s][^.!?¿\n]*\?", original)]
    return [part[:200] for part in found if len(part) > 5][:MOST_QUESTIONS]


def warnings(original: str) -> list[str]:
    """Words that must never change a price by themselves: orders to the assistant and wishes for a discount."""
    text = plain(original)
    return [name for name, pattern in (("orders", say.ORDERS), ("discount", say.DISCOUNT)) if pattern.search(text)]
