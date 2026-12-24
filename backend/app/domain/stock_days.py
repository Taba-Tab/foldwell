"""On which days an order uses an item."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True, slots=True)
class Use:
    """So many pieces of one item from the first to the last day, cleaning included."""

    item_id: int
    quantity: int
    first_day: date
    last_day: date

    def days(self) -> list[date]:
        return days_between(self.first_day, self.last_day)


def days_between(first: date, last: date) -> list[date]:
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]


def use_of(item_id: int, quantity: int, delivery_day: date, pickup_day: date, cleaning_days: int) -> Use:
    """Pieces are away from the delivery to the pickup, and then they are cleaned."""
    return Use(item_id, quantity, delivery_day, pickup_day + timedelta(days=cleaning_days))


def changes(old: Iterable[Use], new: Iterable[Use]) -> dict[tuple[int, date], int]:
    """What has to be added or taken away per item and day when an order changes."""
    difference: dict[tuple[int, date], int] = {}
    for sign, uses in ((-1, old), (1, new)):
        for use in uses:
            for day in use.days():
                difference[(use.item_id, day)] = difference.get((use.item_id, day), 0) + sign * use.quantity
    return {key: value for key, value in difference.items() if value}


def lowest_free(free: Mapping[tuple[int, date], int], item_id: int, days: Iterable[date]) -> int:
    """How many pieces are free on every one of these days."""
    return min(free[(item_id, day)] for day in days)
