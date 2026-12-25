"""Items, zones and driving times of a company."""

from collections.abc import Container
from dataclasses import dataclass
from functools import cached_property

from sqlalchemy import func, select

from app.core.errors import AppError
from app.domain.planning.pieces import bill, box_model
from app.domain.prices import PricedItem
from app.models import DrivingTime, Item, ItemGroup, Zone
from app.schemas.plans import PlanDocument
from app.services.context import Context

WAREHOUSE = "warehouse"


@dataclass
class Catalog:
    """All items by their code. Read once per request, because almost every service needs it."""

    items: dict[str, Item]
    groups: dict[int, ItemGroup]

    @cached_property
    def by_id(self) -> dict[int, Item]:
        return {item.id: item for item in self.items.values()}

    @cached_property
    def priced(self) -> dict[str, PricedItem]:
        return {
            code: PricedItem(
                item.id, code, item.name, self.groups[item.group_id].code, item.price, item.setup_price, item.setup_included,
                self.groups[item.group_id].position * 1000 + item.position,
            )
            for code, item in self.items.items()
        }  # fmt: skip

    @cached_property
    def names(self) -> dict[str, str]:
        return {code: item.name for code, item in self.items.items()}

    @cached_property
    def models(self) -> dict[str, str]:
        """How items that the owner has added are drawn. Our own items have a symbol and a paper model under their code."""
        return {
            code: item.paper_model or box_model(float(item.width_ft), float(item.depth_ft), float(item.height_ft))
            for code, item in self.items.items() if item.paper_model != code
        }  # fmt: skip

    def model_of(self, code: str) -> str:
        return self.models.get(code, code)

    def group_of(self, item: Item) -> ItemGroup:
        return self.groups[item.group_id]

    def count(self, document: PlanDocument, agreed: Container[str] = ()) -> dict[str, int]:
        """How many of each item a drawing needs. Every drawing passes here before it gets a price or is saved.

        Refuses what we do not rent any more, except what an order has already agreed. And writes into the drawing how items
        of the owner look, so that portal, phone and documents can draw them without the catalog.
        """
        counts = bill(document.drawing())
        gone = [code for code in counts if code not in self.items or not (self.items[code].is_active or code in agreed)]
        if gone:
            names = ", ".join(self.names.get(code, code) for code in gone)
            raise AppError(422, "unknown_item", f"We do not rent this any more: {names}. Please remove it from the plan.", {"pieces": "Remove it."})
        document.models = {code: self.models[code] for code in counts if code in self.models}
        return counts


def load_catalog(ctx: Context) -> Catalog:
    if "catalog" not in ctx.__dict__:
        groups = {group.id: group for group in ctx.db.scalars(select(ItemGroup).order_by(ItemGroup.position))}
        items = {item.code: item for item in ctx.db.scalars(select(Item).order_by(Item.group_id, Item.position))}
        ctx.__dict__["catalog"] = Catalog(items, groups)
    found: Catalog = ctx.__dict__["catalog"]
    return found


def forget_catalog(ctx: Context) -> None:
    ctx.__dict__.pop("catalog", None)


def zone_for(ctx: Context, zip_code: str) -> Zone | None:
    """The town of a ZIP code. None means that our trucks do not go there."""
    return ctx.db.scalar(select(Zone).where(Zone.zips.contains([zip_code])))


def zones(ctx: Context) -> list[Zone]:
    """The towns we drive to. A town without a ZIP code is only kept for its old orders."""
    return list(ctx.db.scalars(select(Zone).where(func.cardinality(Zone.zips) > 0).order_by(Zone.position, Zone.id)))


def driving_times(ctx: Context) -> dict[tuple[str, str], int]:
    """Estimated minutes between two places, in both directions."""
    table = {(row.start, row.goal): row.minutes for row in ctx.db.scalars(select(DrivingTime))}
    return table | {(goal, start): minutes for (start, goal), minutes in table.items()}
