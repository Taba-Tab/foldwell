"""Days and times of day in English and Spanish. Works on plain text (see text.py)."""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta

from app.domain.reading.facts import Fact, Why

_ENGLISH = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
_SPANISH = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
MONTHS = {name: i + 1 for names in (_ENGLISH, _SPANISH) for i, name in enumerate(names)}
MONTHS |= {name[:3]: i + 1 for i, name in enumerate(_ENGLISH)} | {"sept": 9, "setiembre": 9}
# The usual slips of the finger
MONTHS |= {"januray": 1, "janurary": 1, "febuary": 2, "feburary": 2, "febrary": 2, "aprill": 4, "apirl": 4, "agust": 8, "augest": 8, "setember": 9,
           "septmber": 9, "septembre": 9, "ocotber": 10, "octuber": 10, "novemeber": 11, "novembre": 11, "decemeber": 12, "desember": 12}  # fmt: skip
WEEKDAYS = {name: i for names in (
    ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"], ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"],
) for i, name in enumerate(names)}  # fmt: skip
WEEKDAYS |= {"mon": 0, "tue": 1, "tues": 1, "wed": 2, "thu": 3, "thur": 3, "thurs": 3, "fri": 4, "sat": 5, "sun": 6}


def _any(words: dict[str, int]) -> str:
    return "|".join(sorted(words, key=len, reverse=True))


_MONTH, _WEEKDAY = _any(MONTHS), _any(WEEKDAYS)
_TH = r"(?:st|nd|rd|th|ro|o)?"
_YEAR = r"(?:,?\s+(?:de\s+|del\s+)?(?P<year>(?:19|20)\d\d)\b)?"
_BEFORE = rf"(?:\b(?P<weekday>{_WEEKDAY})\.?,?\s+(?:the\s+|el\s+)?)?"
_AFTER = rf"(?:,?\s*\(?(?:a\s+)?(?P<after>{_WEEKDAY})\b\)?)?"
# "may 12 people come" is not a day in May
_NO_COUNT = r"(?!\d|:\d|\s*(?:people|guests|persons|persones|personas|invitados|am|pm|a\.m|p\.m|kids|adults|tables|chairs|feet|ft|%))"
_MORE_DAYS = rf"(?:\s*(?:-|to|and|through|y|al|&)\s*(?P<last>\d{{1,2}}){_TH}{_NO_COUNT})?"

_WRITTEN = [
    re.compile(rf"{_BEFORE}\b(?P<month>{_MONTH})\.?\s+(?:the\s+)?(?P<day>\d{{1,2}}){_TH}{_NO_COUNT}{_MORE_DAYS}{_YEAR}{_AFTER}"),
    re.compile(rf"{_BEFORE}\b(?P<day>\d{{1,2}}){_TH}{_MORE_DAYS}\s+(?:de\s+|of\s+)?(?P<month>{_MONTH})\b\.?{_YEAR}{_AFTER}"),
]
_ISO = re.compile(r"\b(?P<year>20\d\d)-(?P<month>\d{1,2})-(?P<day>\d{1,2})\b")
_FIGURES = re.compile(
    rf"{_BEFORE}(?<![\d/$.,-])(?!24/7)(?P<a>\d{{1,2}})(?P<mark>[/.-])(?P<b>\d{{1,2}})(?:(?P=mark)(?P<year>20\d\d|\d\d))?(?![\d/])(?!\s*(?:acre|hour|mile|inch|cup|people|guests|personas|of\b))"
)
_NTH = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4, "last": 5,
        "primer": 1, "primero": 1, "segundo": 2, "tercer": 3, "tercero": 3, "cuarto": 4, "ultimo": 5}  # fmt: skip
_COUNTED = re.compile(rf"\b(?P<nth>{_any(_NTH)})\s+(?P<weekday>{_WEEKDAY})\s+(?:in|of|de)\s+(?P<month>{_MONTH})\b{_YEAR}")
_SOMETIME = r"in|of|for|this|next|early|late|mid|sometime in|around|en|para|de|principios de|finales de|mediados de"
_MONTH_ONLY = re.compile(rf"\b(?:{_SOMETIME})[ -]+(?:early |late |mid[ -]|the end of |next )?(?P<month>{_MONTH})\b(?!\s+\d)(?:\s+(?P<year>20\d\d))?")
_SOON = rf"(?:this|next|this coming|coming|el proximo|este|el)\s+(?:{_WEEKDAY}|weekend|fin de semana|month|mes|week|semana)\b(?:\s+que viene)?"
_RELATIVE = re.compile(rf"\b{_SOON}|\btomorrow\b|\bin (?:a|two|three|2|3) weeks?\b")
# Days that belong to something else: an answer until May 3, a delivery on the day before
_OTHER = (
    r"by|before|until|till|since|deliver\w*|drop(?:ped)?[- ]?off|set[- ]?up|pick(?:ed)?[- ]?up|collect\w*|born|engaged|met|antes del?|hasta|entreg\w*|recog\w*"
)
_OTHER_DAY = re.compile(rf"\b(?:{_OTHER})\b[^.,;!?\n\d]{{0,16}}$")
# "the 4th of July weekend" and "the week of June 7" name some days, not one
_MANY_AFTER = re.compile(r"(?:'s)? (?:weekend|week)\b")
_MANY_BEFORE = re.compile(r"\b(?:weekend|week|fin de semana|semana) (?:of|del?)(?: the)? ?$")


