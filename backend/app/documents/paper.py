"""Draws on US Letter paper: text, tables, the title block and the plan to scale. Knows nothing about orders."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any

from fontTools.ttLib import TTFont as FontFile
from reportlab.lib.colors import Color, HexColor, white
from reportlab.lib.pagesizes import landscape, letter
from reportlab.pdfbase.pdfmetrics import registerFont, stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from app.domain.planning.layout import Yard
from app.domain.planning.pieces import Piece, is_cover, placed
from app.domain.planning.sheet import extent, measures, points, print_scale
from app.domain.planning.symbols import Shape2D, symbol

FONTS = Path(__file__).parent / "fonts"
HEAD, TEXT, BOLD = "FoldwellHead", "FoldwellText", "FoldwellBold"
INK, SOFT, LINE, FAINT = HexColor("#14205c"), HexColor("#4a5488"), HexColor("#b9b4a8"), HexColor("#e4e0d6")
MARGIN, WIDE_MARGIN, FOOT = 48.0, 36.0, 46.0
INCH = 72.0


@lru_cache
def letters() -> frozenset[int]:
    """Registers the fonts once and returns every letter they can print."""
    for name, file in ((HEAD, "head"), (TEXT, "text"), (BOLD, "bold")):
        registerFont(TTFont(name, FONTS / f"{file}.ttf"))
    return frozenset(FontFile(FONTS / "text.ttf").getBestCmap())


def printable(text: str) -> str:
    """Letters of other scripts are not in our fonts. A question mark is more honest than an empty box."""
    known = letters()
    return "".join(sign if ord(sign) in known or sign == "\n" else "?" for sign in text)


def wrap(text: str, font: str, size: float, width: float) -> list[str]:
    """Breaks a text into lines. A single word that is too long is cut."""
    lines: list[str] = []
    for part in printable(text).split("\n"):
        line = ""
        for word in part.split(" "):
            while stringWidth(word, font, size) > width:
                cut = next(i for i in range(len(word) - 1, 0, -1) if stringWidth(word[:i], font, size) <= width)
                if line:
                    lines.append(line)
                    line = ""
                lines.append(word[:cut])
                word = word[cut:]
            longer = f"{line} {word}" if line else word
            if stringWidth(longer, font, size) <= width:
                line = longer
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return lines


def fitting(text: str, font: str, size: float, width: float, smallest: float = 7) -> float:
    """The largest size at which a text fits into one line."""
    text = printable(text)
    while size > smallest and stringWidth(text, font, size) > width:
        size -= 0.5
    return size


class CountedPages(Canvas):  # type: ignore[misc]
    """Writes the foot of every page at the end, because only then the number of pages is known."""

    def __init__(self, target: BytesIO, foot: Callable[[Canvas, int, int], None]) -> None:
        super().__init__(target, pagesize=letter, invariant=1, pageCompression=1)
        self.foot = foot
        self.finished: list[dict[str, Any]] = []

    def showPage(self) -> None:
        self.finished.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        for number, page in enumerate(self.finished, 1):
            self.__dict__.update(page)
            self.foot(self, number, len(self.finished))
            super().showPage()
        super().save()


@dataclass(frozen=True, slots=True)
class Column:
    name: str
    width: float  # part of the whole width
    right: bool = False


Cell = tuple[str, str, float]  # name, value, part of the row


class Paper:
    """A document that grows from top to bottom and starts a new page when the old one is full."""

    def __init__(self, title: str, business: str, note: str) -> None:
        letters()
        self.buffer = BytesIO()
        self.note = note
        self.canvas = CountedPages(self.buffer, self._foot)
        self.canvas.setTitle(title)
        self.canvas.setAuthor(business)
        self.canvas.setCreator(business)
        self.wide = False
        self.y = self.height - MARGIN

    # ---------------------------------------------------------------- pages

    @property
    def width(self) -> float:
        return float(letter[1] if self.wide else letter[0])

    @property
    def height(self) -> float:
        return float(letter[0] if self.wide else letter[1])

    @property
    def left(self) -> float:
        return WIDE_MARGIN if self.wide else MARGIN

    @property
    def inner(self) -> float:
        return self.width - 2 * self.left

    def next_page(self, wide: bool = False) -> None:
        self.canvas.showPage()
        self.wide = wide
        self.canvas.setPageSize(landscape(letter) if wide else letter)
        self.y = self.height - self.left

    def need(self, height: float) -> None:
        if self.y - height < FOOT + 12:
            self.next_page(self.wide)

    def finish(self) -> bytes:
        self.canvas.showPage()
        self.canvas.save()
        return self.buffer.getvalue()

    def _foot(self, canvas: Canvas, number: int, count: int) -> None:
        width = float(canvas._pagesize[0])
        left = WIDE_MARGIN if width > 700 else MARGIN
        canvas.setFillColor(SOFT)
        canvas.setFont(TEXT, 7.5)
        canvas.drawString(left, 24, printable(self.note))
        canvas.drawRightString(width - left, 24, f"Page {number} of {count}")

    # ---------------------------------------------------------------- text

    def put(self, text: str, x: float, y: float, size: float = 9.5, font: str = TEXT, color: Color = INK, align: str = "left") -> None:
        self.canvas.setFillColor(color)
        self.canvas.setFont(font, size)
        draw = {"left": self.canvas.drawString, "right": self.canvas.drawRightString, "middle": self.canvas.drawCentredString}[align]
        draw(x, y, printable(text))

    def say(self, text: str, size: float = 9.5, font: str = TEXT, color: Color = INK, gap: float = 6, width: float = 0, lead: float = 1.42) -> None:
        for line in wrap(text, font, size, width or self.inner):
            self.need(size * lead)
            self.y -= size * lead
            self.put(line, self.left, self.y + size * 0.3, size, font, color)
        self.y -= gap

    def headline(self, text: str, size: float = 15, gap: float = 5, keep: float = 40, beside: str = "") -> None:
        """Never stands alone at the end of a page. A short note may stand beside it."""
        self.need(size + keep)
        self.y -= size
        self.put(text, self.left, self.y, size, HEAD)
        if beside:
            self.put(beside, self.width - self.left, self.y, 8.5, TEXT, SOFT, "right")
        self.y -= gap

    def rule(self, thickness: float = 0.8, gap: float = 8, color: Color = INK) -> None:
        self.canvas.setStrokeColor(color)
        self.canvas.setLineWidth(thickness)
        self.canvas.line(self.left, self.y, self.width - self.left, self.y)
        self.y -= gap

    # ---------------------------------------------------------------- tables

    def table(self, columns: Sequence[Column], rows: Sequence[Sequence[str]], size: float = 9, tick: bool = False, keep: float = 0) -> None:
        """Long texts wrap inside of their column. The names of the columns come again on every page. `tick` draws a box in front of each row.
        `keep` is the height of what follows, so that a sum never stands on the next page with less than three rows above it."""
        edges = [self.left]
        for column in columns:
            edges.append(edges[-1] + column.width * self.inner)

        def names() -> None:
            self.y -= 10
            for column, start, end in zip(columns, edges, edges[1:], strict=False):
                self.put(column.name, end if column.right else start, self.y, 7.8, TEXT, SOFT, "right" if column.right else "left")
            self.y -= 5
            self.rule(0.8, 0)

        self.need(46)
        names()
        written = [
            [wrap(text, TEXT, size, column.width * self.inner - (4 if column.right else 8)) for text, column in zip(row, columns, strict=True)] for row in rows
        ]
        heights = [max(len(cell) for cell in cells) * size * 1.3 + 5.5 for cells in written]
        for number, (cells, height) in enumerate(zip(written, heights, strict=True)):
            is_near_end = keep and number >= len(rows) - 3
            if self.y - (sum(heights[number:]) + keep if is_near_end else height) < FOOT + 12:
                self.next_page(self.wide)
                names()
            for cell, column, start, end in zip(cells, columns, edges, edges[1:], strict=False):
                for i, line in enumerate(cell):
                    y = self.y - 3 - size * (0.95 + 1.3 * i)
                    self.put(line, end if column.right else start, y, size, TEXT, INK, "right" if column.right else "left")
            if tick:
                self.tick_box(self.left + 1, self.y - height + 4)
            self.y -= height
            self.rule(0.35, 0, LINE)
        self.y -= 8

    def title_block(self, rows: Sequence[Sequence[Cell]], x: float, top: float, width: float, row_height: float = 31) -> float:
        """The ruled box of an architect's plan. Returns its lower edge."""
        canvas, y = self.canvas, top
        for cells in rows:
            total, left = sum(cell[2] for cell in cells), x
            for name, value, part in cells:
                w = width * part / total
                canvas.setStrokeColor(INK)
                canvas.setLineWidth(0.9)
                canvas.rect(left, y - row_height, w, row_height)
                self.put(name, left + 6, y - 10, 7, TEXT, SOFT)
                self.put(value, left + 6, y - row_height + 7, fitting(value, BOLD, 11.5, w - 11), BOLD)
                left += w
            y -= row_height
        canvas.setLineWidth(2)
        canvas.rect(x, y, width, top - y)
        return y

    # ---------------------------------------------------------------- the plan

    def plan(self, pieces: Sequence[Piece], yard: Yard | None, box: tuple[float, float, float, float], scale: int | None = None) -> int:
        """The drawing from above, exactly to scale. `box` is left, bottom, width and height in points. Returns the scale."""
        canvas, (x, y, w, h) = self.canvas, box
        scale = scale or print_scale(pieces, yard)
        left, top, right, bottom = extent(pieces, yard)
        unit = INCH / scale
        middle_x, middle_y = x + w / 2, y + h / 2

        def at(px: float, py: float) -> tuple[float, float]:
            return middle_x + (px - (left + right) / 2) * unit, middle_y - (py - (top + bottom) / 2) * unit

        canvas.saveState()
        frame = canvas.beginPath()
        frame.rect(x, y, w, h)
        canvas.clipPath(frame, stroke=0)
        self._grid(at, (x, y, w, h), unit, (left + right) / 2, (top + bottom) / 2)
        if yard:
            (x1, y1), (x2, y2) = at(yard.x - yard.width / 2, yard.y - yard.depth / 2), at(yard.x + yard.width / 2, yard.y + yard.depth / 2)
            canvas.setStrokeColor(INK)
            canvas.setDash(7, 4)
            canvas.setLineWidth(1)
            canvas.rect(x1, y2, x2 - x1, y1 - y2)
        for piece in sorted(pieces, key=is_cover):
            for part in placed(piece):
                for shape in symbol(part.code):
                    self._shape(shape, points(shape, part.x, part.y, part.turn, part.length or 1), at, unit)
        for line in measures(pieces):
            self._measure(line, at)
        canvas.restoreState()
        return scale

    def _grid(self, at: Callable[[float, float], tuple[float, float]], box: tuple[float, float, float, float], unit: float, x: float, y: float) -> None:
        """A fine line every 10 ft."""
        canvas, (left, bottom, width, height) = self.canvas, box
        canvas.setStrokeColor(FAINT)
        canvas.setLineWidth(0.4)
        canvas.setDash()
        for i in range(-60, 61):
            gx, _ = at(round(x / 10) * 10 + i * 10, y)
            _, gy = at(x, round(y / 10) * 10 + i * 10)
            if left <= gx <= left + width:
                canvas.line(gx, bottom, gx, bottom + height)
            if bottom <= gy <= bottom + height:
                canvas.line(left, gy, left + width, gy)

    def _shape(self, shape: Shape2D, corners: list[tuple[float, float]], at: Callable[[float, float], tuple[float, float]], unit: float) -> None:
        canvas, look = self.canvas, shape[1]
        canvas.setStrokeColor(INK)
        canvas.setFillColor(INK if look == "fill" else white)
        canvas.setLineWidth({"main": 0.75, "thin": 0.35, "dash": 0.5}.get(look, 0.4))
        canvas.setDash(*((3, 2) if look == "dash" else ()))
        if shape[0] == "circle":
            cx, cy = at(*corners[0])
            canvas.circle(cx, cy, shape[4] * unit, stroke=1, fill=int(look == "fill"))
            return
        path = canvas.beginPath()
        for i, corner in enumerate(corners):
            (path.lineTo if i else path.moveTo)(*at(*corner))
        if shape[0] == "rect":
            path.close()
        canvas.drawPath(path, stroke=1, fill=int(look == "fill" and shape[0] == "rect"))

    def _measure(self, line: Any, at: Callable[[float, float], tuple[float, float]]) -> None:
        canvas = self.canvas
        (x1, y1), (x2, y2), (tx, ty) = at(line.x1, line.y1), at(line.x2, line.y2), at(line.x, line.y)
        canvas.setStrokeColor(SOFT)
        canvas.setLineWidth(0.5)
        canvas.setDash()
        canvas.line(x1, y1, x2, y2)
        upright = line.x1 == line.x2
        for ex, ey in ((x1, y1), (x2, y2)):
            canvas.line(ex - (3 if upright else 0), ey - (0 if upright else 3), ex + (3 if upright else 0), ey + (0 if upright else 3))
        canvas.saveState()
        canvas.translate(tx, ty)
        if upright:
            canvas.rotate(90)
        w = stringWidth(line.text, BOLD, 7.5) + 4
        canvas.setFillColor(white)
        canvas.rect(-w / 2, -4.2, w, 8.4, stroke=0, fill=1)
        self.put(line.text, 0, -2.7, 7.5, BOLD, INK, "middle")
        canvas.restoreState()

    def scale_bar(self, x: float, y: float, scale: int) -> None:
        """Stays true when somebody prints the page smaller."""
        step = next(step for step in (5, 10, 20, 40, 100) if step / scale * INCH >= 26)
        unit, canvas = INCH / scale * step, self.canvas
        canvas.setStrokeColor(INK)
        canvas.setLineWidth(0.7)
        canvas.setDash()
        for i in range(4):
            canvas.setFillColor(INK if i % 2 == 0 else white)
            canvas.rect(x + i * unit, y, unit, 4.5, stroke=1, fill=1)
        for i in (0, 1, 2, 4):
            self.put(f"{i * step}{' ft' if i == 4 else ''}", x + i * unit, y + 8, 7, TEXT, SOFT, "middle")

    def signature(self, lines: Sequence[Sequence[Sequence[float]]], x: float, y: float, width: float, height: float) -> None:
        """A drawn name. Its points are parts of the field, from 0 to 1."""
        self.canvas.setStrokeColor(INK)
        self.canvas.setLineWidth(1.3)
        self.canvas.setLineCap(1)
        self.canvas.setLineJoin(1)
        for line in lines:
            path = self.canvas.beginPath()
            for i, (px, py) in enumerate(line):
                (path.lineTo if i else path.moveTo)(x + px * width, y + (1 - py) * height)
            self.canvas.drawPath(path, stroke=1, fill=0)

    def tick_box(self, x: float, y: float, size: float = 9) -> None:
        self.canvas.setStrokeColor(INK)
        self.canvas.setLineWidth(0.8)
        self.canvas.setDash()
        self.canvas.rect(x, y, size, size)
