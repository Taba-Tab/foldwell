"""Items from a CSV file. Only the owner imports, because a list can change every price."""

from typing import Annotated, Any

from fastapi import APIRouter, File, Query, UploadFile

from app.api.deps import OwnerRead, OwnerWrite, SavingOwner, limited
from app.core.settings import get_settings
from app.schemas.office import ColumnsIn, RunIn
from app.services import imports
from app.services.context import work_in

router = APIRouter(prefix="/imports")


@router.get("")
def lists(ctx: OwnerRead) -> dict[str, Any]:
    """The last lists with what became of them."""
    return {"lists": imports.batches(ctx)}


@router.post("", status_code=201, dependencies=[limited("upload", lambda: get_settings().limit_uploads)])
def upload(browser: SavingOwner, file: Annotated[UploadFile, File()]) -> dict[str, Any]:
    """Reads the file and guesses its columns. The catalog does not change yet."""
    data = file.file.read()
    with work_in(browser.company, browser.actor) as ctx:
        return {"id": imports.upload(ctx, data, file.filename or "").id}


@router.get("/{batch_id}")
def one_list(batch_id: int, ctx: OwnerRead, wrong: bool = False, page: Annotated[int, Query(ge=1, le=1000)] = 1) -> dict[str, Any]:
    """The preview: what every row would do, checked against the catalog of this moment."""
    return imports.detail(ctx, imports.get_batch(ctx, batch_id), wrong, page)


@router.put("/{batch_id}/columns")
def match_columns(batch_id: int, form: ColumnsIn, ctx: OwnerWrite) -> dict[str, Any]:
    batch = imports.get_batch(ctx, batch_id, lock=True)
    imports.match_columns(ctx, batch, form.columns)
    return imports.detail(ctx, batch)


@router.post("/{batch_id}/run")
def run(batch_id: int, form: RunIn, ctx: OwnerWrite) -> dict[str, Any]:
    """Imports all rows without a mistake in one step."""
    batch = imports.get_batch(ctx, batch_id, lock=True)
    imports.run(ctx, batch, form.rows)
    return imports.detail(ctx, batch)


@router.post("/{batch_id}/undo")
def undo(batch_id: int, ctx: OwnerWrite) -> dict[str, Any]:
    """Possible as long as nothing has used the new items."""
    batch = imports.get_batch(ctx, batch_id, lock=True)
    imports.undo(ctx, batch)
    return imports.detail(ctx, batch)
