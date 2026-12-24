"""Trucks, crew and returns: from a booked order to the final invoice, with everything that can go wrong on the road."""

import threading
from collections.abc import Iterator
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
from typing import Any
from uuid import uuid4

import pytest
from PIL import Image
from sqlalchemy import func, select

from app.core.clock import local_day, utc_now
from app.core.errors import AppError
from app.domain.crew import furthest
from app.domain.trucks import Heavy, Load, TruckSize, Visit, load_of, most_load, plan_day, work_of
from app.models import (
    CrewAction,
    Email,
    Item,
    LedgerEntry,
    Member,
    MemberRole,
    OpenPoint,
    OrderState,
    Photo,
    StockDay,
    Stop,
    StopKind,
    StopState,
    StoredFile,
    Trip,
    Truck,
)  # fmt: skip
from app.services.booking import cancel
from app.services.context import Actor, CompanyFacts, work_in
from app.services.crew import Report, day_of, save_photo, take_reports
from app.services.files import content
from app.services.ledger import money_of
from app.services.orders import change_order, lock_order
from app.services.returns import (
    Counted,
    answer_damage,
    ask_customer,
    charge_damage,
    close_order,
    count_everything_back,
    damages_of,
    drop_damage,
    lock_damage,
    save_counts,
    sent_pieces,
)  # fmt: skip
from app.services.trucks import board, fits, put_stop, set_trip
from tests.helpers import booked, document, get_order, saturday

TODAY = local_day(utc_now())
FAR = saturday(TODAY, 40)
CHAIR = "chair-chiavari"


def member(company: CompanyFacts, role: MemberRole, number: int = 0) -> Actor:
    with work_in(company) as ctx:
        row = ctx.db.scalars(select(Member).where(Member.role == role).order_by(Member.id)).all()[number]
        return Actor(row.name, row.id, role)


def stop_of(company: CompanyFacts, code: str, kind: StopKind = StopKind.DELIVERY) -> Stop:
    order = get_order(company, code)
    with work_in(company) as ctx:
        return ctx.db.scalars(select(Stop).where(Stop.order_id == order.id, Stop.kind == kind)).one()


def truck_id(company: CompanyFacts, position: int = 0) -> int:
    with work_in(company) as ctx:
        return list(ctx.db.scalars(select(Truck.id).order_by(Truck.position)))[position]


def on_truck(company: CompanyFacts, code: str, people: list[Actor], truck: int = 0) -> None:
    """Puts both stops on a truck and gives the truck its crew."""
    office, goal = member(company, MemberRole.OFFICE), truck_id(company, truck)
    for kind in StopKind:
        stop = stop_of(company, code, kind)
        with work_in(company, office) as ctx:
            put_stop(ctx, stop.id, goal)
            set_trip(ctx, goal, stop.day, [person.member_id or 0 for person in people], None)


@pytest.fixture
def crew(company: CompanyFacts) -> Actor:
    return member(company, MemberRole.CREW)


@pytest.fixture
def order_code(company: CompanyFacts, crew: Actor) -> str:
    code = booked(company, document(FAR), "road@example.com")
    on_truck(company, code, [crew])
    return code


def report(company: CompanyFacts, stop: Stop, what: str, minutes: int = 0, revision: int = 0, **data: Any) -> Report:
    with work_in(company) as ctx:
        return Report(uuid4(), stop.id, what, ctx.now - timedelta(minutes=60 - minutes), revision, data)


def whole_delivery(company: CompanyFacts, stop: Stop, revision: int = 0) -> list[Report]:
    kinds = ("loaded", "leave", "arrive", "work_done", "sign")
    return [report(company, stop, kind, minutes=i * 5, revision=revision, **({"name": "Maya"} if kind == "sign" else {})) for i, kind in enumerate(kinds)]


