"""Wishes of a customer on the drawing: what is asked for is there, and nothing stands in the way of anything else."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.data.catalog import ITEMS
from app.domain.planning.check import check
from app.domain.planning.extras import Extra, seating_for, with_extras
from app.domain.planning.layout import Wishes, draw
from app.domain.planning.pieces import Piece, bill, places
from app.domain.planning.rules import Cover, EventKind, Seating, Style

CODES = [item.code for item in ITEMS if not item.code.startswith("tent-")]


def plan(kind: EventKind = EventKind.GARDEN_WEDDING, guests: int = 120, cover: Cover = Cover.TENT, seating: Seating | None = None) -> list[Piece]:
    return list(draw(Wishes(kind, guests, Style.CLASSIC, cover, seating)).pieces)


def added(extra: Extra, pieces: list[Piece] | None = None, guests: int = 120) -> dict[str, int]:
    changed, left_out = with_extras(pieces or plan(), [extra], guests)
    assert left_out == []
    return dict(bill(changed))


def test_other_chairs_take_the_place_of_all_chairs() -> None:
    counts = added(Extra("chair-chiavari"))
    assert counts["chair-chiavari"] >= 114
    assert "chair-resin" not in counts


def test_people_who_bring_their_own_chairs_rent_none() -> None:
    counts = added(Extra("chair-resin", wanted=False))
    assert not [code for code in counts if code.startswith("chair-")]
    assert counts["table-round-60"] == 15


@pytest.mark.parametrize(("extra", "code", "count"), [
    (Extra("heater", 4), "heater", 4), (Extra("bar-counter", 2), "bar-counter", None), (Extra("table-cocktail", 9), "table-cocktail", 9),
    (Extra("sofa", 2), "sofa", None), (Extra("table-long-6", 2), "table-long-6", 2), (Extra("lantern-set", 4), "lantern-set", 4), (Extra("fan"), "fan", 2),
])  # fmt: skip
def test_things_come_in_the_wished_number(extra: Extra, code: str, count: int | None) -> None:
    before = bill(plan()).get(code, 0)
    counts = added(extra)
    assert counts[code] == count if count else counts[code] > before


def test_a_wish_that_is_already_drawn_changes_nothing() -> None:
    pieces = plan()
    assert with_extras(pieces, [Extra("dance-panel"), Extra("string-50"), Extra("table-round-60")], 120) == (pieces, [])


def test_a_stage_and_its_ramp_stand_far_enough_from_the_tent() -> None:
    for kind in EventKind:
        pieces, left_out = with_extras(plan(kind, 150), [Extra("access-ramp"), Extra("stage-deck")], 150)
        assert left_out == []
        assert check(pieces, 150, None) == []


def test_what_does_not_fit_into_the_yard_is_reported_and_not_squeezed_in() -> None:
    drawing = draw(Wishes(EventKind.BACKYARD_BIRTHDAY, 40, yard=(60, 50)))
    pieces, yard = list(drawing.pieces), drawing.yard
    changed, left_out = with_extras(pieces, [Extra("stage-deck"), Extra("sofa", 3), Extra("table-cocktail", 20)], 40, yard)
    assert left_out
    assert len(check(changed, 40, yard)) <= len(check(pieces, 40, yard))


def test_a_wish_for_tables_decides_how_everybody_sits() -> None:
    assert seating_for([Extra("table-long-8")], 80) == Seating.LONG
    assert seating_for([Extra("table-long-8", 10)], 80) == Seating.LONG
    assert seating_for([Extra("table-long-8", 2)], 80) is None  # only two more, for gifts and cake
    assert seating_for([Extra("table-long-8"), Extra("table-round-60")], 80) is None
    assert seating_for([Extra("table-round-60", wanted=False)], 80) is None


@settings(max_examples=60, deadline=None)
@given(
    kind=st.sampled_from(EventKind),
    guests=st.integers(10, 300),
    cover=st.sampled_from(Cover),
    extras=st.lists(st.builds(Extra, st.sampled_from(CODES), st.integers(0, 6), st.booleans()), max_size=5, unique_by=lambda extra: extra.code),
)
def test_no_wish_ever_makes_a_good_plan_worse(kind: EventKind, guests: int, cover: Cover, extras: list[Extra]) -> None:
    pieces = plan(kind, guests, cover, seating_for(extras, guests))
    changed, left_out = with_extras(pieces, extras, guests)
    assert places(changed) >= guests
    assert [problem.message for problem in check(changed, guests, None)] == []
    assert set(left_out) <= {extra.code for extra in extras}
