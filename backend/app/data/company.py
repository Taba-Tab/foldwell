"""Everything a company needs before its first order: items, towns, prices, team and trucks.

The demo company, the tests and a real company start with the same rows.
"""

from dataclasses import fields
from decimal import Decimal
from itertools import combinations

from app.data.catalog import ALWAYS_SET_UP, GROUPS, ITEMS
from app.data.guide import ARTICLES
from app.data.places import PLACES, driving_minutes
from app.data.website import IDEAS
from app.domain.prices import PriceRules
from app.models import DrivingTime, EventIdea, GuideArticle, Item, ItemGroup, Member, MemberRole, PriceRule, Truck, Zone
from app.services.company_settings import PRICE_FACTS
from app.services.context import Context

OWNER = ("Ingrid Solano", MemberRole.OWNER, "ingrid", "(619) 555-0143")
TEAM = [
    OWNER,
    ("Tomás Beltrán", MemberRole.OFFICE, "tomas", "(619) 555-0144"),
    ("Priya Raman", MemberRole.OFFICE, "priya", "(619) 555-0145"),
    ("Dele Okoro", MemberRole.CREW, "dele", "(619) 555-0146"),
    ("Kai Nakamura", MemberRole.CREW, "kai", "(619) 555-0147"),
    ("Marisol Vega", MemberRole.CREW, "marisol", "(619) 555-0148"),
    ("Jonah Whitfield", MemberRole.CREW, "jonah", "(619) 555-0149"),
]
TRUCKS = [("Crease", 1700, 10000), ("Pleat", 1400, 9000), ("Gusset", 800, 4000)]


def write_basics(ctx: Context) -> None:
    write_items(ctx)
    write_places(ctx)
    write_prices(ctx)
    write_ideas(ctx)
    write_guide(ctx)
    ctx.db.add_all(
        Truck(workspace_id=ctx.workspace_id, name=name, volume_cuft=volume, weight_lb=weight, position=i) for i, (name, volume, weight) in enumerate(TRUCKS)
    )
    ctx.db.flush()


def write_team(ctx: Context) -> None:
    ctx.db.add_all(Member(workspace_id=ctx.workspace_id, name=name, role=role, email=f"{short}@example.com", phone=phone) for name, role, short, phone in TEAM)
    ctx.db.flush()


def write_items(ctx: Context) -> None:
    groups = {}
    for position, fact in enumerate(GROUPS):
        group = ItemGroup(workspace_id=ctx.workspace_id, code=fact.code, slug=fact.slug, name=fact.name, summary=fact.summary, position=position)
        ctx.db.add(group)
        groups[fact.code] = group
    ctx.db.flush()
    for position, item in enumerate(ITEMS):
        always = item.group in ALWAYS_SET_UP
        ctx.db.add(
            Item(
                workspace_id=ctx.workspace_id, group_id=groups[item.group].id, code=item.code, slug=item.slug, name=item.name, summary=item.summary,
                included=item.included, size_text=item.size, width_ft=Decimal(str(item.box[0])), depth_ft=Decimal(str(item.box[1])),
                height_ft=Decimal(str(item.box[2])), weight_lb=Decimal(str(item.weight)), volume_cuft=Decimal(str(item.volume)), price=Decimal(item.price),
                setup_included=always, setup_price=Decimal(item.setup), setup_minutes=Decimal(str(item.minutes)), cleaning_days=item.cleaning, owned=item.owned,
                replace_price=Decimal(item.replace),
                guests_per_piece=Decimal(str(item.guests)) if item.guests else None, need_text=item.need, substitutes=list(item.instead),
                paper_model=item.code, position=position,
            )
        )  # fmt: skip
    ctx.db.flush()


def write_places(ctx: Context) -> None:
    ctx.db.add_all(
        Zone(
            workspace_id=ctx.workspace_id, code=place.slug, slug=place.slug, name=place.name, zips=place.zips, price=Decimal(place.price),
            drive_minutes=place.minutes, plan=place.content["plan"], position=position,
        )
        for position, place in enumerate(PLACES)
    )  # fmt: skip
    codes = ["warehouse", *(place.slug for place in PLACES)]
    ctx.db.add_all(
        DrivingTime(workspace_id=ctx.workspace_id, start=start, goal=goal, minutes=driving_minutes(start, goal)) for start, goal in combinations(codes, 2)
    )
    ctx.db.flush()


def write_ideas(ctx: Context) -> None:
    ctx.db.add_all(
        EventIdea(workspace_id=ctx.workspace_id, code=idea.code, slug=idea.slug, answers=idea.answers, position=position) for position, idea in enumerate(IDEAS)
    )
    ctx.db.flush()


def write_guide(ctx: Context) -> None:
    ctx.db.add_all(
        GuideArticle(
            workspace_id=ctx.workspace_id, slug=article.slug, topic=article.topic, title=article.title, body=article.body.strip(), words=article.words, position=position,
            updated_at=ctx.now,
        )
        for position, article in enumerate(ARTICLES)
    )  # fmt: skip
    ctx.db.flush()


def write_prices(ctx: Context) -> None:
    normal = PriceRules()
    for position, field in enumerate(fields(PriceRules)):
        fact = PRICE_FACTS[field.name]
        ctx.db.add(
            PriceRule(
                workspace_id=ctx.workspace_id,
                code=field.name,
                label=fact.label,
                unit=fact.unit,
                help=fact.help,
                value=getattr(normal, field.name),
                position=position,
            )
        )
    ctx.db.flush()