def picture(size: tuple[int, int] = (1200, 900)) -> bytes:
    out = BytesIO()
    image = Image.new("RGB", size, "#1a35b8")
    exif = image.getexif()
    exif[0x010E] = "secret place"
    image.save(out, "JPEG", exif=exif)
    return out.getvalue()


# ---------------------------------------------------------------- rules


def test_a_truck_gets_emptier_and_fuller_along_its_way() -> None:
    def visit(number: int, pickup: bool, volume: float) -> Visit:
        return Visit(number, "x", "a", pickup, (480, 720), 0, Load(volume, volume * 5, 1))

    assert most_load([visit(1, False, 600), visit(2, False, 500)]).volume == 1100
    assert most_load([visit(1, False, 600), visit(2, True, 900)]).volume == 900
    assert most_load([visit(1, True, 900), visit(2, False, 600)]).volume == 1500


def test_a_day_warns_about_size_time_and_windows() -> None:
    visits = [
        Visit(1, "First", "north", False, (480, 540), 600, Load(1500, 9000, 10)),
        Visit(2, "Second", "south", False, (480, 600), 600, Load(500, 3000, 10)),
    ]
    plan = plan_day(visits, TruckSize("Crease", 1700, 10_000), 420, 2, lambda start, goal: 40, 20, 600)
    assert [warning.code for warning in plan.warnings] == ["volume", "weight", "late", "long"]
    assert plan.arrivals[0].start == 480 and plan.arrivals[0].leave == 480 + 20 + 300
    alone = plan_day(visits[:1], TruckSize("Crease", 1700, 10_000), 420, 4, lambda start, goal: 40, 20, 600)
    assert alone.warnings == []


def test_the_truck_leaves_when_the_first_window_needs_it() -> None:
    noon = Visit(1, "Noon", "north", False, (720, 1020), 120, Load(500, 3000, 10))
    plan = plan_day([noon], TruckSize("Crease", 1700, 10_000), 420, 2, lambda start, goal: 38, 20, 600)
    assert plan.leaves_at == 680 and plan.arrivals[0].start == 720
    assert plan.work == 38 + 2 + 20 + 60 + 38
    early = Visit(2, "Early", "north", False, (420, 720), 0, Load(500, 3000, 10))
    assert plan_day([early], TruckSize("Crease", 1700, 10_000), 420, 2, lambda start, goal: 38, 20, 600).leaves_at == 420


def test_setup_takes_longer_than_carrying() -> None:
    items = {"chair": Heavy(3, 10, 0.5, False), "tent": Heavy(100, 900, 400, True)}
    counts = {"chair": 100, "tent": 1}
    assert load_of(counts, items) == Load(400, 1900, 101)
    assert work_of(counts, items, True, False) == 450
    assert work_of(counts, items, False, False) == pytest.approx(417.5)
    assert work_of(counts, items, True, True) < work_of(counts, items, True, False)


def test_a_stop_never_goes_back() -> None:
    assert furthest("arrived", "loaded") == "arrived"
    assert furthest("loaded", "done") == "done"
    assert furthest("cancelled", "done") == "cancelled"


# ---------------------------------------------------------------- the board


def test_the_board_shows_waiting_stops_and_trips(company: CompanyFacts, crew: Actor) -> None:
    code = booked(company, document(FAR), "board@example.com")
    stop = stop_of(company, code)
    with work_in(company) as ctx:
        week = board(ctx, stop.day - timedelta(days=2))
    assert stop.id in {card["id"] for card in week["waiting"]}
    on_truck(company, code, [crew])
    with work_in(company) as ctx:
        week = board(ctx, stop.day - timedelta(days=2))
        trip = next(trip for trip in week["trips"] if trip["day"] == stop.day.isoformat())
    assert [card["id"] for card in trip["stops"]] == [stop.id]
    assert trip["crew"][0]["id"] == crew.member_id
    assert trip["volume"] > 0 and trip["work"] > 0


