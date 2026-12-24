"""The usual orders of the demo company: about four per week in the past, and fewer the further away the event is.

They are thrown with dice that always fall the same way. The special orders in story.py are written by hand.
"""

from datetime import date, timedelta
from random import Random
from typing import Any

from app.core.clock import first_saturday
from app.data.people import ANA, COMPANY, COUPLES, FAMILY, FIRST_NAMES, PEOPLE, PLANNER, SCHOOL, Person
from app.data.story import (
    AGES,
    AROUND_TODAY,
    CANCEL_REASONS,
    DISCOUNTS,
    FULL_SATURDAY,
    FURTHER_AWAY,
    NAMES,
    QUOTES,
    TALKS,
    Case,
    Turn,
    full_saturday,
)

# Usual orders stay away from the days around today. These days are written by hand.
QUIET = range(-10, 10)
WEEKS_BACK, WEEKS_AHEAD = 13, 26


def event_day(case: Case, today: date) -> date:
    first = today + timedelta(days=case.day)
    return first if case.on is None else first + timedelta(days=(case.on - first.weekday()) % 7)


def all_cases(today: date, dice: Random) -> list[Case]:
    # The Saturday of the first page stays free for the plan that is shown there. The ones beside it are full.
    late = (first_saturday(today) - today).days
    beside = [
        *full_saturday("before", late - 7, ("Sofia Andrade", "Denise Kowalczyk", "Marcus Ellery", "Renata Fuentes"), 12),
        *full_saturday("after", late + 7, ("Lucas Brandt", "Vikram Desai", "Winston Achebe", "Ruth Ann Kessler"), 6),
    ]
    written = [*AROUND_TODAY, *FURTHER_AWAY, *FULL_SATURDAY, *QUOTES, *beside]
    full = [late - 7, late, late + 7, event_offset(FULL_SATURDAY[0], today)]
    return [*written, *usual_cases(today, dice, {day + i for day in full for i in range(-3, 4)})]


def event_offset(case: Case, today: date) -> int:
    return (event_day(case, today) - today).days


KINDS = {
    FAMILY: ["garden-wedding", "backyard-birthday", "backyard-birthday", "garden-wedding", "backyard-birthday", "evening-gala"],
    COMPANY: ["company-picnic", "conference-lunch", "company-picnic", "conference-lunch", "evening-gala"],
    SCHOOL: ["school-festival", "school-festival", "conference-lunch", "evening-gala"],
    PLANNER: ["garden-wedding", "garden-wedding", "evening-gala"],
}
GUESTS = {
    "garden-wedding": (56, 150), "backyard-birthday": (18, 70), "company-picnic": (50, 180), "conference-lunch": (30, 100), "school-festival": (90, 240),
    "evening-gala": (60, 140),
}  # fmt: skip
WEEKDAYS = {
    "garden-wedding": (5, 5, 5, 4, 6), "backyard-birthday": (5, 6, 5, 6, 3), "company-picnic": (4, 3, 5), "conference-lunch": (1, 2, 3),
    "school-festival": (4, 5), "evening-gala": (4, 5, 5),
}  # fmt: skip


def usual_cases(today: date, dice: Random, keep_free: set[int]) -> list[Case]:
    """About four orders per week in the past, and fewer the further away the event is."""
    cases: list[Case] = []
    people = [person for person in PEOPLE if person != ANA]
    dice.shuffle(people)
    monday = -today.weekday()
    for week in range(-WEEKS_BACK, WEEKS_AHEAD):
        for _ in range(4 if week < 0 else 3 if week < 11 else 1):
            person = people[len(cases) % len(people)]
            kind = dice.choice(KINDS[person.kind])
            day = monday + 7 * week + dice.choice(WEEKDAYS[kind])
            case = usual_case(dice, person, kind, day, len(cases))
            if day not in QUIET and day not in keep_free:
                cases.append(case)
    return cases


def usual_case(dice: Random, person: Person, kind: str, day: int, number: int) -> Case:
    fewest, most = GUESTS[kind]
    guests = min(most, max(fewest, round(dice.triangular(fewest, most))))
    booked = dice.randint(16, 110) - day if day < 0 else min(dice.randint(3, 75), 205 - day)
    by_office = person.kind != FAMILY and dice.random() < 0.7
    options = {
        "set_up_furniture": dice.random() < 0.45, "exact_window": dice.random() < 0.1, "waiver": dice.random() < 0.3,
        "late_pickup": kind in ("garden-wedding", "evening-gala") and dice.random() < 0.12,
    }  # fmt: skip
    answers: dict[str, Any] = {"style": dice.choice(("simple", "classic", "classic", "classic", "full")), "options": options}
    if dice.random() < 0.2:
        answers["cover"] = dice.choice(("sky", "sky", "hall"))
    turns: list[Turn] = []
    ends = dice.random()
    if ends < 0.06 and day > -40:
        turns.append(Turn(dice.randint(2 - booked, max(3 - booked, min(-2, day - 15))), "cancel", dice.choice(CANCEL_REASONS)))
    elif ends < 0.45:
        asked = dice.randint(1, max(1, booked - 3))
        question, answer = TALKS[number % len(TALKS)]
        if asked > 2 and -asked < day - 2:
            turns += [Turn(-asked, "message", question), Turn(-asked, "answer", answer)]
    place = {"delivery_part": dice.choice(("morning", "morning", "afternoon")), "pickup_part": dice.choice(("morning", "morning", "afternoon"))}
    discount = dice.choice(DISCOUNTS) if by_office and dice.random() < 0.45 else (0, "")
    title = usual_title(dice, person, kind, number)
    return Case("usual", person, kind, guests, day, booked, title, answers=answers, place=place, by_office=by_office, discount=discount, turns=tuple(turns))


def usual_title(dice: Random, person: Person, kind: str, number: int) -> str:
    if kind == "garden-wedding":
        return f"Wedding of {COUPLES[number % len(COUPLES)]}"
    if kind == "backyard-birthday":
        return f"{FIRST_NAMES[number % len(FIRST_NAMES)]} turns {dice.choice(AGES)}"
    if person.kind == FAMILY:
        return f"Golden wedding of the {person.title} family"
    return dice.choice(NAMES[kind]).format(person.title)
