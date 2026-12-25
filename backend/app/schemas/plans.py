"""The checked document of a drawing, and what the browser sends and gets."""

from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from app.domain.planning.layout import Wishes, Yard
from app.domain.planning.pieces import Piece, dress
from app.domain.planning.rules import FEWEST_GUESTS, KIND_NAMES, MOST_GUESTS, TENTS, Cover, EventKind, Seating, Style

Zip = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\d{5}$")]
Code = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{1,40}$")]
OptionalCode = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{0,40}$")]


class Ground(StrEnum):
    GRASS = "grass"
    GRAVEL = "gravel"
    ASPHALT = "asphalt"
    CONCRETE = "concrete"


HARD_GROUND = {Ground.ASPHALT, Ground.CONCRETE}


class Options(BaseModel):
    """Everything that costs extra and is not a piece on the plan."""

    model_config = ConfigDict(extra="forbid")
    set_up_furniture: bool = False
    exact_window: bool = False
    late_pickup: bool = False
    waiver: bool = False


class YardSize(BaseModel):
    model_config = ConfigDict(extra="forbid")
    width: float = Field(ge=10, le=1000)
    depth: float = Field(ge=10, le=1000)


class Answers(BaseModel):
    """What the visitor said. The same answers always give the same drawing."""

    model_config = ConfigDict(extra="forbid")
    kind: EventKind = EventKind.GARDEN_WEDDING
    guests: int = Field(default=120, ge=FEWEST_GUESTS, le=MOST_GUESTS)
    event_date: date
    zip: Zip = "92024"
    style: Style = Style.CLASSIC
    cover: Cover = Cover.TENT
    seating: Seating | None = None
    yard: YardSize | None = None
    ground: Ground = Ground.GRASS
    delivery_day: date | None = None
    pickup_day: date | None = None
    options: Options = Field(default_factory=Options)

    @model_validator(mode="after")
    def days_in_order(self) -> Answers:
        if self.delivery_day and self.delivery_day > self.event_date:
            raise ValueError("The delivery has to come before the event.")
        if self.pickup_day and self.pickup_day < self.event_date:
            raise ValueError("The pickup has to come after the event.")
        if self.delivery_day and self.pickup_day and (self.pickup_day - self.delivery_day).days > 30:
            raise ValueError("Please write to us for rentals of more than a month.")
        return self

    def wishes(self) -> Wishes:
        yard = (self.yard.width, self.yard.depth) if self.yard else None
        return Wishes(self.kind, self.guests, self.style, self.cover, self.seating, yard)

    @property
    def title(self) -> str:
        return KIND_NAMES[self.kind]


Feet = Annotated[float, Field(ge=-2000, le=2000)]
Model = Annotated[str, StringConstraints(pattern=r"^([a-z0-9-]{1,40}|box:\d{1,3}(\.\d{1,2})?(x\d{1,3}(\.\d{1,2})?){2})$")]


class PieceModel(BaseModel):
    """One piece as it is stored and sent. Fields with their normal value are left out."""

    model_config = ConfigDict(extra="forbid")
    id: Code
    kind: Literal[
        "tent", "round-table", "long-table", "cocktail-table", "chair-block", "dance-floor", "stage", "bar", "buffet", "dj", "lounge", "light-frame",
        "chair-stack", "single",
    ]  # fmt: skip
    x: Feet
    y: Feet
    turn: int = Field(default=0, ge=0, lt=360)
    size: OptionalCode = ""
    seats: int = Field(default=0, ge=0, le=400)
    open: int = Field(default=0, ge=0, le=40)
    chair: OptionalCode = ""
    cloth: OptionalCode = ""
    cols: int = Field(default=0, ge=0, le=60)
    rows: int = Field(default=0, ge=0, le=120)
    walls: int = Field(default=0, ge=0, le=16)
    lanterns: int = Field(default=0, ge=0, le=8)
    uplights: int = Field(default=0, ge=0, le=24)

    @model_validator(mode="after")
    def sizes_make_sense(self) -> PieceModel:
        if self.kind == "tent" and self.size not in TENTS:
            raise ValueError("This tent size does not exist.")
        if self.kind == "single" and not self.size:
            raise ValueError("A single piece needs an item.")
        if self.kind in ("round-table", "long-table") and not 1 <= self.seats <= 10:
            raise ValueError("A table has 1 to 10 places.")
        if self.kind == "long-table" and self.seats > 8:
            raise ValueError("A long table has at most 8 places.")
        if self.kind == "chair-block" and not (self.cols and self.rows and self.seats <= self.cols * self.rows):
            raise ValueError("These rows are too short for the chairs.")
        if self.kind in ("dance-floor", "stage", "light-frame") and not (self.cols and self.rows):
            raise ValueError("Length and width are missing.")
        if self.kind in ("dance-floor", "stage") and self.cols * self.rows > 240:
            raise ValueError("This floor is too large.")
        if self.kind in ("bar", "buffet") and not 1 <= self.cols <= 8:
            raise ValueError("A counter has 1 to 8 parts.")
        if self.open > self.seats and self.kind != "stage":
            raise ValueError("There are more wheelchair places than places.")
        return self

    def piece(self) -> Piece:
        return Piece(**self.model_dump())

    @classmethod
    def of(cls, piece: Piece) -> PieceModel:
        return cls(**{name: getattr(piece, name) for name in cls.model_fields})


