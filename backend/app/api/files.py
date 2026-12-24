"""Sends stored files and freshly printed PDFs. Only to people who may see them."""

from urllib.parse import quote

from fastapi import APIRouter, Response
from fastapi.responses import HTMLResponse

from app.api.deps import CrewRead, OfficeRead, PortalRead, PublicRead
from app.core.errors import not_found
from app.models import StoredFile
from app.services.context import Context
from app.services.crew import may_see_file
from app.services.files import content

router = APIRouter(tags=["Files"])
PRIVATE = "private, max-age=600"


def send_file(data: bytes, name: str, content_type: str = "application/pdf", cache: str = "private, no-store") -> Response:
    """Opens in the browser under its own name. The type is fixed, so nothing can turn into a web page."""
    headers = {"Content-Disposition": f"inline; filename*=UTF-8''{quote(name)}", "Cache-Control": cache, "X-Content-Type-Options": "nosniff"}
    return Response(data, media_type=content_type, headers=headers)


# An email brings its own styles, may load nothing else, and stands in a frame of our own pages only.
LETTER_POLICY = (
    "default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'self'; "
    "sandbox allow-popups allow-top-navigation-by-user-activation"
)


def show_letter(html: str) -> Response:
    return HTMLResponse(html, headers={"Content-Security-Policy": LETTER_POLICY})


def stored(ctx: Context, file_id: int, *audiences: str) -> Response:
    file = ctx.db.get(StoredFile, (ctx.workspace_id, file_id))
    if file is None or file.audience not in audiences:
        raise not_found("file")
    return send_file(content(file), file.name, file.content_type, PRIVATE)


@router.get("/files/{file_id}")
def public_file(file_id: int, ctx: PublicRead) -> Response:
    """Pictures of the website that the owner has uploaded."""
    return stored(ctx, file_id, "public")


@router.get("/portal/files/{file_id}")
def customer_file(file_id: int, ctx: PortalRead) -> Response:
    """A photo or a contract of the own event. The database role of the portal cannot even see other files."""
    return stored(ctx, file_id, "customer")


@router.get("/office/files/{file_id}")
def office_file(file_id: int, ctx: OfficeRead) -> Response:
    return stored(ctx, file_id, "public", "customer", "office")


@router.get("/crew/files/{file_id}")
def crew_file(file_id: int, ctx: CrewRead) -> Response:
    """Photos of own stops. Everything else is not there for the crew."""
    if not may_see_file(ctx, file_id):
        raise not_found("file")
    return stored(ctx, file_id, "customer", "office")
