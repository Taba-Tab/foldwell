"""Searching in lists: every word has to appear somewhere, in any case, and "solis" also finds "Solís"."""

import unicodedata
from typing import Any

from sqlalchemy import ColumnElement, func, or_

MOST_WORDS = 5
# Letters that Unicode does not take apart
WHOLE = {"ł": "l", "ø": "o", "đ": "d", "ß": "s", "æ": "a", "œ": "o", "ı": "i"}


def _base(letter: str) -> str:
    return WHOLE.get(letter) or unicodedata.normalize("NFD", letter)[0]


# All small letters of Western and Central Europe that carry a mark
MARKED = "".join(letter for letter in map(chr, range(0xDF, 0x180)) if letter.islower() and _base(letter) != letter)
BARE = "".join(map(_base, MARKED))
TABLE = str.maketrans(MARKED, BARE)


def bare(text: str) -> str:
    return text.lower().translate(TABLE)


def words_of(text: str) -> list[str]:
    return bare(text).split()[:MOST_WORDS]


def fits(text: str, *columns: Any) -> list[ColumnElement[bool]]:
    """One condition for each word of the search. A percent sign is searched like any other sign."""
    plain = [func.translate(func.lower(column), MARKED, BARE) for column in columns]
    return [or_(*(column.contains(word, autoescape=True) for column in plain)) for word in words_of(text)]