@dataclass(frozen=True, slots=True)
class Day:
    """A day in a text. Two possible dates when 5/6 can be May 6 or June 5. It fits when it is one day, on the right weekday."""

    start: int
    end: int
    dates: tuple[date, ...]
    weekday: int | None = None
    has_year: bool = False
    is_one_day: bool = True

    @property
    def fits(self) -> bool:
        return self.is_one_day and (self.weekday is None or any(day.weekday() == self.weekday for day in self.dates))


def _make(year: int | None, month: int, day: int, today: date) -> date | None:
    """Without a year, the next such day counts."""
    try:
        if year:
            return date(year, month, day)
        found = date(today.year, month, day)
        return found if found >= today else date(today.year + 1, month, day)
    except ValueError:
        return None


def _year(words: str | None) -> int | None:
    return None if not words else int(words) if len(words) == 4 else 2000 + int(words)


def days(text: str, today: date) -> list[Day]:
    """All days that a text names, in their order."""
    found: list[Day] = []

    def add(match: re.Match[str], *options: tuple[int, int]) -> None:
        groups = match.groupdict()
        year = _year(groups.get("year"))
        weekday = WEEKDAYS.get(groups.get("weekday") or groups.get("after") or "")
        dates = tuple(dict.fromkeys(day for month, number in options if (day := _make(year, month, number, today))))
        if dates and not any(match.start() < other.end and match.end() > other.start for other in found):
            more = _MANY_AFTER.match(text, match.end())
            is_one_day = not more and not _MANY_BEFORE.search(text[max(0, match.start() - 30) : match.start()])
            found.append(Day(match.start(), more.end() if more else match.end(), dates, weekday, bool(year), is_one_day))

    for match in _ISO.finditer(text):
        add(match, (int(match["month"]), int(match["day"])))
    for pattern in _WRITTEN:
        for match in pattern.finditer(text):
            add(match, (MONTHS[match["month"]], int(match["day"])))
    for match in _FIGURES.finditer(text):
        a, b = int(match["a"]), int(match["b"])
        if match["mark"] == "/" or match["year"]:
            add(match, *((month, day) for month, day in ((a, b), (b, a)) if month <= 12 and 1 <= day <= 31))
    for match in _COUNTED.finditer(text):
        counted = _nth_weekday(_NTH[match["nth"]], WEEKDAYS[match["weekday"]], MONTHS[match["month"]], _year(match["year"]), today)
        add(match, (counted.month, counted.day))
    return sorted(found, key=lambda day: day.start)


def _nth_weekday(nth: int, weekday: int, month: int, year: int | None, today: date) -> date:
    def in_year(year: int) -> date:
        first = date(year, month, 1)
        found = first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (nth - 1))
        return found if found.month == month else found - timedelta(days=7)

    found = in_year(year or today.year)
    return found if year or found >= today else in_year(today.year + 1)


def find_date(text: str, original: str, today: date, language: str) -> Fact | None:
    """The day of the event, or why the message does not settle it."""
    everything = [day for day in days(text, today)]
    wanted = [day for day in everything if not _OTHER_DAY.search(text[max(0, day.start - 45) : day.start])] or everything[:1]
    wanted = [day for day in wanted if not (day.has_year and day.dates[-1] < today)] or wanted[:1]
    if not wanted:
        return _unclear(text, original)
    first = wanted[0]
    others = [day for day in wanted if set(day.dates).isdisjoint(first.dates)]
    if not others:
        first = max(wanted, key=lambda day: day.end - day.start)  # "Saturday, June 12, 2027" proves more than "June 12"
    words = original[first.start : first.end].strip()
    if others:
        last = others[-1]
        both = original[first.start : last.end] if last.end - first.start <= 80 else words
        return Fact(None, both, Why.TWO, tuple(day.dates[0].isoformat() for day in (first, *others[:2])))
    if not first.is_one_day:
        return Fact(None, words, Why.RELATIVE)
    if not first.fits:
        return Fact(None, words, Why.WEEKDAY, tuple(day.isoformat() for day in first.dates[:1]))
    options = [day for day in first.dates if first.weekday is None or day.weekday() == first.weekday]
    if len(options) > 1 and language == "es":
        return Fact(None, words, Why.ORDER, tuple(day.isoformat() for day in options))
    if options[0] < today:
        return Fact(None, words, Why.OVER, (options[0].isoformat(),))
    return Fact(options[0].isoformat(), words)