class PlanDocument(BaseModel):
    """Answers and pieces of one drawing. This is the one source for price, stock, contract, load list and setup plan."""

    model_config = ConfigDict(extra="forbid")
    answers: Answers
    pieces: list[PieceModel] = Field(max_length=400)
    yard_x: Feet = 0
    yard_y: Feet = 0
    # True as soon as somebody has moved, added or removed a piece by hand
    touched: bool = False
    # How items that the owner has added are drawn: like another item, or as a box. Only the server decides this.
    models: dict[Code, Model] = Field(default_factory=dict, max_length=100)

    @field_validator("pieces")
    @classmethod
    def ids_are_unique(cls, pieces: list[PieceModel]) -> list[PieceModel]:
        if len({piece.id for piece in pieces}) != len(pieces):
            raise ValueError("Two pieces have the same id.")
        return pieces

    def drawing(self) -> list[Piece]:
        """The pieces with the codes of the items, for counting."""
        return [piece.piece() for piece in self.pieces]

    def on_paper(self) -> list[Piece]:
        """The pieces as they look, for drawing and measuring."""
        return [dress(piece, self.models) for piece in self.drawing()]

    def yard(self) -> Yard | None:
        size = self.answers.yard
        return Yard(size.width, size.depth, self.yard_x, self.yard_y) if size else None

    @classmethod
    def of(cls, answers: Answers, pieces: list[Piece], yard: Yard | None, touched: bool = False) -> PlanDocument:
        middle = (yard.x, yard.y) if yard else (0, 0)
        return cls(answers=answers, pieces=[PieceModel.of(piece) for piece in pieces], yard_x=middle[0], yard_y=middle[1], touched=touched)

    def stored(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude_defaults=True) | {"answers": self.answers.model_dump(mode="json")}


class LineOut(BaseModel):
    kind: str
    code: str
    name: str
    quantity: int
    unit_price: Decimal
    amount: Decimal
    rule: str = ""


class PriceOut(BaseModel):
    lines: list[LineOut]
    before_tax: Decimal
    tax: Decimal
    total: Decimal
    deposit: Decimal
    # Everything is due at once when the event is close
    pay_all_now: bool
    delivery_known: bool
    zone: str = ""


class ShortageOut(BaseModel):
    code: str
    name: str
    wanted: int
    free: int
    day: date


class WayOut(BaseModel):
    """One of up to three ways out when something is not free. Its drawing is ready and completely free."""

    kind: Literal["size", "item", "day", "style", "without"]
    text: str
    button: str
    total: Decimal
    document: dict[str, Any]


class AvailabilityOut(BaseModel):
    free: bool
    message: str
    shortages: list[ShortageOut] = []
    ways: list[WayOut] = []


class ProblemOut(BaseModel):
    code: str
    level: str
    message: str
    pieces: list[str]
    fix: tuple[float, float] | None = None


class VersionOut(BaseModel):
    """One of the three versions of the same event."""

    style: Style
    words: str
    tent: str
    total: Decimal
    # For the small drawing beside the price
    pieces: list[dict[str, Any]]


class PlanOut(BaseModel):
    # The plan from above as SVG, only when somebody asks for it
    picture: str = ""
    """Everything the title block and the planner show for one drawing."""

    document: dict[str, Any]
    title: str
    words: str
    tent: str
    size: str
    # Of the printed plan on US Letter paper
    scale: str
    price: PriceOut
    availability: AvailabilityOut
    delivery_day: date
    pickup_day: date
    # Why this day cannot be booked online, for example because it is tomorrow
    day_problem: str = ""
    problems: list[ProblemOut] = []
    versions: list[VersionOut] = []
    counts: dict[str, int] = {}
    code: str = ""
    name: str = ""
    version: int = 0
    # False when the plan lives in the copy of somebody else. Then it can be looked at, and copied into a plan of one's own.
    is_own: bool = True


class PlanIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document: PlanDocument
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = ""
    version: int = 0


class GuestsIn(BaseModel):
    """A new number of guests for a drawing that somebody has arranged by hand."""

    model_config = ConfigDict(extra="forbid")
    document: PlanDocument
    answers: Answers
    keep: bool = True
