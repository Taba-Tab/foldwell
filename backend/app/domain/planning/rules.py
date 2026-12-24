"""All numbers of the drawing in one place. The owner can change them in the settings.

Where they come from is written in docs/planning-rules.md.
"""

from dataclasses import dataclass
from enum import StrEnum


class EventKind(StrEnum):
    GARDEN_WEDDING = "garden-wedding"
    COMPANY_PICNIC = "company-picnic"
    BACKYARD_BIRTHDAY = "backyard-birthday"
    SCHOOL_FESTIVAL = "school-festival"
    CONFERENCE_LUNCH = "conference-lunch"
    EVENING_GALA = "evening-gala"


class Style(StrEnum):
    SIMPLE = "simple"
    CLASSIC = "classic"
    FULL = "full"


class Cover(StrEnum):
    TENT = "tent"
    SKY = "sky"
    HALL = "hall"


class Seating(StrEnum):
    ROUND = "round"
    LONG = "long"
    ROWS = "rows"
    STANDING = "standing"


FEWEST_GUESTS, MOST_GUESTS = 10, 300

KIND_NAMES = {
    EventKind.GARDEN_WEDDING: "Garden wedding",
    EventKind.COMPANY_PICNIC: "Company picnic",
    EventKind.BACKYARD_BIRTHDAY: "Backyard birthday",
    EventKind.SCHOOL_FESTIVAL: "School festival",
    EventKind.CONFERENCE_LUNCH: "Conference lunch",
    EventKind.EVENING_GALA: "Evening gala",
}

# Width and length in feet, smallest first
TENTS: dict[str, tuple[int, int]] = {
    "20x20": (20, 20),
    "20x30": (20, 30),
    "20x40": (20, 40),
    "30x30": (30, 30),
    "30x45": (30, 45),
    "40x40": (40, 40),
    "30x60": (30, 60),
    "40x60": (40, 60),
    "40x80": (40, 80),
}


@dataclass(frozen=True, slots=True)
class Rules:
    seats_per_table: int = 8
    round_spacing: float = 12  # between the centers of round tables, comfortable
    round_spacing_min: float = 10  # never closer than this
    round_edge: float = 5  # from the center of a round table to the edge of the tent
    long_spacing: float = 10  # between the middle lines of long tables
    long_spacing_min: float = 8
    long_edge: float = 5
    tables_in_a_row: int = 4  # then a way of `way` feet
    way: float = 4  # main ways
    row_pitch: float = 3  # from one row of chairs to the next
    seat_pitch: float = 2  # from one chair to the next in a row
    seats_beside_aisle: int = 7
    aisle: float = 5
    standing_sqft: float = 8  # per person, for rows of chairs and for standing parties
    dance_sqft_simple: float = 2  # per guest
    dance_sqft_classic: float = 3
    dance_sqft_full: float = 4
    tent_ring: float = 5  # free ground around a tent for ropes and stakes
    tent_gap: float = 12  # between two tents, the fire break used in San Diego
    heater_gap: float = 10  # between a heater and anything made of fabric
    generator_gap: float = 20  # between a generator and a tent
    wheelchair_percent: float = 5  # of the seats, always at least one

    def dance_sqft(self, style: Style) -> float:
        return {Style.SIMPLE: self.dance_sqft_simple, Style.CLASSIC: self.dance_sqft_classic, Style.FULL: self.dance_sqft_full}[style]


DEFAULT_RULES = Rules()
