"""The drawing rules, tried with every number of guests."""

from dataclasses import replace
from datetime import date

import pytest

from app.data.catalog import ITEMS
from app.domain.planning.adjust import keep_and_fit
from app.domain.planning.check import check, with_fixes
from app.domain.planning.layout import NoTent, Wishes, draw, guests_per_tent, wheelchair_places
from app.domain.planning.pieces import SEATED, Piece, bill, body, parts, places
from app.domain.planning.rules import DEFAULT_RULES, FEWEST_GUESTS, MOST_GUESTS, Cover, EventKind, Seating, Style
from app.domain.planning.shapes import bounds
from app.domain.planning.sheet import svg
from app.domain.planning.words import describe
from app.schemas.plans import Answers, PlanDocument

ALL_GUESTS = range(FEWEST_GUESTS, MOST_GUESTS + 1)
OWNED = {item.code: item.owned for item in ITEMS}


def assert_good(wishes: Wishes) -> None:
    drawing = draw(wishes)
    said = f"{wishes}"
    assert places(drawing.pieces) >= wishes.guests, f"somebody has no place: {said}"
    problems = check(drawing.pieces, wishes.guests, drawing.yard)
    assert problems == [], f"{said}: {[problem.message for problem in problems]}"
    counts = bill(drawing.pieces)
    assert set(counts) <= set(OWNED), f"drawn, but not in the catalog: {set(counts) - set(OWNED)}"
    too_many = {code: count for code, count in counts.items() if count > OWNED[code]}
    assert not too_many, f"{said} needs more than the company owns: {too_many}"


@pytest.mark.parametrize("style", Style)
@pytest.mark.parametrize("kind", EventKind)
def test_everybody_has_a_place_and_nothing_overlaps_for_every_number_of_guests(kind: EventKind, style: Style) -> None:
    for guests in ALL_GUESTS:
        assert_good(Wishes(kind, guests, style))


@pytest.mark.parametrize("cover", [Cover.SKY, Cover.HALL])
@pytest.mark.parametrize("kind", EventKind)
def test_plans_without_a_tent_are_just_as_good(kind: EventKind, cover: Cover) -> None:
    for guests in range(FEWEST_GUESTS, MOST_GUESTS + 1, 3):
        wishes = Wishes(kind, guests, Style.CLASSIC, cover)
        assert_good(wishes)
        assert not any(piece.kind == "tent" for piece in draw(wishes).pieces)


@pytest.mark.parametrize("seating", Seating)
@pytest.mark.parametrize("kind", EventKind)
def test_every_kind_of_event_works_with_every_seating(kind: EventKind, seating: Seating) -> None:
    for guests in range(FEWEST_GUESTS, MOST_GUESTS + 1, 7):
        assert_good(Wishes(kind, guests, Style.CLASSIC, Cover.TENT, seating))


def test_the_same_answers_give_the_same_plan() -> None:
    for guests in (10, 80, 121, 300):
        wishes = Wishes(EventKind.GARDEN_WEDDING, guests)
        assert draw(wishes) == draw(wishes)


@pytest.mark.parametrize(("size", "guests"), [("20x20", 32), ("40x40", 128), ("40x60", 192), ("40x80", 256)])
def test_10_ft_between_tables_gives_the_numbers_of_the_public_price_list(size: str, guests: int) -> None:
    assert guests_per_tent(size, 10) == guests


def test_12_ft_between_tables_seats_120_guests_in_a_tent_of_40_by_60_ft() -> None:
    assert guests_per_tent("40x60", 12) == 120
    pieces = draw(Wishes(EventKind.GARDEN_WEDDING, 120)).pieces
    assert [piece.size for piece in pieces if piece.kind == "tent"] == ["40x60"]
    assert sum(piece.kind == "round-table" for piece in pieces) == 15


def test_at_least_five_percent_of_the_seats_are_wheelchair_places() -> None:
    for guests in ALL_GUESTS:
        pieces = draw(Wishes(EventKind.GARDEN_WEDDING, guests)).pieces
        assert sum(piece.open for piece in pieces if piece.kind in SEATED) >= max(1, guests * 0.05)
        assert wheelchair_places(guests, DEFAULT_RULES) >= guests * 0.05


def test_most_pieces_stay_where_they_are_when_guests_are_added() -> None:
    """The model must not jump when 80 guests become 120."""
    for before, after in ((80, 88), (96, 112), (100, 120)):
        old = {piece.id: (piece.x, piece.y) for piece in draw(Wishes(EventKind.GARDEN_WEDDING, before)).pieces}
        new = {piece.id: (piece.x, piece.y) for piece in draw(Wishes(EventKind.GARDEN_WEDDING, after)).pieces}
        assert len(old.keys() & new.keys()) >= 0.8 * len(old)


def test_the_plan_fits_into_the_yard_or_says_clearly_that_it_does_not() -> None:
    wide = draw(Wishes(EventKind.GARDEN_WEDDING, 120, yard=(140, 110)))
    assert wide.yard and check(wide.pieces, 120, wide.yard) == []
    small = draw(Wishes(EventKind.GARDEN_WEDDING, 120, yard=(50, 50)))
    codes = {problem.code for problem in check(small.pieces, 120, small.yard)}
    assert "yard" in codes


def test_only_the_given_tents_are_used() -> None:
    wishes = Wishes(EventKind.GARDEN_WEDDING, 120)
    sizes = [piece.size for piece in draw(wishes, tents={"40x40": 2, "20x40": 1}).pieces if piece.kind == "tent"]
    assert sizes == ["40x40", "40x40"]
    with pytest.raises(NoTent):
        draw(wishes, tents={"20x20": 2})


