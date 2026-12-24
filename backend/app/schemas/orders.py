"""What the browser sends about bookings, orders, trucks, returns and the road."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.domain.planning.rules import Cover, EventKind
from app.schemas.plans import Code, Ground, PlanDocument, Zip


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def words(most: int, least: int = 0) -> Any:
    return StringConstraints(strip_whitespace=True, min_length=least, max_length=most)


Name = Annotated[str, words(120, 2)]
Email = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200, pattern=r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, max_length=40, pattern=r"^[0-9+() .x-]{7,40}$")]
Short = Annotated[str, words(200)]
Long = Annotated[str, words(2000)]
Reason = Annotated[str, words(300, 3)]
Amount = Annotated[Decimal, Field(ge=0, le=1_000_000, max_digits=10, decimal_places=2)]
Count = Annotated[int, Field(ge=0, le=5000)]
Decision = Literal["", "partner", "later"]
SignatureLines = Annotated[list[Annotated[list[Annotated[list[float], Field(min_length=2, max_length=2)]], Field(max_length=2000)]], Field(max_length=60)]


# ---------------------------------------------------------------- booking


class BookIn(Strict):
    """The code of a saved plan, or of a quote that the customer accepts."""

    plan: Code | None = None
    quote: Code | None = None

    @model_validator(mode="after")
    def one_of_them(self) -> BookIn:
        if bool(self.plan) == bool(self.quote):
            raise ValueError("Please send a plan or a quote.")
        return self


class Place(Strict):
    """A few answers for the crew."""

    gate: Short = ""
    steps: Short = ""
    slope: Short = ""
    power: Short = ""
    parking: Short = ""
    note: Annotated[str, words(600)] = ""
    delivery_part: Literal["morning", "afternoon"] = "morning"
    pickup_part: Literal["morning", "afternoon"] = "morning"
    exact_hour: int = Field(default=9, ge=6, le=18)


class DetailsIn(Strict):
    name: Name
    email: Email
    phone: Phone
    address: Annotated[str, words(200, 6)]
    ground: Ground
    company_name: Annotated[str, words(120)] = ""
    title: Annotated[str, words(80)] = ""
    place: Place = Field(default_factory=Place)


class SignIn(Strict):
    name: Name
    signature: SignatureLines = []
    accepted: Literal[True]


class CheckIn(Strict):
    payment: int = Field(ge=1)


class CancelIn(Strict):
    """The amount that the customer has seen. If it is another one by now, they see the new one first."""

    expected_refund: Amount


# ---------------------------------------------------------------- portal


class MessageIn(Strict):
    text: Annotated[str, words(2000, 1)]


class ChangeIn(Strict):
    document: PlanDocument
    note: Annotated[str, words(600)] = ""


class LookIn(Strict):
    document: PlanDocument
    discount: Decimal | None = Field(default=None, ge=0, le=100)


class DamageAnswerIn(Strict):
    agrees: bool
    note: Annotated[str, words(600)] = ""


# ---------------------------------------------------------------- office


class Seen(Strict):
    """The number of the order that was on the screen. Somebody else may have saved in the meantime."""

    revision: int = Field(ge=1)


class PlanChangeIn(Seen):
    document: PlanDocument
    reason: Reason
    discount: Decimal | None = Field(default=None, ge=0, le=100)
    discount_reason: Annotated[str, words(300)] = ""
    change_request: int | None = None


class AnswerIn(Strict):
    accept: bool
    answer: Annotated[str, words(600)] = ""


class QuoteIn(Strict):
    document: PlanDocument
    name: Name
    email: Email
    phone: Annotated[str, words(40)] = ""
    company_name: Annotated[str, words(120)] = ""
    title: Annotated[str, words(80)] = ""
    discount: Decimal = Field(default=Decimal(0), ge=0, le=100)
    discount_reason: Annotated[str, words(300)] = ""
    reply: Annotated[str, words(4000)] = ""
    inquiry: int | None = None


class HoldIn(Strict):
    days: int = Field(ge=1, le=30)
    reason: Reason


class OfficeCancelIn(Seen):
    reason: Reason
    refund: Amount | None = None


class RefundIn(Strict):
    amount: Annotated[Decimal, Field(gt=0, le=1_000_000, max_digits=10, decimal_places=2)]
    reason: Reason


class ContactIn(Seen):
    name: Name
    phone: Phone
    company_name: Annotated[str, words(120)] = ""
    address: Annotated[str, words(200)] = ""
    title: Annotated[str, words(80, 2)]
    place: Place


class NoteIn(Strict):
    text: Annotated[str, words(1000, 1)]


class SolvedIn(Strict):
    """How a problem of the crew was solved, if there is something to say about it."""

    text: Annotated[str, words(1000)] = ""


class MoveStopIn(Strict):
    truck_id: int | None = None
    day: date | None = None
    position: int | None = Field(default=None, ge=0, le=60)


class TripIn(Strict):
    truck_id: int
    day: date
    crew: Annotated[list[int], Field(max_length=10)] | None = None
    start: int | None = Field(default=None, ge=0, le=1439)


class OwnedIn(Strict):
    owned: int = Field(ge=0, le=5000)
    reason: Reason
    decision: Decision = ""


class StockChangeIn(Strict):
    kind: Literal["repair", "partner"]
    quantity: int = Field(ge=1, le=5000)
    first: date
    last: date
    reason: Reason
    decision: Decision = ""


class CountIn(Strict):
    item_id: int
    back: Count
    damaged: Count = 0
    note: Annotated[str, words(300)] = ""


class CountsIn(Strict):
    counts: Annotated[list[CountIn], Field(min_length=1, max_length=200)]


class DamageIn(Strict):
    action: Literal["ask", "charge", "drop"]
    amount: Amount | None = None
    text: Annotated[str, words(300)] = ""
    repair_days: int = Field(default=0, ge=0, le=120)
    decision: Decision = ""


# ---------------------------------------------------------------- crew


class CountedBack(Strict):
    back: Count
    damaged: Count = 0


class ReportIn(Strict):
    """One thing that happened on the road. The phone gives it a number, and this number counts once."""

    key: UUID
    stop_id: int
    kind: Literal["check", "loaded", "leave", "arrive", "work_done", "count", "sign", "nobody", "problem"]
    at: datetime
    revision: int = Field(default=0, ge=0)
    checked: dict[Code, Count] | None = None
    counted: dict[Code, CountedBack] | None = None
    name: Annotated[str, words(120)] = ""
    signature: SignatureLines = []
    problem: Annotated[str, words(40)] = ""
    text: Annotated[str, words(600)] = ""

    @model_validator(mode="after")
    def fits_its_kind(self) -> ReportIn:
        if self.at.tzinfo is None:
            raise ValueError("The time needs its zone.")
        if (self.kind == "check") != (self.checked is not None) or (self.kind == "count") != (self.counted is not None):
            raise ValueError("The numbers do not fit this kind of report.")
        if self.kind == "sign" and len(self.name) < 2:
            raise ValueError("Somebody has to sign with a name.")
        return self

    def data(self) -> dict[str, Any]:
        """Only what belongs to this kind of report."""
        parts: dict[str, dict[str, Any]] = {
            "check": {"items": self.checked},
            "count": {"items": {code: counted.model_dump() for code, counted in (self.counted or {}).items()}},
            "sign": {"name": self.name, "lines": self.signature},
            "nobody": {"text": self.text},
            "problem": {"kind": self.problem or "problem", "text": self.text},
        }
        return parts.get(self.kind, {})


class ReportsIn(Strict):
    reports: Annotated[list[ReportIn], Field(min_length=1, max_length=200)]


# ---------------------------------------------------------------- messages


class WiderAnswers(Strict):
    """The answers of the planner. The number of guests may be larger than the planner can draw."""

    kind: EventKind | None = None
    guests: Annotated[int, Field(ge=1, le=20_000)] | None = None
    event_date: date | None = None
    zip: Zip | None = None
    ground: Ground | None = None
    cover: Cover | None = None


class InquiryIn(Strict):
    """A message from the website. `answers` comes along when somebody was sent here by the planner."""

    name: Name
    email: Email
    phone: Phone | Literal[""] = ""
    subject: Annotated[str, words(120)] = ""
    text: Annotated[str, words(6000, 5)]
    answers: WiderAnswers | None = None


class PasteIn(Strict):
    text: Annotated[str, words(10_000, 5)]


class FactIn(Strict):
    """A corrected value. Nothing means that the message does not say it."""

    value: Annotated[str, words(60)] | int | None = None


class ReplyIn(Strict):
    text: Annotated[str, words(6000, 10)]
    name: Annotated[str, words(120)] = ""
    email: Email | Literal[""] = ""
