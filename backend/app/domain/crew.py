"""What the crew does at a stop, in which order, and how pieces are packed for the truck."""

from collections.abc import Mapping

STEPS = ("planned", "loaded", "on_the_way", "arrived", "work_done", "done")
# What a phone reports, and the step a stop has reached with it. The other kinds do not change the step.
STEP_OF = {"loaded": "loaded", "leave": "on_the_way", "arrive": "arrived", "work_done": "work_done", "sign": "done", "nobody": "done"}
KINDS = (*STEP_OF, "check", "count", "problem")
WORDS = {
    "planned": "Planned", "loaded": "Loaded", "on_the_way": "On the way", "arrived": "Arrived", "work_done": "Set up", "done": "Done",
    "cancelled": "Cancelled",
}  # fmt: skip


def furthest(now: str, reported: str) -> str:
    """A stop never goes back. So it does not matter in which order the reports of a phone arrive."""
    if now == "cancelled":
        return now
    return max(now, reported, key=STEPS.index)


def step_words(state: str, is_pickup: bool) -> str:
    if is_pickup and state in ("loaded", "work_done"):
        return {"loaded": "Ready to leave", "work_done": "Counted"}[state]
    return WORDS[state]


# How many pieces lie or stand together, and what such a pack is called
PACKS: Mapping[str, tuple[int, str]] = {
    "chair-resin": (10, "stack"), "chair-chiavari": (10, "stack"), "chair-folding": (10, "stack"), "stool-bar": (5, "stack"),
    "table-round-60": (5, "cart"), "table-round-48": (6, "cart"), "table-long-8": (6, "cart"), "table-long-6": (6, "cart"), "table-cocktail": (4, "cart"),
    "cloth-round-120": (10, "bag"), "cloth-long-8": (10, "bag"), "cloth-cocktail": (10, "bag"), "runner": (20, "bag"), "napkin-set": (10, "box"),
    "dance-panel": (12, "cart"), "side-wall": (4, "bag"), "string-50": (4, "crate"), "lantern-set": (2, "box"), "uplight": (8, "case"),
    "power-box": (4, "crate"), "light-post": (4, "bundle"), "chafing-dish": (6, "crate"), "drink-tub": (4, "stack"), "umbrella": (4, "bundle"),
}  # fmt: skip
SINGLE = (1, "piece")


def packs_of(code: str, count: int) -> list[int]:
    """120 chairs are twelve packs of 10. The last pack holds the rest."""
    size, _ = PACKS.get(code, SINGLE)
    full, rest = divmod(count, size)
    return [size] * full + ([rest] if rest else [])


def pack_words(code: str, count: int) -> str:
    size, name = PACKS.get(code, SINGLE)
    if size == 1:
        return "" if count == 1 else f"{count} single pieces"
    full, rest = divmod(count, size)
    if not full:
        return f"{rest} {'on' if name == 'cart' else 'in'} one {name}"
    words = f"{full} {name}{'' if full == 1 else 'es' if name.endswith('x') else 's'} of {size}"
    return f"{words} and {rest} more" if rest else words
