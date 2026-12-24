"""One line per request and per job, with a number that also appears in error messages and on the system page.

Logs contain no names, addresses, emails or link codes. Routes are written as patterns, for example /api/plans/{code}.
"""

import logging
import secrets
from contextvars import ContextVar

from app.core.settings import get_settings

request_number: ContextVar[str] = ContextVar("request_number", default="-")
log = logging.getLogger("foldwell")


def new_number() -> str:
    return secrets.token_hex(4)


class WithNumber(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.number = request_number.get()
        return True


def set_up_logs() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(number)s] %(message)s", "%Y-%m-%dT%H:%M:%S"))
    handler.addFilter(WithNumber())
    log.handlers[:] = [handler]
    log.setLevel(get_settings().log_level)
    log.propagate = False
    # Its access lines contain full addresses with the codes of plans and bookings.
    logging.getLogger("uvicorn.access").disabled = True
