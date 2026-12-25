"""Signatures for people who do not exist. Demo data and the proof page need them, and a visitor of the demo may take one."""

from math import cos, pi, sin
from random import Random

TALL, LOW, WIDE = set("bdfhklt"), set("gjpqyz"), set("mnuw")
# The signature stands on the line of the field, which is three times as wide as high.
LINE, HIGHEST, LOWEST = 0.765, 0.1, 0.95
MOST_LETTERS = 9


def scribble(name: str) -> list[list[list[float]]]:
    """Lines of points from 0 to 1 inside of the field. The same name always gives the same signature."""
    dice = Random(name)  # noqa: S311
    words = name.split() or ["x"]
    # Many people write one letter of the first name, then the last name, and hurry at its end.
    letters = words[0][:1] + words[-1][:MOST_LETTERS] if len(words) > 1 else words[0][:MOST_LETTERS]
    slant, line, x = dice.uniform(0.18, 0.42), [], 0.0
    for number, letter in enumerate(letters.lower()):
        hurry = 1 - 0.5 * number / len(letters)
        if number == 0 or (number == 1 and len(words) > 1):
            wide, high, loop, steps = dice.uniform(0.5, 0.62), dice.uniform(0.9, 1.15), dice.uniform(0.2, 0.3), 24
        elif letter in TALL:
            wide, high, loop, steps = 0.26, dice.uniform(0.62, 0.8) * (0.5 + hurry / 2), 0.09, 14
        elif letter in LOW:
            wide, high, loop, steps = 0.3, -dice.uniform(0.42, 0.6), -0.1, 14
        else:
            wide, high, loop, steps = 0.34 if letter in WIDE else 0.24, dice.uniform(0.2, 0.3) * hurry, 0.035, 10
        for i in range(steps):
            up = high * (1 - cos(2 * pi * i / steps)) / 2
            line.append((x + wide * i / steps + loop * sin(2 * pi * i / steps) + slant * up, up + 0.05 * x))
        x += wide / (0.55 + hurry / 2)
    # The last stroke leaves the word, and some people underline what they have written.
    line += [(x + 0.7 * i / 8, 0.05 * x + 0.1 * sin(pi * i / 8) + 0.06 * i / 8) for i in range(9)]
    lines = [line]
    if dice.random() < 0.55:
        lines.append([(x + 0.4 - (x - 0.2) * i / 12, -0.33 + 0.05 * sin(pi * i / 12) - 0.03 * i / 12) for i in range(13)])
    return _fitted(lines)


def _fitted(lines: list[list[tuple[float, float]]]) -> list[list[list[float]]]:
    across, up = [x for line in lines for x, _ in line], [y for line in lines for _, y in line]
    left, low = min(across), min(0.0, *up)
    size = min(0.78 / (max(across) - left), (LINE - HIGHEST) / max(up) / 3, (LOWEST - LINE) / -low / 3 if low < 0 else 1)
    return [[[round(0.1 + (x - left) * size, 4), round(LINE - y * size * 3, 4)] for x, y in line] for line in lines]
