"""CSV files as people really have them: from Excel, with semicolons, with a mark at the start, with lines of different length."""

import csv
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from io import StringIO
from typing import Any

MOST_BYTES = 1_000_000
MOST_ROWS = 1_000
MOST_COLUMNS = 60
DELIMITERS = ",;\t|"
# A cell that starts with one of these would be calculated by a spreadsheet.
FORMULA = ("=", "+", "-", "@", "\t", "\r")

NUMBER = re.compile(r"-?(\d+(\.\d*)?|\.\d+)")
WITH_THOUSANDS = re.compile(r"-?\d{1,3}(,\d{3})+(\.\d+)?")
WITH_COMMA = re.compile(r"-?\d+,\d{1,2}")


class Unreadable(ValueError):
    """The file cannot be read at all. The message says what helps."""


@dataclass(frozen=True, slots=True)
class Sheet:
    head: list[str]
    # The line in the file, and its cells
    rows: list[tuple[int, list[str]]]


def read_sheet(data: bytes) -> Sheet:
    if len(data) > MOST_BYTES:
        raise Unreadable("This file is larger than 1 MB. Please split the list.")
    if data.startswith(b"PK"):
        raise Unreadable("This is an Excel file. In Excel, choose Save as and then CSV UTF-8.")
    text = _decoded(data)
    if "\0" in text:
        raise Unreadable("This is not a CSV file. In Excel, choose Save as and then CSV UTF-8.")
    lines = _lines(text)
    if len(lines) < 2 or len(lines[0][1]) < 2:
        raise Unreadable("The first line needs the names of the columns, and the items stand below it.")
    head, rows = lines[0][1], lines[1:]
    if len(head) > MOST_COLUMNS or len(rows) > MOST_ROWS:
        raise Unreadable(f"At most {MOST_ROWS:,} rows and {MOST_COLUMNS} columns at a time. This file has {len(rows):,} rows and {len(head)} columns.")
    return Sheet(head, [(line, cells + [""] * (len(head) - len(cells))) for line, cells in rows])


def _decoded(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _lines(text: str) -> list[tuple[int, list[str]]]:
    """All lines with something in them. Empty cells at the end of a line do not count."""
    first = next((line for line in text.splitlines() if line.strip()), "")
    delimiter = max(DELIMITERS, key=lambda one: len(next(csv.reader([first], delimiter=one), [])))
    reader, found, line = csv.reader(StringIO(text, newline=""), delimiter=delimiter), [], 1
    try:
        for cells in reader:
            clean = [_bare(cell.strip()) for cell in cells]
            while clean and not clean[-1]:
                clean.pop()
            if clean:
                found.append((line, clean))
            line = reader.line_num + 1
    except csv.Error as error:
        raise Unreadable(f"Line {line} cannot be read. Maybe a quotation mark is missing.") from error
    return found


def _bare(cell: str) -> str:
    """Takes away the mark that `safe` has put in front."""
    return cell[1:].strip() if cell.startswith("'") and cell[1:].startswith(FORMULA) else cell


def plain(text: str) -> str:
    """Small letters and numbers only, so that "Qty." and "qty" are the same."""
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def guess(head: Sequence[str], names: Mapping[str, Iterable[str]]) -> dict[str, int]:
    """For each of our fields the column that is called like it. Every column is used once."""
    titles, found = [plain(title) for title in head], dict[str, int]()
    for key, known in names.items():
        for name in known:
            index = next((i for i, title in enumerate(titles) if title == plain(name) and i not in found.values()), None)
            if index is not None:
                found[key] = index
                break
    return found


def number(text: str) -> Decimal:
    """A number as people write it, for example $1,200. Anything unclear is a mistake with a hint, never a guess."""
    bare = re.sub(r"[$\s]", "", text)[:40]
    if WITH_THOUSANDS.fullmatch(bare):
        bare = bare.replace(",", "")
    if NUMBER.fullmatch(bare):
        return Decimal(bare)
    if WITH_COMMA.fullmatch(bare):
        raise ValueError(f"Please write {bare.replace(',', '.')} with a point.")
    if start := NUMBER.match(bare):
        raise ValueError(f"Please write only the number {start[0]}.")
    raise ValueError("Please enter a number.")


def safe(value: Any) -> str:
    """Text that looks like a formula gets a mark in front, and the spreadsheet leaves it alone."""
    text = "" if value is None else str(value)
    return f"'{text}" if text.startswith(FORMULA) else text


def write_sheet(head: Sequence[str], rows: Iterable[Sequence[Any]]) -> bytes:
    """Opens in Excel with the right letters, because of the mark at the start of the file."""
    out = StringIO(newline="")
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow([safe(title) for title in head])
    writer.writerows([safe(cell) for cell in row] for row in rows)
    return out.getvalue().encode("utf-8-sig")
