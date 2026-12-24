"""Does the work of people who are not there. The story of the demo company and the two-minute tour use it.

Everything goes through the same services as the work of real customers, of the office and of the crew.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from math import cos, pi, sin
from pathlib import Path
from random import Random
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import select

from app.core.clock import at_local
from app.models import Order, Photo, Stop, StopKind, StopState, Trip, Truck
from app.services.context import Actor, Context
from app.services.crew import Report, add_photo, take_report
from app.services.trucks import StopFacts, crew_of, stop_facts, trip_plan

PHOTOS = Path(__file__).parent.parent / "data" / "photos"


@dataclass(frozen=True, slots=True)
class Scene:
    """What happens at one stop, beside the usual steps."""

    signer: str
    has_photo: bool = True
    # How many pieces of an item do not come back, and how many come back damaged
    lost: dict[str, tuple[int, int]] = field(default_factory=dict)
    # Kind and words of everything that was wrong
    problems: tuple[tuple[str, str], ...] = ()


class Phone:
    """What the phone of the crew reports at one stop."""

    def __init__(self, ctx: Context, stop: Stop, order: Order, crew: list[Actor], day: date) -> None:
        self.ctx, self.stop, self.order, self.crew, self.day = ctx, stop, order, crew, day

    def tell(self, minute: int, what: str, by: int = 0, **data: Any) -> None:
        """One report, saved at the moment when it happened."""
        moment = at_local(self.day, minute)
        then = Context(self.ctx.db, self.ctx.company, self.crew[by % len(self.crew)], moment)
        then.terms = self.ctx.terms
        take_report(then, Report(self.number(what), self.stop.id, what, moment, self.stop.revision, data))

    def number(self, what: str) -> UUID:
        return uuid5(NAMESPACE_URL, f"foldwell {self.order.number} {self.stop.kind} {what}")

    def load(self, counts: dict[str, int], minute: int) -> None:
        self.tell(minute - 25, "check", by=1, items=counts)
        self.tell(minute, "loaded")

    def work(self, scene: Scene, counts: dict[str, int], start: int, times: tuple[int, int, int]) -> None:
        arrive, leave, drive = times
        is_pickup = self.stop.kind == StopKind.PICKUP
        if not is_pickup:
            self.load(counts, start - 10)
        self.tell(arrive - drive, "leave")
        self.tell(arrive, "arrive")
        if is_pickup:
            lost = {item: scene.lost.get(item, (0, 0)) for item in counts}
            back = {item: {"back": count - lost[item][0], "damaged": lost[item][1]} for item, count in counts.items()}
            self.tell(leave - 14, "count", by=1, items=back)
        self.tell(leave - 9, "work_done")
        for kind, text in scene.problems if not is_pickup else ():
            self.tell(leave - 7, "problem", kind=kind, text=text)
        if scene.has_photo and not is_pickup:
            self.photo(leave - 5)
        self.tell(leave - 3, "sign", name=scene.signer, lines=scribble(scene.signer))

    def photo(self, minute: int) -> None:
        picture = PHOTOS / "setup.webp"
        known = self.ctx.db.scalar(select(Photo.id).where(Photo.stop_id == self.stop.id, Photo.purpose == "setup").limit(1))
        if picture.exists() and known is None:
            then = Context(self.ctx.db, self.ctx.company, self.crew[0], at_local(self.day, minute))
            add_photo(then, self.number("setup"), self.order.id, self.stop.id, "setup", picture.read_bytes(), "Everything stands")


def usual_scene(facts: StopFacts) -> Scene:
    return Scene(facts.customer.name if facts.customer else "The customer")


def drive(ctx: Context, day: date, scene_of: Callable[[StopFacts], Scene] = usual_scene, until: Stop | None = None) -> None:
    """The day of every truck, with the reports that the phones of the crew send. Finished stops stay as they are.

    `until`: only the truck with this stop drives, and it stops working there.
    """
    trips = select(Trip, Truck).join(Truck, Truck.id == Trip.truck_id).where(Trip.day == day).order_by(Trip.id)
    if until:
        trips = trips.where(Trip.id == until.trip_id)
    for trip, truck in ctx.db.execute(trips).all():
        crew = [Actor(member.name, member.id, member.role) for member in crew_of(ctx, [trip.id]).get(trip.id, [])]
        on_it = select(Stop).where(Stop.trip_id == trip.id, Stop.state != StopState.CANCELLED).order_by(Stop.position, Stop.id)
        stops = stop_facts(ctx, ctx.db.scalars(on_it))
        plan = trip_plan(ctx, truck, trip, stops, len(crew))
        for facts, arrival in zip(stops, plan.arrivals, strict=True):
            if crew and facts.stop.state != StopState.DONE:
                phone = Phone(ctx, facts.stop, facts.order, crew, day)
                phone.work(scene_of(facts), facts.counts, plan.leaves_at, (arrival.start, arrival.leave, arrival.drive))
            if until and facts.stop.id == until.id:
                break


def scribble(name: str) -> list[list[list[float]]]:
    """A signature that nobody has ever written. The same name always gives the same lines."""
    dice = Random(name)  # noqa: S311
    loops = 5 + len(name.split()[-1]) % 4
    sizes = [0.3] + [dice.choice((0.07, 0.09, 0.12, 0.24)) for _ in range(loops)]
    line = []
    for i in range(loops * 14 + 1):
        turn, part = divmod(i / 14, 1)
        size = sizes[int(turn)] * (1 - part) + sizes[min(int(turn) + 1, loops)] * part
        along = 0.1 + 0.74 * i / (loops * 14)
        line.append([round(along + 0.035 * sin(2 * pi * part), 4), round(0.62 - size * (1 - cos(2 * pi * part)), 4)])
    end = [[round(0.2 + 0.6 * i / 8, 4), round(0.78 - 0.05 * sin(pi * i / 8), 4)] for i in range(9)]
    return [line, end] if dice.random() < 0.6 else [line]