def test_a_stop_stays_on_its_day(company: CompanyFacts, order_code: str) -> None:
    stop = stop_of(company, order_code)
    with work_in(company) as ctx, pytest.raises(AppError, match="agreed for"):
        put_stop(ctx, stop.id, truck_id(company), stop.day + timedelta(days=1))


def test_every_truck_says_what_it_thinks_about_a_stop(company: CompanyFacts) -> None:
    code = booked(company, document(FAR, guests=300), "large@example.com")
    stop = stop_of(company, code)
    with work_in(company) as ctx:
        answers = fits(ctx, ctx.db.get_one(Stop, (ctx.workspace_id, stop.id)))
    assert len(answers) == 3
    assert any("Too" in warning for answer in answers for warning in answer["warnings"])


def test_two_people_move_stops_at_the_same_moment(company: CompanyFacts) -> None:
    stops = [stop_of(company, booked(company, document(FAR, guests=20 + i), f"move{i}@example.com")) for i in range(4)]
    goal, office = truck_id(company), member(company, MemberRole.OFFICE)

    def move(stop: Stop) -> None:
        with work_in(company, office) as ctx:
            put_stop(ctx, stop.id, goal, position=0)

    threads = [threading.Thread(target=move, args=(stop,)) for stop in stops]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
    with work_in(company) as ctx:
        trip = ctx.db.scalars(select(Trip).where(Trip.truck_id == goal, Trip.day == stops[0].day)).one()
        assert sorted(ctx.db.scalars(select(Stop.position).where(Stop.trip_id == trip.id))) == [0, 1, 2, 3]


# ---------------------------------------------------------------- the crew


