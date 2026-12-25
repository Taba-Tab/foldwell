"""Checks that cannot run behind a button, with their dates. The proof page shows them below the automatic ones.

A line belongs here only after the check was really done. Every one names the paper in docs/ with the full result.
"""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class HandCheck:
    day: date
    title: str
    result: str
    paper: str


BY_HAND: tuple[HandCheck, ...] = (
    HandCheck(
        date(2026, 12, 25),
        "A backup was restored into an empty database",
        "1,261,861 rows and 4,747 files were back in 21 seconds. All 59 tables, the sum of the ledger and every file were equal.",
        "docs/runbook.md",
    ),
    HandCheck(
        date(2026, 12, 25),
        "Five protections were taken out on purpose",
        "The tests noticed every one: the stock lock, the payment reference, the wall between customers, the price of the server and the number of a crew report.",
        "docs/proof/broken-on-purpose.md",
    ),
    HandCheck(
        date(2026, 12, 25),
        "The database was stopped while the application was running",
        "Every page said that it is back in a moment, the planner kept its plan, and the first answer came 50 ms after the database had started.",
        "docs/runbook.md",
    ),
    HandCheck(
        date(2026, 12, 25),
        "Every kind of page and paper was looked at in three rounds",
        "Phone, tablet, laptop and large screen, day and evening, and 47 pages of PDF. What did not look right was repaired and looked at again.",
        "docs/reviews/README.md",
    ),
)
