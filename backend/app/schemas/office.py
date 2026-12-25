"""What the owner sends about the company itself: items, texts, prices, people and imports."""

from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import Field, field_validator

from app.models import MemberRole
from app.schemas.orders import Amount, Count, Email, Name, Phone, Strict, words
from app.schemas.plans import Code, Zip


def size(most: int) -> Any:
    """A measure or a weight with at most two decimals."""
    return Field(ge=0, le=most, max_digits=8, decimal_places=2)


Address = Annotated[str, words(80)]


class ItemIn(Strict):
    """Everything that the owner can change about an item. The number of pieces and the picture have routes of their own."""

    name: Name
    group: Code
    summary: Annotated[str, words(300)] = ""
    included: Annotated[str, words(300)] = ""
    size_text: Annotated[str, words(60)] = ""
    need_text: Annotated[str, words(300)] = ""
    price: Amount
    setup_included: bool = False
    setup_price: Amount = Decimal(0)
    replace_price: Amount
    width: Annotated[Decimal, size(100), Field(gt=0)]
    depth: Annotated[Decimal, size(100), Field(gt=0)]
    height: Annotated[Decimal, size(40), Field(gt=0)]
    # Without these two, the truck board would say that everything fits.
    weight: Annotated[Decimal, size(10_000), Field(gt=0)]
    volume: Annotated[Decimal, size(2_000), Field(gt=0)]
    setup_minutes: Annotated[Decimal, size(2_000)] = Decimal(0)
    cleaning_days: Annotated[int, Field(ge=0, le=30)] = 1
    guests_per_piece: Annotated[Decimal, size(10_000), Field(gt=0)] | None = None
    substitutes: Annotated[list[Code], Field(max_length=5)] = Field(default_factory=list)
    # The code of one of our own items, or nothing for a plain box. Our own items keep their drawing.
    drawn_like: Annotated[str, words(40)] = ""
    address: Address = ""

    @field_validator("substitutes")
    @classmethod
    def without_doubles(cls, codes: list[str]) -> list[str]:
        return list(dict.fromkeys(codes))


class NewItemIn(ItemIn):
    # Nothing means: made from the name
    code: Annotated[str, words(40)] = ""
    owned: Count = 0


class CustomerIn(Strict):
    name: Name
    company_name: Annotated[str, words(120)] = ""
    email: Email
    phone: Phone | Literal[""] = ""
    kind: Literal["family", "company", "school", "planner"] = "family"
    language: Literal["en", "es"] = "en"
    # Only the office reads this.
    note: Annotated[str, words(1000)] = ""


class GroupIn(Strict):
    name: Annotated[str, words(60, 2)]
    summary: Annotated[str, words(200)] = ""
    address: Address = ""


class ArticleIn(Strict):
    title: Annotated[str, words(120, 5)]
    topic: Annotated[str, words(60, 2)]
    # Paragraphs, lists with "- ", [links](/address), **strong** words, and {numbers} from the settings
    body: Annotated[str, words(6000, 20)]
    # Words that visitors use when they ask. They find the article, and nobody reads them.
    other_words: Annotated[str, words(1000)] = ""
    address: Address = ""

    @field_validator("body")
    @classmethod
    def with_plain_line_ends(cls, text: str) -> str:
        return text.replace("\r\n", "\n")


class TeachIn(Strict):
    """An article gets more words, so that a question finds it from now on."""

    article: int
    other_words: Annotated[str, words(300)] = ""


class PageTextsIn(Strict):
    """The texts of one page. As a draft only the owner sees them, published they are on the website at once."""

    texts: Annotated[dict[Annotated[str, words(60, 1)], Annotated[str, Field(max_length=6000)]], Field(max_length=80)]
    is_public: bool = False


class AddressIn(Strict):
    address: Annotated[str, words(80, 2)]


class ColumnsIn(Strict):
    """For each of our fields the column of the file, counted from 0, or nothing."""

    columns: Annotated[dict[Annotated[str, words(40, 1)], int | None], Field(max_length=60)]


class RunIn(Strict):
    """How many rows the person expects to be imported. If it is another number by now, nothing happens."""

    rows: Annotated[int, Field(ge=0, le=1000)]


class ActiveIn(Strict):
    is_active: bool


class PictureIn(Strict):
    """The number of an uploaded picture, or nothing for the paper model."""

    file_id: int | None = None


class SettingsIn(Strict):
    """Only the fields that somebody has changed, as they were typed. app/services/settings_editor.py reads and checks them."""

    values: Annotated[dict[Annotated[str, words(60)], Annotated[str, words(200)]], Field(max_length=80)]


class SettingsLookIn(SettingsIn):
    example: Annotated[str, words(40)] = "wedding"


class TownIn(Strict):
    name: Annotated[str, words(60, 2)]
    # Without any ZIP code we do not drive there any more.
    zips: Annotated[list[Zip], Field(max_length=60)]
    price: Amount
    minutes: Annotated[int, Field(ge=1, le=600)]

    @field_validator("zips")
    @classmethod
    def without_doubles(cls, codes: list[str]) -> list[str]:
        return list(dict.fromkeys(codes))


class NewTruckIn(Strict):
    name: Annotated[str, words(40, 2)]
    volume: Annotated[int, Field(ge=50, le=10_000)]
    weight: Annotated[int, Field(ge=500, le=100_000)]


class TruckIn(NewTruckIn):
    is_active: bool = True


class NewMemberIn(Strict):
    name: Name
    email: Email
    phone: Phone | Literal[""] = ""
    role: MemberRole


class MemberIn(Strict):
    name: Name
    phone: Phone | Literal[""] = ""
    role: MemberRole
    is_active: bool = True
