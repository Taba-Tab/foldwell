"""The phone of the crew: the own stops of three days, numbered reports, and photos."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, File, Form, Response, UploadFile

from app.api.deps import CrewRead, SavingCrew, limited
from app.api.files import send_file
from app.core.errors import not_found
from app.core.settings import get_settings
from app.schemas.orders import ReportsIn
from app.services.context import work_in
from app.services.crew import Report, day_of, my_stop, save_photo, take_reports
from app.services.load_lists import setup_plan_pdf

router = APIRouter(prefix="/crew", tags=["Crew"])


@router.get("/day")
def day(ctx: CrewRead) -> dict[str, Any]:
    """The own stops of yesterday, today and tomorrow, with load list and setup plan. Never a price."""
    return day_of(ctx, ctx.actor.member_id or 0)


@router.post("/actions")
def actions(wish: ReportsIn, browser: SavingCrew) -> dict[str, Any]:
    """Everything the phone has kept, in order. Each report counts once, however often it is sent."""
    reports = [Report(entry.key, entry.stop_id, entry.kind, entry.at, entry.revision, entry.data()) for entry in wish.reports]
    return {"results": take_reports(browser.company, browser.actor, reports)}


@router.post("/photos", dependencies=[limited("upload", lambda: get_settings().limit_uploads)])
def photo(
    browser: SavingCrew, file: Annotated[UploadFile, File()], key: Annotated[UUID, Form()], stop_id: Annotated[int, Form()],
    purpose: Annotated[str, Form(max_length=20)], caption: Annotated[str, Form(max_length=200)] = "",
) -> dict[str, Any]:  # fmt: skip
    data = file.file.read()
    with work_in(browser.company, browser.actor) as ctx:
        saved = save_photo(ctx, key, stop_id, purpose, data, caption)
        return {"key": str(key), "id": saved.file_id, "outcome": "saved"}


@router.get("/stops/{stop_id}/setup-plan.pdf")
def setup_plan(stop_id: int, ctx: CrewRead) -> Response:
    stop = my_stop(ctx, stop_id)
    if stop is None:
        raise not_found("stop")
    return send_file(*setup_plan_pdf(ctx, stop))
