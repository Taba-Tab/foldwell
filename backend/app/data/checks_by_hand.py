"""Checks that a person has done, with their dates. The proof page shows them below the automatic ones.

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


BY_HAND: tuple[HandCheck, ...] = ()
