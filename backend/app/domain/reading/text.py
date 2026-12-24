"""A plain copy of a message for searching, and numbers that are written as words."""

import re
import unicodedata

SAME_AS = {"’": "'", "‘": "'", "´": "'", "“": '"', "”": '"', "–": "-", "—": "-", "\u00a0": " ", "\u202f": " "}

UNITS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
         "uno": 1, "una": 1, "un": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9}  # fmt: skip
TEENS = {"ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
         "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15, "dieciseis": 16, "diecisiete": 17, "dieciocho": 18, "diecinueve": 19,
         "veintiuno": 21, "veintidos": 22, "veintitres": 23, "veinticuatro": 24, "veinticinco": 25,
         "veintiseis": 26, "veintisiete": 27, "veintiocho": 28, "veintinueve": 29}  # fmt: skip
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
        "veinte": 20, "treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80, "noventa": 90}  # fmt: skip
HUNDREDS = {"cien": 100, "ciento": 100, "doscientos": 200, "doscientas": 200, "trescientos": 300, "trescientas": 300, "cuatrocientos": 400, "quinientos": 500}


def _any(words: dict[str, int]) -> str:
    return "|".join(sorted(words, key=len, reverse=True))


_BELOW_100 = rf"(?:(?:{_any(TENS)})(?:(?:[ -]| y )(?:{_any(UNITS)}))?|{_any(TEENS)}|{_any(UNITS)})"
IN_WORDS = (
    rf"(?:(?:(?:a|{_any(UNITS)}) hundred|{_any(HUNDREDS)})(?:(?: and | )(?:{_BELOW_100}))?"
    rf"|(?:{_any(TENS)})(?:(?:[ -]| y )(?:{_any(UNITS)}))?|{_any(TEENS)}|a dozen|una docena|{_any(UNITS)})"
)
IN_FIGURES = r"\d{1,3}(?:,\d{3})+|\d{1,6}"
# Any number, in figures or in words. Use it on plain text only.
NUMBER = rf"(?:{IN_FIGURES}|{IN_WORDS})"
A_PAIR = r"a couple(?: of)?|a pair of|un par de"  # good for heaters, but "a couple of friends" is not a number of guests
_NUMBER = re.compile(rf"(?<![\w.,$])(?:{IN_FIGURES})(?![\d])|\b(?:{A_PAIR}|{IN_WORDS})\b")


def plain(text: str) -> str:
    """Small letters without accents. Every character keeps its place, so what is found here can be cut out of the original."""
    return "".join(_plain_char(char) for char in text)


def _plain_char(char: str) -> str:
    char = SAME_AS.get(char, char)
    base = unicodedata.normalize("NFD", char)[0].lower()
    return base if len(base) == 1 else char


def number(words: str) -> int:
    """'1,200', 'eighty' and 'ciento veinte' as numbers. Expects one number in plain text."""
    words = words.strip()
    if words[0].isdigit():
        return int(words.replace(",", ""))
    if words in {"a dozen", "una docena"}:
        return 12
    if re.fullmatch(A_PAIR, words):
        return 2
    total = 0
    for word in re.split(r"[ -]+", words):
        if word == "hundred":
            total = max(total, 1) * 100
        total += UNITS.get(word, 0) + TEENS.get(word, 0) + TENS.get(word, 0) + HUNDREDS.get(word, 0)
    return total


def numbers_in(text: str) -> list[int]:
    """All numbers of a plain text in their order. A single 'one' or 'un' is an article and not a number."""
    return [number(found[0]) for found in _NUMBER.finditer(text) if found[0] not in {"one", "un", "una", "uno"}]


def same_words(text: str) -> str:
    """For comparing quotes: a line break counts like a space, and curly quotation marks like straight ones."""
    return " ".join(plain(text).split())
