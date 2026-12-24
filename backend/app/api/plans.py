"""Draw, price, save and share plans. Drawing and pricing save nothing."""

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Query, Response

from app.api.deps import PublicRead, PublicWrite, limited
from app.api.files import send_file
from app.core.errors import AppError, not_found
from app.core.settings import get_settings
from app.domain.planning.sheet import svg
from app.models import Plan
from app.schemas.plans import Answers, GuestsIn, PlanDocument, PlanIn, PlanOut
from app.services.catalog import load_catalog
from app.services.context import Context, find_company, work_in
from app.services.documents import plan_pdf
from app.services.plans import company_of_plan, draw_event, look_at, new_guests, plan_by_code, save_plan
from app.services.stock import stock_between

router = APIRouter(prefix="/plans", tags=["Plans"])
drawing = limited("draw", lambda: get_settings().limit_plans * 10)


@router.post("/draw", dependencies=[drawing])
def draw_plan(answers: Answers, ctx: PublicRead, picture: bool = False) -> PlanOut:
    """Four answers become a complete drawing with price, availability and the three versions."""
    document = draw_event(ctx, answers)
    out = look_at(ctx, document, versions=True)
    if picture:
        out.picture = svg(document.drawing(), document.yard(), out.words, load_catalog(ctx).models)
    return out


@router.post("/price", dependencies=[drawing])
def price_plan(document: PlanDocument, ctx: PublicRead, versions: bool = False) -> PlanOut:
    """Price, availability and mistakes of a drawing that somebody has changed."""
    return look_at(ctx, document, versions=versions)


@router.post("/guests", dependencies=[drawing])
def change_guests(wish: GuestsIn, ctx: PublicRead) -> PlanOut:
    """Other answers for an existing drawing. With `keep`, pieces that were placed by hand stay where they are."""
    return look_at(ctx, new_guests(ctx, wish.document, wish.answers, wish.keep), versions=True)


@router.post("/pdf", dependencies=[drawing])
def print_plan(document: PlanDocument, ctx: PublicRead) -> Response:
    """The plan to scale on US Letter paper, with a scale bar. Nothing has to be saved before."""
    plan = look_at(ctx, document, ways=False)
    return send_file(plan_pdf(ctx, document, plan.availability.free), f"{plan.title} for {document.answers.guests}, plan.pdf")


@router.post("", status_code=201, dependencies=[limited("save_plan", lambda: get_settings().limit_saved_plans)])
def create_plan(plan: PlanIn, ctx: PublicWrite) -> PlanOut:
    return shown(ctx, save_plan(ctx, plan.document, plan.name))


@router.get("/{code}")
def open_plan(code: str, ctx: PublicRead) -> PlanOut:
    """A saved plan. It also opens on another device, even when it lives in the private copy of somebody else."""
    own = plan_by_code(ctx, code)
    if own:
        return shown(ctx, own)
    company = find_company(company_of_plan(ctx, code))
    if company is None:
        raise not_found("plan")
    with work_in(company) as other:
        plan = plan_by_code(other, code)
        if plan is None:
            raise not_found("plan")
        return shown(other, plan, is_own=False)


@router.put("/{code}")
def update_plan(code: str, plan: PlanIn, ctx: PublicWrite) -> PlanOut:
    return shown(ctx, save_plan(ctx, plan.document, plan.name, code, plan.version))


def shown(ctx: Context, plan: Plan, is_own: bool = True) -> PlanOut:
    out = look_at(ctx, PlanDocument.model_validate(plan.document), versions=True)
    return out.model_copy(update={"code": plan.code, "name": plan.name, "version": plan.version, "is_own": is_own})


items = APIRouter(tags=["Catalog"])


@items.get("/catalog")
def catalog(ctx: PublicRead) -> dict[str, Any]:
    """All items with sizes and prices, group by group."""
    found = load_catalog(ctx)
    return {
        "groups": [
            {
                "code": group.code, "slug": group.slug, "name": group.name,
                "items": [
                    {
                        "id": item.id, "code": item.code, "slug": item.slug, "name": item.name, "price": item.price, "setup_price": item.setup_price,
                        "setup_included": item.setup_included, "size": item.size_text, "width": item.width_ft, "depth": item.depth_ft,
                        "model": item.paper_model,
                    }
                    for item in found.items.values() if item.group_id == group.id and item.is_active
                ],
            }
            for group in found.groups.values()
        ]
    }  # fmt: skip


@items.get("/availability")
def availability(ctx: PublicRead, item: Annotated[list[str], Query(max_length=50)], first: date, last: date) -> dict[str, dict[str, int]]:
    """How many pieces are free on each day, at most 120 days at once. Never says who has the others."""
    if last < first or (last - first).days > 120:
        raise AppError(422, "wrong_days", "Please ask for at most 120 days.")
    found = load_catalog(ctx)
    known = {code: found.items[code] for code in item if code in found.items}
    stock = stock_between(ctx, [entry.id for entry in known.values()], first, last)
    return {code: {day.isoformat(): max(0, row.free) for (item_id, day), row in stock.items() if item_id == entry.id} for code, entry in known.items()}
