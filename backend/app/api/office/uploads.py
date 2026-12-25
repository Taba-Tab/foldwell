"""Pictures for items, event ideas and towns."""

from typing import Annotated, Any

from fastapi import APIRouter, File, UploadFile

from app.api.deps import SavingOwner, limited
from app.core.settings import get_settings
from app.services.context import work_in
from app.services.files import store
from app.services.pictures import clean_picture

router = APIRouter()


@router.post("/uploads", status_code=201, dependencies=[limited("upload", lambda: get_settings().limit_uploads)])
def upload(browser: SavingOwner, file: Annotated[UploadFile, File()]) -> dict[str, Any]:
    """The picture is painted again, so nothing hidden comes along. It is public, because it is made for the website."""
    data = clean_picture(file.file.read())
    with work_in(browser.company, browser.actor) as ctx:
        row = store(ctx, data, "picture.webp", "image/webp", "public")
        return {"id": row.id, "url": f"/api/files/{row.id}"}
