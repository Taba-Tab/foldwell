"""What a reading consists of. Every value carries the exact words that prove it."""

from dataclasses import dataclass, field
from enum import StrEnum


class Name(StrEnum):
    """The facts that an event needs, in the order of the form."""

    KIND = "kind"
    GUESTS = "guests"
    DATE = "date"
    TIME = "time"
    PLACE = "place"
    GROUND = "ground"
    COVER = "cover"
    BUDGET = "budget"


class Why(StrEnum):
    """Why a value is missing, or what somebody should know about it."""

    CLEAR = ""
    # without a value
    TWO = "two"  # the message names two different ones
    MONTH = "month"  # only the month is known
    WEEKDAY = "weekday"  # the date and its weekday do not belong together
    RELATIVE = "relative"  # "next Saturday"
    ORDER = "order"  # 5/6 can be May 6 or June 5
    OVER = "over"  # the day is in the past
    # with a value
    RANGE = "range"  # the larger number of a range
    SUM = "sum"  # adults and children together
    CLOSEST = "closest"  # the closest of the six kinds of events
    OUTSIDE = "outside"  # not one of our towns


@dataclass(frozen=True, slots=True)
class Fact:
    value: str | int | None
    words: str
    why: Why = Why.CLEAR
    options: tuple[str, ...] = ()  # the values between which the message does not decide


@dataclass(frozen=True, slots=True)
class Wish:
    """Something the customer asks for. Without a code it is not in our catalog."""

    words: str
    code: str = ""
    quantity: int = 0  # 0 when the message does not say how many
    wanted: bool = True  # False for "we have our own chairs"


@dataclass(frozen=True, slots=True)
class Reading:
    language: str = "en"
    facts: dict[Name, Fact] = field(default_factory=dict)
    wishes: list[Wish] = field(default_factory=list)
    questions: list[str] = field(default_factory=list)  # what the customer asks

    def value(self, name: Name) -> str | int | None:
        return self.facts[name].value if name in self.facts else None


@dataclass(frozen=True, slots=True)
class Shop:
    """What the company has and where it drives, as far as a reader needs to know it."""

    items: dict[str, str]  # code and name of everything in the catalog
    towns: dict[str, str]  # ZIP code and town


# Without these four nobody can draw the event and say a price.
NEEDED = (Name.KIND, Name.GUESTS, Name.DATE, Name.PLACE)
