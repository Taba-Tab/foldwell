"""One error format for the whole API: {"error": {"code", "message", "fields", "number"}}."""

from typing import Any


class AppError(Exception):
    """An error that the visitor can understand and act on."""

    def __init__(self, status: int, code: str, message: str, fields: dict[str, str] | None = None, **details: Any) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.fields = fields or {}
        self.details = details


class CompanyGone(Exception):
    """A demo copy was deleted while a job for it was still waiting. There is nothing left to do."""


def not_found(what: str = "page") -> AppError:
    """Used for everything that does not exist and for everything that belongs to someone else. The answer is the same."""
    return AppError(404, "not_found", f"We can't find this {what}.")


def body(code: str, message: str, fields: dict[str, str] | None = None, number: str = "", **details: Any) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "fields": fields or {}, "number": number, **details}}
