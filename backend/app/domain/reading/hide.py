"""Takes personal details out of a message before anything else reads it, and puts them back afterwards.

Email addresses, phone numbers, street addresses and the known name of the sender become placeholders. Town and ZIP code
stay, because the price of the delivery depends on them.
"""

import re
from dataclasses import dataclass, field

from app.domain.reading.dates import MONTHS, WEEKDAYS
from app.domain.reading.text import plain

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"(?<![\d$/-])(?:\+?\d{1,2}[ .-]?)?(?:\(\d{3}\)[ .-]?|\d{3}[ .-]?)\d{3}[ .-]?\d{4}(?![\d/-])|(?<![\d$/-])\d{3}[.-]\d{4}(?![\d/-])")

_TYPES = "Street|St|Avenue|Ave|Road|Rd|Drive|Dr|Lane|Ln|Court|Ct|Boulevard|Blvd|Terrace|Ter|Circle|Cir|Trail|Trl|Highway|Hwy|Parkway|Pkwy|Way|Place|Pl|Loop|Row"
_SAFE_TYPES = "street|st|avenue|ave|road|rd|drive|dr|lane|ln|court|ct|boulevard|blvd|terrace|highway|hwy"
_UNIT = r"(?:,?\s*(?:Apt|Apartment|Unit|Suite|Ste|Apto|#)\.?\s*[\w-]+)?"
_CAPITAL = r"[A-ZÁÉÍÓÚÑ][\w'’.-]*"
_SPANISH = r"(?:Calle|Avenida|Av\.|Camino|Paseo|Calzada|Carretera|Privada|V[ií]a|Rancho)"
_SMALL = r"(?:de |del |la |las |los |el )*"
# "1840 Quail Garden Drive", with capital letters
_ENGLISH = rf"\b\d{{1,6}}[A-Za-z]?\s+(?:[NSEW]\.?\s+)?(?:{_CAPITAL}\s+){{1,4}}(?:{_TYPES})\b\.?{_UNIT}"
# "1840 quail garden drive", typed in a hurry. Words that belong to a party and not to a street stop it.
_THINGS = "people|guests|persons|adults|kids|children|tables|chairs|seats|feet|ft|minutes|hours|personas|invitados|mesas|sillas"
_NOT_A_STREET = rf"(?:{_THINGS}|of|on|in|at|the|our|for|and|or|de|en|la|el)\b"
_HURRY = rf"\b\d{{1,6}}\s+(?:(?!{_NOT_A_STREET})[a-z'’.-]+\s+){{1,3}}(?:{_SAFE_TYPES})\b\.?{_UNIT}"
# "Calle Olmo 123" and "1200 Avenida Encinas"
_FIRST_TYPE = rf"(?:\b\d{{1,6}}\s+)?\b{_SPANISH}\s+{_SMALL}{_CAPITAL}(?:\s+{_CAPITAL}){{0,3}}(?:,?\s*(?:#|No\.?|n[uú]mero)?\s*\d{{1,6}}(?!\d))?"
STREET = re.compile(f"{_FIRST_TYPE}|{_ENGLISH}|{_HURRY}")

PLACEHOLDER = re.compile(r"\[(?:email|phone|address|name) \d+\]")
# June Park wants to celebrate in June: a name that is also a month is hidden only together with the rest of the name.
_ALSO_A_WORD = {*MONTHS, *WEEKDAYS, "rose", "hill", "park", "grace", "joy", "will", "mark", "summer", "autumn", "daisy", "ray", "bill"}


@dataclass
class Hidden:
    """The message as it may be read, and the details that stay here."""

    text: str
    secrets: dict[str, str] = field(default_factory=dict)

    def back(self, words: str) -> str:
        """The same words with the details of the original message."""
        return PLACEHOLDER.sub(lambda found: self.secrets.get(found[0], found[0]), words)


def hide(text: str, name: str = "") -> Hidden:
    hidden = Hidden(text)
    _replace(hidden, EMAIL, "email")
    _replace(hidden, PHONE, "phone")
    _replace(hidden, STREET, "address")
    for pattern in _names(name):
        _replace(hidden, pattern, "name")
    return hidden


def _replace(hidden: Hidden, pattern: re.Pattern[str], what: str) -> None:
    def cover(found: re.Match[str]) -> str:
        known = next((mark for mark, words in hidden.secrets.items() if words == found[0] and mark.startswith(f"[{what}")), "")
        mark = known or f"[{what} {sum(key.startswith(f'[{what}') for key in hidden.secrets) + 1}]"
        hidden.secrets[mark] = found[0]
        return mark

    # Placeholders that are already there are never looked into.
    parts = re.split(f"({PLACEHOLDER.pattern})", hidden.text)
    hidden.text = "".join(part if PLACEHOLDER.fullmatch(part) else pattern.sub(cover, part) for part in parts)


def _names(name: str) -> list[re.Pattern[str]]:
    """The whole name first, then each part of it that is not also an ordinary word."""
    parts = [part for part in re.split(r"[\s,]+", name.strip()) if len(part) > 2]
    single = [part for part in parts if plain(part) not in _ALSO_A_WORD]
    whole = [r"\s+".join(re.escape(part) for part in name.split())] if len(parts) > 1 else []
    return [re.compile(rf"(?<!\w){pattern}(?!\w)", re.IGNORECASE) for pattern in [*whole, *map(re.escape, single)]]


_FROM = re.compile(r"\s*(?:from|de)\s*:\s*\"?([^<\n\"]*?)\"?\s*<?([\w.+-]+@[\w-]+(?:\.[\w-]+)+)>?\s*", re.IGNORECASE)
_SUBJECT = re.compile(r"\s*(?:subject|asunto)\s*:\s*(.+?)\s*", re.IGNORECASE)
_HEADER = re.compile(r"\s*(?:from|to|cc|sent|date|subject|de|para|enviado|fecha|asunto)\s*:.*", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class Pasted:
    name: str
    email: str
    phone: str
    subject: str
    body: str


def take_apart(text: str) -> Pasted:
    """An email that somebody has pasted with its first lines: who wrote it, about what, and the text itself."""
    lines = text.strip().splitlines()
    head = 0
    while head < len(lines) and _HEADER.fullmatch(lines[head]):
        head += 1
    sender = next((found for line in lines[:head] if (found := _FROM.fullmatch(line))), None)
    subject = next((found for line in lines[:head] if (found := _SUBJECT.fullmatch(line))), None)
    # A customer may begin with "Date: June 12". Only the lines of a real email are taken off.
    body = "\n".join(lines[head:] if sender or subject else lines).strip()
    email = sender[2] if sender else next((found[0] for found in EMAIL.finditer(body)), "")
    phone = next((found[0].strip() for found in PHONE.finditer(EMAIL.sub("", body))), "")
    return Pasted(sender[1].strip() if sender else "", email, phone, subject[1] if subject else "", body)
