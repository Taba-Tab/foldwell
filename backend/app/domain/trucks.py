"""A day of one truck: what it carries, how long it takes, and what will not work.

Driving times are estimates from a small table. So the board warns early, and a person decides.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from app.core.clock import clock_text

# Bringing a piece to its place without setting it up, and taking it down again, as a part of the setup time
CARRY, TAKE_DOWN = 0.35, 0.6
# When the next window is so far away, the crew goes home in between. This time is not work.
LONGEST_WAIT = 90


@dataclass(frozen=True, slots=True)
class Heavy:
    """What the truck needs to know about an item."""

    volume: float
    weight: float
    minutes: float
    always_set_up: bool


@dataclass(frozen=True, slots=True)
class Load:
    volume: float = 0
    weight: float = 0
    pieces: int = 0

    def __add__(self, other: Load) -> Load:
        return Load(self.volume + other.volume, self.weight + other.weight, self.pieces + other.pieces)

    def __sub__(self, other: Load) -> Load:
        return Load(self.volume - other.volume, self.weight - other.weight, self.pieces - other.pieces)


def load_of(counts: Mapping[str, int], items: Mapping[str, Heavy]) -> Load:
    return Load(
        sum(items[code].volume * count for code, count in counts.items()),
        sum(items[code].weight * count for code, count in counts.items()),
        sum(counts.values()),
    )


def work_of(counts: Mapping[str, int], items: Mapping[str, Heavy], furniture: bool, pickup: bool) -> float:
    """Minutes for one person. Tables and chairs are only set up when the customer has booked it."""
    total = 0.0
    for code, count in counts.items():
        item = items[code]
        part = 1.0 if item.always_set_up or furniture else CARRY
        total += item.minutes * count * (min(part, TAKE_DOWN) if pickup else part)
    return total


@dataclass(frozen=True, slots=True)
class Visit:
    id: int
    title: str
    place: str
    is_pickup: bool
    window: tuple[int, int]
    work: float  # minutes for one person
    load: Load


@dataclass(frozen=True, slots=True)
class Arrival:
    id: int
    drive: int
    arrive: int
    start: int
    leave: int
    is_late: bool


@dataclass(frozen=True, slots=True)
class Warning:
    code: str
    text: str
    stop_id: int | None = None


@dataclass(slots=True)
class DayPlan:
    arrivals: list[Arrival] = field(default_factory=list)
    leaves_at: int = 0
    work: int = 0
    ends_at: int = 0
    most: Load = field(default_factory=Load)
    warnings: list[Warning] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class TruckSize:
    name: str
    volume: float
    weight: float


def most_load(visits: Sequence[Visit]) -> Load:
    """The truck leaves with all deliveries, gets emptier at each one and fuller at each pickup. The fullest moment counts."""
    now = sum((visit.load for visit in visits if not visit.is_pickup), Load())
    volume, weight, pieces = now.volume, now.weight, now.pieces
    for visit in visits:
        now = now + visit.load if visit.is_pickup else now - visit.load
        volume, weight, pieces = max(volume, now.volume), max(weight, now.weight), max(pieces, now.pieces)
    return Load(volume, weight, pieces)


def plan_day(
    visits: Sequence[Visit],
    truck: TruckSize,
    leaves_at: int,
    crew: int,
    drive: Callable[[str, str], int],
    minutes_per_stop: int,
    longest_day: int,
    home: str = "warehouse",
) -> DayPlan:
    """Drives the day once on paper. The truck does not leave before it has to: the first customer opens the gate at a fixed time."""
    if visits:
        leaves_at = max(leaves_at, (visits[0].window[0] - drive(home, visits[0].place)) // 5 * 5)
    plan, clock, place = DayPlan(most=most_load(visits), leaves_at=leaves_at), leaves_at, home
    for visit in visits:
        way = drive(place, visit.place)
        arrive = clock + way
        start = max(arrive, visit.window[0])
        waited = start - arrive
        if waited > LONGEST_WAIT:
            # Home and out again later: the way is driven twice more.
            plan.work += drive(place, home) + drive(home, visit.place)
        else:
            plan.work += way + waited
        minutes = minutes_per_stop + round(visit.work / max(1, crew))
        late = arrive > visit.window[1]
        plan.arrivals.append(Arrival(visit.id, way, arrive, start, start + minutes, late))
        if late:
            text = f"{visit.title}: there at about {clock_text(arrive)}, but the window ends at {clock_text(visit.window[1])}."
            plan.warnings.append(Warning("late", text, visit.id))
        plan.work += minutes
        clock, place = start + minutes, visit.place
    if visits:
        way = drive(place, home)
        plan.work, plan.ends_at = plan.work + way, clock + way
    plan.warnings = [*size_warnings(plan.most, truck), *plan.warnings]
    if plan.work > longest_day:
        text = f"About {hours(plan.work)} of work. The limit is {hours(longest_day)}. Move a stop, or send more people."
        plan.warnings.append(Warning("long", text))
    return plan


def size_warnings(load: Load, truck: TruckSize) -> list[Warning]:
    found = []
    if load.volume > truck.volume:
        found.append(Warning("volume", f"Too full: {load.volume:,.0f} of {truck.volume:,.0f} cu ft in {truck.name}."))
    if load.weight > truck.weight:
        found.append(Warning("weight", f"Too heavy: {load.weight:,.0f} of {truck.weight:,.0f} lb in {truck.name}."))
    return found


def hours(minutes: float) -> str:
    whole, rest = divmod(round(minutes), 60)
    return f"{whole} h {rest} min" if rest else f"{whole} h"