def test_the_crew_sees_its_day_without_any_price(company: CompanyFacts, crew: Actor) -> None:
    code = booked(company, document(saturday(TODAY, 1)), "today@example.com")
    on_truck(company, code, [crew])
    day = stop_of(company, code).day
    with work_in(company) as ctx:
        shift = (day - ctx.today).days * 86400
    moved = CompanyFacts(company.id, company.kind, company.clock_shift + shift, company.ends_at)
    with work_in(moved, crew) as ctx:
        mine = day_of(ctx, crew.member_id or 0)
    stop = mine["trips"][0]["stops"][0]
    chairs = next(item for item in stop["items"] if item["code"] == CHAIR)
    assert chairs["packs"] == [10] * (chairs["count"] // 10) + ([chairs["count"] % 10] if chairs["count"] % 10 else [])
    assert "price" not in str(mine).lower() and "$" not in str(mine)
    other = member(moved, MemberRole.CREW, 1)
    with work_in(moved, other) as ctx:
        assert day_of(ctx, other.member_id or 0)["trips"] == []


def test_a_delivery_that_is_sent_twice_counts_once(company: CompanyFacts, crew: Actor, order_code: str) -> None:
    """The same line of reports arrives two times, for example because the answer got lost."""
    stop = stop_of(company, order_code)
    line = whole_delivery(company, stop)
    first, second = take_reports(company, crew, line), take_reports(company, crew, line)
    assert [answer["outcome"] for answer in first] == ["saved"] * 5
    assert [answer["outcome"] for answer in second] == ["known"] * 5
    with work_in(company) as ctx:
        assert ctx.db.scalar(select(func.count()).select_from(CrewAction).where(CrewAction.stop_id == stop.id)) == 5
    assert stop_of(company, order_code).state == StopState.DONE
    assert get_order(company, order_code).state == OrderState.DELIVERED


def test_the_same_report_at_the_same_moment_counts_once(company: CompanyFacts, crew: Actor, order_code: str) -> None:
    stop = stop_of(company, order_code)
    line, answers = whole_delivery(company, stop), []
    threads = [threading.Thread(target=lambda: answers.append(take_reports(company, crew, line))) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    outcomes = [answer["outcome"] for one in answers for answer in one]
    assert outcomes.count("saved") == 5 and outcomes.count("known") == 25


def test_reports_in_the_wrong_order_end_in_the_same_state(company: CompanyFacts, crew: Actor, order_code: str) -> None:
    stop = stop_of(company, order_code)
    take_reports(company, crew, reversed(whole_delivery(company, stop)))
    done = stop_of(company, order_code)
    assert (done.state, done.signed_by) == (StopState.DONE, "Maya")
    assert get_order(company, order_code).state == OrderState.DELIVERED


def test_the_newest_counter_wins_whatever_arrives_first(company: CompanyFacts, crew: Actor, order_code: str) -> None:
    stop = stop_of(company, order_code)
    late = report(company, stop, "check", minutes=20, items={CHAIR: 120})
    early = report(company, stop, "check", minutes=10, items={CHAIR: 40, "tent-40x60": 1})
    take_reports(company, crew, [late, early])
    checked = stop_of(company, order_code).checked["check"]
    assert checked[CHAIR]["value"] == 120 and checked["tent-40x60"]["value"] == 1


def test_finished_work_survives_a_change_by_the_office(company: CompanyFacts, crew: Actor, order_code: str) -> None:
    """The phone had no signal while the office changed the plan. The work counts, and somebody is asked to compare."""
    stop = stop_of(company, order_code)
    line = whole_delivery(company, stop, stop.revision)
    with work_in(company, member(company, MemberRole.OFFICE)) as ctx:
        order = lock_order(ctx, stop.order_id)
        change_order(ctx, order, document(FAR, guests=100), "Fewer guests")
    outcomes = [answer["outcome"] for answer in take_reports(company, crew, line)]
    assert outcomes == ["conflict", "saved", "saved", "conflict", "conflict"]
    assert stop_of(company, order_code).state == StopState.DONE
    with work_in(company) as ctx:
        assert ctx.db.scalar(select(func.count()).select_from(OpenPoint).where(OpenPoint.kind == "changed_meanwhile", OpenPoint.stop_id == stop.id)) == 1


def test_work_after_a_cancellation_becomes_an_open_point(company: CompanyFacts, crew: Actor, order_code: str) -> None:
    stop = stop_of(company, order_code)
    with work_in(company) as ctx:
        cancel(ctx, lock_order(ctx, stop.order_id), "Called off")
    answers = take_reports(company, crew, [report(company, stop, "arrive"), report(company, stop, "work_done")])
    assert answers[1]["outcome"] == "conflict"
    assert stop_of(company, order_code).state == StopState.CANCELLED
    assert get_order(company, order_code).state == OrderState.CANCELLED


def test_a_stranger_cannot_report(company: CompanyFacts, order_code: str) -> None:
    stranger = member(company, MemberRole.CREW, 2)
    stop = stop_of(company, order_code)
    answers = take_reports(company, stranger, [report(company, stop, "loaded")])
    assert answers[0]["outcome"] == "refused"
    with work_in(company, stranger) as ctx, pytest.raises(AppError):
        save_photo(ctx, uuid4(), stop.id, "setup", picture())


def test_somebody_who_lost_the_stop_can_still_report(company: CompanyFacts, crew: Actor, order_code: str) -> None:
    stop, other = stop_of(company, order_code), member(company, MemberRole.CREW, 1)
    line = whole_delivery(company, stop, stop.revision)
    with work_in(company) as ctx:
        set_trip(ctx, truck_id(company), stop.day, [other.member_id or 0], None)
        put_stop(ctx, stop.id, truck_id(company, 1))
    assert "refused" not in {answer["outcome"] for answer in take_reports(company, crew, line)}


def test_nobody_at_home_and_a_problem_reach_the_office(company: CompanyFacts, crew: Actor, order_code: str) -> None:
    stop = stop_of(company, order_code)
    line = [report(company, stop, "problem", kind="gate", text="The gate is locked."), report(company, stop, "nobody", text="Rang twice.")]
    take_reports(company, crew, line)
    with work_in(company) as ctx:
        points = {point.kind: point.text for point in ctx.db.scalars(select(OpenPoint).where(OpenPoint.stop_id == stop.id))}
    assert points["gate"] == "The gate is locked."
    assert "Rang twice." in points["nobody"]


def test_the_customer_hears_that_the_truck_is_coming(company: CompanyFacts, crew: Actor, order_code: str) -> None:
    stop = stop_of(company, order_code)
    with work_in(company) as ctx:
        shift = (stop.day - ctx.today).days * 86400
    moved = CompanyFacts(company.id, company.kind, company.clock_shift + shift, company.ends_at)
    take_reports(moved, crew, [report(moved, stop, "leave"), report(moved, stop, "leave")])
    with work_in(company) as ctx:
        assert ctx.db.scalar(select(func.count()).select_from(Email).where(Email.kind == "on_the_way", Email.order_id == stop.order_id)) == 1


# ---------------------------------------------------------------- photos


def test_a_photo_is_painted_again_and_saved_once(company: CompanyFacts, crew: Actor, order_code: str) -> None:
    stop, key = stop_of(company, order_code), uuid4()
    for _ in range(2):
        with work_in(company, crew) as ctx:
            photo_id = save_photo(ctx, key, stop.id, "setup", picture((3000, 2000))).file_id
    with work_in(company) as ctx:
        assert ctx.db.scalar(select(func.count()).select_from(Photo).where(Photo.key == key)) == 1
        file = ctx.db.get_one(StoredFile, (ctx.workspace_id, photo_id))
        assert (file.content_type, file.audience) == ("image/webp", "customer")
        data = content(file)
    with Image.open(BytesIO(data)) as saved:
        assert max(saved.size) == 1600 and not saved.getexif()
    assert b"secret place" not in data


@pytest.mark.parametrize("data", [b"", b"no picture at all", b"<svg onload=alert(1)>", picture()[:200]])
def test_other_files_are_not_accepted_as_a_photo(company: CompanyFacts, crew: Actor, order_code: str, data: bytes) -> None:
    with work_in(company, crew) as ctx, pytest.raises(AppError, match="picture"):
        save_photo(ctx, uuid4(), stop_of(company, order_code).id, "setup", data)


# ---------------------------------------------------------------- returns


@pytest.fixture
def returned(company: CompanyFacts, crew: Actor, order_code: str) -> Iterator[str]:
    take_reports(company, crew, whole_delivery(company, stop_of(company, order_code)))
    take_reports(company, crew, whole_delivery(company, stop_of(company, order_code, StopKind.PICKUP)))
    assert get_order(company, order_code).state == OrderState.PICKED_UP
    yield order_code


def item_id(company: CompanyFacts, code: str) -> int:
    with work_in(company) as ctx:
        return ctx.db.scalars(select(Item.id).where(Item.code == code)).one()


def test_everything_back_closes_the_order_with_one_click(company: CompanyFacts, returned: str) -> None:
    with work_in(company, member(company, MemberRole.OFFICE)) as ctx:
        order = lock_order(ctx, get_order(company, returned).id)
        with pytest.raises(AppError, match="not counted"):
            close_order(ctx, order)
        count_everything_back(ctx, order)
        close_order(ctx, order)
        assert order.state == OrderState.CLOSED
        assert ctx.db.scalar(select(func.count()).select_from(Email).where(Email.kind == "thank_you", Email.order_id == order.id)) == 1


def test_damage_reaches_the_invoice_only_after_the_answer(company: CompanyFacts, returned: str) -> None:
    chair, order_id = item_id(company, CHAIR), get_order(company, returned).id
    office = member(company, MemberRole.OFFICE)
    with work_in(company, office) as ctx:
        order = lock_order(ctx, order_id)
        before = money_of(ctx, order_id).balance
        rows = [Counted(item, number) for item, number in sent_pieces(ctx, order).items() if item != chair]
        save_counts(ctx, order, [*rows, Counted(chair, sent_pieces(ctx, order)[chair] - 2, 3, "broken legs")])
        broken, gone = damages_of(ctx, order_id)
        assert (broken.quantity, gone.quantity) == (3, 2)
        assert gone.amount == Decimal(180) and broken.amount == Decimal("67.50")
        with pytest.raises(AppError, match="decided about"):
            close_order(ctx, order)
        ask_customer(ctx, order, broken, Decimal(60), "Broken legs", 4)
        with pytest.raises(AppError, match="can still answer"):
            charge_damage(ctx, order, broken)
        with pytest.raises(AppError, match="At most"):
            ask_customer(ctx, order, gone, Decimal(500), "Gone", 0)
        ask_customer(ctx, order, gone, gone.amount, "", 0)
        assert money_of(ctx, order_id).balance == before
    with work_in(company) as ctx:
        order = lock_order(ctx, order_id)
        damages = {damage.kind: damage for damage in damages_of(ctx, order_id)}
        answer_damage(ctx, order, lock_damage(ctx, order, damages["damaged"].id), False, "They were wet already.")
        answer_damage(ctx, order, lock_damage(ctx, order, damages["missing"].id), True, "")
    with work_in(company, office) as ctx:
        order = lock_order(ctx, order_id)
        damages = {damage.kind: damage for damage in damages_of(ctx, order_id)}
        drop_damage(ctx, order, damages["damaged"])
        charge_damage(ctx, order, damages["missing"])
        with pytest.raises(AppError):
            charge_damage(ctx, order, damages["missing"])
        close_order(ctx, order)
        assert money_of(ctx, order_id).balance == before + Decimal(180)
        fees = ctx.db.scalars(select(LedgerEntry).where(LedgerEntry.order_id == order_id, LedgerEntry.kind == "fee")).all()
        assert [fee.amount for fee in fees] == [Decimal(180)]


def test_broken_pieces_are_missing_while_they_are_repaired(company: CompanyFacts, returned: str) -> None:
    chair, order_id = item_id(company, CHAIR), get_order(company, returned).id
    with work_in(company) as ctx:
        order, owned = lock_order(ctx, order_id), ctx.db.scalars(select(Item.owned).where(Item.id == chair)).one()
        save_counts(ctx, order, [Counted(chair, sent_pieces(ctx, order)[chair] - 5, 7)])
        broken, gone = damages_of(ctx, order_id)
        drop_damage(ctx, order, broken, repair_days=3)
        drop_damage(ctx, order, gone)
        row = ctx.db.scalar(select(StockDay).where(StockDay.item_id == chair, StockDay.day == ctx.today))
        assert ctx.db.scalars(select(Item.owned).where(Item.id == chair)).one() == owned - 5
        assert row is None or row.repair == 7


def test_the_waiver_pays_for_repairs_but_not_for_lost_pieces(company: CompanyFacts, crew: Actor) -> None:
    code = booked(company, document(FAR, options={"waiver": True}), "waiver@example.com")
    on_truck(company, code, [crew])
    for kind in StopKind:
        take_reports(company, crew, whole_delivery(company, stop_of(company, code, kind)))
    chair, order_id = item_id(company, CHAIR), get_order(company, code).id
    with work_in(company) as ctx:
        order = lock_order(ctx, order_id)
        save_counts(ctx, order, [Counted(chair, sent_pieces(ctx, order)[chair] - 1, 1)])
        broken, gone = damages_of(ctx, order_id)
        assert broken.amount == 0 and gone.amount > 0
        with pytest.raises(AppError, match="waiver"):
            ask_customer(ctx, order, broken, Decimal(5), "", 1)


def test_a_wrong_count_is_refused(company: CompanyFacts, returned: str) -> None:
    chair, order_id = item_id(company, CHAIR), get_order(company, returned).id
    with work_in(company) as ctx:
        order = lock_order(ctx, order_id)
        with pytest.raises(AppError, match="were sent"):
            save_counts(ctx, order, [Counted(chair, 5000)])
        assert damages_of(ctx, order_id) == []
