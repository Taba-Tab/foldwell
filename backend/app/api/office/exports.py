"""Lists for a spreadsheet. A POST, because every export is written into the history."""

from fastapi import APIRouter, Response

from app.api.deps import OwnerWrite
from app.services.exports import export

router = APIRouter(prefix="/exports")


@router.post("/{name}", response_class=Response)
def export_list(name: str, ctx: OwnerWrite) -> Response:
    """One of: catalog, orders, payments, customers."""
    data = export(ctx, name)
    return Response(data, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}-{ctx.today}.csv"'})
