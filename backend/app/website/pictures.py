"""Which picture a page shows: an own one that the owner has uploaded, or the picture of the paper model."""

from dataclasses import dataclass

from app.data.pictures import ITEM_PICTURES
from app.models import Item
from app.services.page_texts import Words

# Width and height of the large file of each folder. The small one is less than half as wide. See scripts/save_pictures.py.
SIZES = {"items": (1200, 962, 480), "ideas": (1920, 1080, 960), "areas": (1920, 1080, 960), "wide": (1920, 746, 960)}
# One typical piece stands for a whole group
TYPICAL = {
    "tents": "tent-40x60", "tables": "table-round-60", "chairs": "chair-chiavari", "linens": "cloth-round-120", "floors": "dance-panel", "lights": "string-50",
    "bar": "bar-counter", "climate": "heater",
}  # fmt: skip


@dataclass(frozen=True, slots=True)
class Picture:
    alt: str
    folder: str = ""
    code: str = ""
    file_id: int | None = None

    @property
    def size(self) -> tuple[int, int, int]:
        return SIZES[self.folder]

    @property
    def share(self) -> str:
        """The picture that other websites show beside a link."""
        if self.file_id:
            return f"/api/files/{self.file_id}"
        return f"/pictures/share/{self.folder}/{self.code}.jpg"


def picture_of_item(item: Item) -> Picture | None:
    """The uploaded one, or the paper model. An item that the owner has added has no model of its own, so it shows its drawing."""
    if item.picture_id:
        return Picture(item.name, file_id=item.picture_id)
    alt = ITEM_PICTURES.get(item.code) if item.paper_model == item.code else None
    return Picture(alt, "items", item.code) if alt else None


def picture_of_page(words: Words, folder: str, code: str, alt: str) -> Picture:
    """Ideas and towns. Their field "picture" holds the number of an uploaded file, or nothing."""
    own = words("picture")
    return Picture(words("name") if "name" in words.texts else alt, file_id=int(own)) if own else Picture(alt, folder, code)


PORTRAIT = Picture(
    "Everything Foldwell owns as paper models, in three rows: three striped tents, a stage, a bar, a buffet, a dance floor with light strings, "
    "tables, stacks of chairs, a sofa, a heater, a fan and the red and white truck. Five members of the crew stand between them.",
    "wide",
    "portrait",
)