# ---------------------------------------------------------------- mistakes made by hand


def test_a_table_on_another_table_is_an_error_with_a_better_place() -> None:
    pieces = draw(Wishes(EventKind.GARDEN_WEDDING, 120)).pieces
    a, b = [piece for piece in pieces if piece.kind == "round-table"][:2]
    crowded = [replace(piece, x=b.x + 1, y=b.y) if piece is a else piece for piece in pieces]
    problems = check(crowded, 120)
    assert "overlap" in {problem.code for problem in problems}
    fixed = with_fixes(problems, crowded, None)
    place = next(problem.fix for problem in fixed if problem.code == "overlap")
    assert place is not None


def test_a_way_that_is_too_narrow_says_how_wide_it_is() -> None:
    pieces = draw(Wishes(EventKind.GARDEN_WEDDING, 120)).pieces
    bar = next(piece for piece in pieces if piece.kind == "bar")
    floor = next(piece for piece in pieces if piece.kind == "dance-floor")
    back = bounds(body(bar.at(0, 0, 0)))[1]
    # Two feet stay free between the dance floor and the bar.
    near = [bar.at(floor.x, floor.y + floor.rows * 2 + 2 - back, 0) if piece is bar else piece for piece in pieces]
    messages = [problem.message for problem in check(near, 120) if problem.code == "narrow_way"]
    assert any("only 2 ft wide" in message for message in messages), messages


def test_a_heater_near_a_tent_is_refused() -> None:
    pieces = draw(Wishes(EventKind.GARDEN_WEDDING, 60)).pieces
    tent = next(piece for piece in pieces if piece.kind == "tent")
    heater = Piece("heater-9", "single", tent.x, tent.y, size="heater")
    assert "heater" in {problem.code for problem in check([*pieces, heater], 60)}


def test_missing_places_are_noticed() -> None:
    pieces = [piece for piece in draw(Wishes(EventKind.GARDEN_WEDDING, 80)).pieces if piece.id != "table-1-1-1"]
    assert "seats" in {problem.code for problem in check(pieces, 80)}


@pytest.mark.parametrize("guests", [40, 64, 90, 120, 180])
def test_keeping_my_layout_adds_only_what_is_missing(guests: int) -> None:
    wishes = Wishes(EventKind.GARDEN_WEDDING, 80)
    pieces = draw(wishes).pieces
    by_hand = [replace(piece, x=piece.x + 1) if piece.kind == "bar" else piece for piece in pieces]
    changed = keep_and_fit(by_hand, replace(wishes, guests=guests), None)
    assert places(changed) == guests
    assert [problem for problem in check(changed, guests) if problem.level == "error"] == []
    bar = next(piece for piece in changed if piece.kind == "bar")
    assert bar.x == next(piece for piece in by_hand if piece.kind == "bar").x


# ---------------------------------------------------------------- one source


def test_the_list_of_items_comes_from_the_parts_of_the_drawing() -> None:
    pieces = draw(Wishes(EventKind.GARDEN_WEDDING, 120)).pieces
    counts = bill(pieces)
    assert counts["tent-40x60"] == 1 and counts["table-round-60"] == 15 and counts["chair-chiavari"] == 120
    chairs = [part for piece in pieces for part in parts(piece) if part.code == "chair-chiavari"]
    at_tables = [part for piece in pieces if piece.kind == "round-table" for part in parts(piece) if part.code == "chair-chiavari"]
    # Six places are for wheelchairs. Their chairs come along on the spare stack.
    assert len(chairs) == 120 and len(at_tables) == 114 and sum(piece.open for piece in pieces) == 6


def test_the_drawing_has_a_text_version() -> None:
    text = describe(draw(Wishes(EventKind.GARDEN_WEDDING, 120)).pieces)
    assert "40 by 60 ft" in text and "15 round tables" in text and "120 chairs" in text


def test_the_drawing_is_valid_svg() -> None:
    from xml.etree import ElementTree

    drawing = draw(Wishes(EventKind.EVENING_GALA, 160, Style.FULL, yard=(200, 160)))
    root = ElementTree.fromstring(svg(drawing.pieces, drawing.yard, "Plan"))
    assert root.tag.endswith("svg")


def test_a_stored_plan_is_read_back_exactly() -> None:
    answers = Answers(event_date=date(2027, 6, 12), guests=120)
    drawing = draw(answers.wishes())
    document = PlanDocument.of(answers, drawing.pieces, drawing.yard)
    again = PlanDocument.model_validate(document.stored())
    assert again == document and again.drawing() == drawing.pieces


def test_two_wheelchairs_never_share_a_round_table() -> None:
    """Side by side they do not fit at a table of 60 inches."""
    for guests in range(10, 301, 7):
        for style in Style:
            pieces = draw(Wishes(EventKind.GARDEN_WEDDING, guests, style)).pieces
            tables = [piece for piece in pieces if piece.kind == "round-table"]
            assert all(table.open <= 1 for table in tables), (guests, style)
            assert sum(table.open for table in tables) >= wheelchair_places(guests, DEFAULT_RULES), (guests, style)


def test_a_wheelchair_place_that_is_added_later_has_a_free_way_too() -> None:
    before = draw(Wishes(EventKind.GARDEN_WEDDING, 80)).pieces
    after = keep_and_fit(before, Wishes(EventKind.GARDEN_WEDDING, 120), None)
    assert sum(piece.open for piece in after if piece.kind in SEATED) >= 6
    assert "wheelchair_way" not in {problem.code for problem in check(after, 120)}