def _unclear(text: str, original: str) -> Fact | None:
    month = _MONTH_ONLY.search(text)
    if month:
        return Fact(None, original[month.start() : month.end()], Why.MONTH, (str(MONTHS[month["month"]]),))
    relative = _RELATIVE.search(text)
    return Fact(None, original[relative.start() : relative.end()], Why.RELATIVE) if relative else None


# ---------------------------------------------------------------- times of day

_HALF = r"(?:\s*(?P<{0}half>am|pm|a\.\s?m\.?|p\.\s?m\.?)(?![a-z])|\s+(?:de|en|por) la (?P<{0}part>manana|tarde|noche))?"
_HOUR = r"(?P<{0}hour>\d{{1,2}})(?::(?P<{0}minute>\d\d))?" + _HALF
_CLOCK = rf"(?:{_HOUR}|(?P<{{0}}word>noon|midnight|mediodia|medianoche))(?![\d/%:]|\s*(?:people|guests|personas|invitados|-?\s*(?:ft|foot|feet)))"
_ALONE = r"(?<![\w/$.,:-])"
_FROM_TO = re.compile(_ALONE + _CLOCK.format("a") + r"\s*(?:-|to|until|till|a|hasta|and|y)\s*(?:las?\s+|el\s+|la\s+)?" + _CLOCK.format("b"))
_ONE_TIME = re.compile(_ALONE + _CLOCK.format("a"))
_NOT_THE_PARTY = r"call|reach|text me|phone|available|free|llam\w*|marc\w*|deliver\w*|set[- ]?up|entreg\w*|pick[- ]?up|until|till|hasta"
_OTHER_TIME = re.compile(rf"\b(?:{_NOT_THE_PARTY})\b[^.!?\n]{{0,18}}$")
# "Dinner at 6" needs no pm.
_MEAL = re.compile(
    r"\b(?:(?P<late>dinner|supper|cena)|lunch|luncheon|almuerzo|comida)(?: \w+)? (?:at|a las?) (?P<hour>\d{1,2})(?::(?P<minute>\d\d))?"
    r"(?![\d:/]| ?(?:am|pm|people|guests|personas|tables|mesas))"
)


def _minutes(match: re.Match[str], side: str) -> int | None:
    """Minutes after midnight, or None when the text does not say whether it is morning or evening."""
    word = match[f"{side}word"]
    if word:
        return 720 if word in {"noon", "mediodia"} else 1440
    hour, minute = int(match[f"{side}hour"]), int(match[f"{side}minute"] or 0)
    if hour > 24 or minute > 59:
        return None
    half, part = match[f"{side}half"], match[f"{side}part"]
    if half or part:
        if hour > 12:
            return hour * 60 + minute
        late = (half or "").startswith("p") or part in {"tarde", "noche"}
        return (hour % 12 + (12 if late else 0)) * 60 + minute
    return hour * 60 + minute if hour > 12 and match[f"{side}minute"] else None


def _clock(minutes: int) -> str:
    return f"{minutes // 60:02}:{minutes % 60:02}"


def times(text: str) -> Iterator[tuple[int, int, str]]:
    """Start, end and value of the times in a text: '16:00-22:00' or '16:00'."""
    covered = 0
    for match in _FROM_TO.finditer(text):
        end = _minutes(match, "b")
        start = _minutes(match, "a")
        if end is None:
            continue
        if start is None and match["ahour"]:
            # "from 4 to 10 pm": the first hour belongs to the same half of the day, unless it would be later then
            hour, minute = int(match["ahour"]) % 12, int(match["aminute"] or 0)
            late = (hour + 12) * 60 + minute
            start = late if end > 720 and late < end else hour * 60 + minute
        if start is not None:
            covered = match.end()
            yield match.start(), match.end(), f"{_clock(start)}-{_clock(end)}"
    for match in _ONE_TIME.finditer(text, covered):
        at = _minutes(match, "a")
        if at is not None:
            yield match.start(), match.end(), _clock(at)
    for match in _MEAL.finditer(text, covered):
        hour = int(match["hour"])
        if 5 <= hour <= 10 if match["late"] else hour in {12, 1, 2}:
            yield match.start(), match.end(), _clock((hour % 12 + 12) * 60 + int(match["minute"] or 0))


def find_time(text: str, original: str) -> Fact | None:
    for start, end, value in times(text):
        if not _OTHER_TIME.search(text[max(0, start - 30) : start]):
            return Fact(value, original[start:end].strip())
    return None
