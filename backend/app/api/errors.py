"""Turns every error into one form: JSON for the API, a friendly page for everything else."""

from decimal import Decimal
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeout
from starlette.exceptions import HTTPException

from app.core.database import Role, open_session
from app.core.errors import AppError, CompanyGone, body
from app.core.logs import log, request_number
from app.models import ErrorNote
from app.website.view import error_page

AWAY = "Our database is taking a short break. Nothing is lost. Please try again in a moment."
BROKEN = "Something went wrong on our side. Please try again."


def wants_json(request: Request) -> bool:
    return request.url.path.startswith("/api/")


def respond(request: Request, status: int, code: str, message: str, fields: dict[str, str] | None = None, **details: object) -> Response:
    number = request_number.get()
    if wants_json(request):
        return JSONResponse(body(code, message, fields, number, **details), status)
    return HTMLResponse(error_page(request, status, message, number), status)


# What Pydantic finds, in the words of this app
MISTAKES = {
    "missing": "This is missing.",
    "extra_forbidden": "The app does not know this field.",
    "string_pattern_mismatch": "This does not look right.",
    "string_too_short": "This is too short.",
    "string_too_long": "This is too long. {max_length} characters at most.",
    "greater_than": "This has to be more than {gt}.",
    "greater_than_equal": "At least {ge}, please.",
    "less_than_equal": "{le} at most, please.",
    "decimal_max_places": "Two digits after the point at most.",
    "int_from_float": "Please enter a whole number.",
    "literal_error": "Please choose one of these.",
    "enum": "Please choose one of these.",
}
KINDS = {"decimal": "Please enter a number.", "int": "Please enter a whole number.", "float": "Please enter a number.", "date": "Please enter a date."}


def field_words(error: dict[str, Any]) -> tuple[str, str]:
    """The place of the mistake and a sentence without technical words."""
    places = [str(part) for part in error["loc"] if part not in ("body", "query", "path")]
    kind = str(error["type"])
    if error.get("input") == "" and kind != "value_error":
        message = "Please fill this in."
    elif kind in MISTAKES:
        limits = {name: f"{limit:,}" if isinstance(limit, int | float | Decimal) else limit for name, limit in error.get("ctx", {}).items()}
        message = MISTAKES[kind].format_map(limits)
    else:
        message = KINDS.get(kind.split("_")[0]) or str(error["msg"]).removeprefix("Value error, ")
    return ".".join(places) or "form", message


def note_error(request: Request, error: Exception) -> None:
    """For the system page. Contains the route as a pattern and the kind of error, never the values."""
    route = getattr(request.scope.get("route"), "path", "-")
    try:
        with open_session(Role.APP) as db, db.begin():
            db.add(ErrorNote(number=request_number.get(), method=request.method, route=route, kind=type(error).__name__))
    except DBAPIError:
        log.warning("The error could not be noted")


def install(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    def known(request: Request, error: AppError) -> Response:
        return respond(request, error.status, error.code, error.message, error.fields, **error.details)

    @app.exception_handler(RequestValidationError)
    def not_valid(request: Request, error: RequestValidationError) -> Response:
        fields = dict(field_words(problem) for problem in reversed(error.errors()))
        first = next(iter(reversed(fields.values())), "")
        return respond(request, 422, "not_valid", f"Something is not right yet. {first}".strip(), fields)

    @app.exception_handler(HTTPException)
    def by_framework(request: Request, error: HTTPException) -> Response:
        message = "There is nothing at this address." if error.status_code == 404 else "This does not work here."
        return respond(request, error.status_code, f"http_{error.status_code}", message)

    @app.exception_handler(CompanyGone)
    def copy_ended(request: Request, error: CompanyGone) -> Response:
        return respond(request, 410, "copy_ended", "Your private copy has ended. Load the page again, and a new one starts with your next change.")

    @app.exception_handler(OperationalError)
    @app.exception_handler(PoolTimeout)
    def database_away(request: Request, error: Exception) -> Response:
        log.error("The database cannot be reached: %s", type(error).__name__)
        return respond(request, 503, "database_away", AWAY)

    @app.exception_handler(Exception)
    def unexpected(request: Request, error: Exception) -> Response:
        log.exception("Unexpected error", exc_info=error)
        note_error(request, error)
        return respond(request, 500, "broken", BROKEN)
