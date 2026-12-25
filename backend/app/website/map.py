"""A small map of the service area. The coast is drawn by hand, the towns stand where they really are."""

from collections.abc import Sequence
from math import cos, radians

from markupsafe import Markup, escape

from app.models import Zone
from app.services.page_texts import plain_dollars

# Rounded degrees north and west
TOWNS = {
    "la-jolla": (32.84, 117.265), "encinitas": (33.04, 117.285), "carlsbad": (33.155, 117.335), "escondido": (33.12, 117.085), "ramona": (33.04, 116.865),
    "julian": (33.08, 116.60), "coronado": (32.685, 117.18), "chula-vista": (32.635, 117.065),
}  # fmt: skip
WAREHOUSE = (32.83, 117.155)
COAST = [
    (33.30, 117.47), (33.20, 117.39), (33.15, 117.352), (33.04, 117.302), (32.96, 117.27), (32.895, 117.254), (32.862, 117.26), (32.85, 117.283),
    (32.81, 117.272), (32.76, 117.256), (32.665, 117.243), (32.69, 117.215), (32.672, 117.187), (32.62, 117.142), (32.53, 117.124),
]  # fmt: skip
# The waves leave out the small bays, otherwise they would run into each other.
WAVES = [(33.30, 117.47), (33.15, 117.352), (33.04, 117.302), (32.90, 117.268), (32.85, 117.285), (32.76, 117.262), (32.66, 117.243), (32.53, 117.15)]
# Where a name stands beside its point, so that names, roads and coast keep out of each other's way
LABELS = {
    "la-jolla": (-18, -1, "end"), "coronado": (-62, 36, "end"), "ramona": (-12, -36, "start"), "julian": (0, -36, "middle"),
}  # fmt: skip
NORTH, WEST, SCALE = 33.25, 117.62, 920
WIDTH, HEIGHT = 940, 660


def spot(place: tuple[float, float]) -> tuple[float, float]:
    """Degrees become points on the sheet. One degree to the west is shorter than one to the north."""
    north, west = place
    return round((WEST - west) * SCALE * cos(radians(33)), 1), round((NORTH - north) * SCALE, 1)


def line(places: list[tuple[float, float]]) -> str:
    return " ".join(f"{x},{y}" for x, y in map(spot, places))


def service_map(towns: Sequence[Zone], here: str = "") -> Markup:
    """Roads from the warehouse to every town with the minutes and the delivery price. Decoration beside a list that says the same."""
    home = spot(WAREHOUSE)
    out = [f'<svg class="map" viewBox="0 0 {WIDTH} {HEIGHT}" aria-hidden="true" focusable="false">']
    # The sea is a set of parallel lines beside the coast, as on old maps.
    out += [f'<polyline class="sea sea-{i}" points="{line(WAVES)}" transform="translate({-15 * i} {4 * i})"/>' for i in range(1, 5)]
    out.append(f'<polyline class="coast" points="{line(COAST)}"/>')
    known = [(town, spot(TOWNS[town.code])) for town in towns if town.code in TOWNS]
    for town, (x, y) in known:
        # A road is never straight.
        bend = ((home[0] + x) / 2 + (y - home[1]) * 0.09, (home[1] + y) / 2 - (x - home[0]) * 0.09)
        look = "road is-here" if town.code == here else "road"
        out.append(f'<path class="{look}" data-road="{town.code}" d="M{home[0]} {home[1]}Q{bend[0]:.1f} {bend[1]:.1f} {x} {y}"/>')
    for town, (x, y) in known:
        right, down, anchor = LABELS.get(town.code, (18, -1, "start"))
        look = "town is-here" if town.code == here else "town"
        out.append(
            f'<g class="{look}" data-town="{town.code}"><circle cx="{x}" cy="{y}" r="7"/><text x="{x + right}" y="{y + down}" text-anchor="{anchor}">'
            f'{escape(town.name)}</text><text class="small" x="{x + right}" y="{y + down + 21}" text-anchor="{anchor}">{town.drive_minutes} min, '
            f"{plain_dollars(town.price)}</text></g>"
        )
    out.append(f'<g class="home-base"><path d="M{home[0] - 13} {home[1] + 10}v-14l13 -10l13 10v14z"/>')
    out.append(f'<text x="{home[0] + 24}" y="{home[1] + 6}">Warehouse</text></g></svg>')
    return Markup("".join(out))  # noqa: S704
