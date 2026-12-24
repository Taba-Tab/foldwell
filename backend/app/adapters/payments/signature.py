"""Signs and checks messages in the format of Stripe: "t=<time>,v1=<HMAC-SHA256 of time.body>".

The simulator signs with the same function, and the same check reads both. So the check is always the real one.
"""

import hashlib
import hmac
import time

TOLERANCE = 300  # seconds


class BadSignature(Exception):
    """The message does not come from the provider, was changed on the way, or is too old."""


def digest_of(body: bytes, secret: str, moment: int) -> str:
    return hmac.new(secret.encode(), f"{moment}.".encode() + body, hashlib.sha256).hexdigest()


def sign(body: bytes, secret: str, moment: int | None = None) -> str:
    moment = int(time.time()) if moment is None else moment
    return f"t={moment},v1={digest_of(body, secret, moment)}"


def check(body: bytes, header: str, secret: str, now: float | None = None) -> None:
    """Works on the untouched body. A provider may send several v1 values while it changes its secret; one of them has to fit."""
    parts = [part.partition("=") for part in header.split(",")]
    times = [value for name, _, value in parts if name.strip() == "t"]
    given = [value.strip() for name, _, value in parts if name.strip() == "v1"]
    if len(times) != 1 or not times[0].isdigit() or not given:
        raise BadSignature("The signature header is not complete.")
    moment = int(times[0])
    expected = digest_of(body, secret, moment)
    if not any(hmac.compare_digest(expected.encode(), value.encode()) for value in given):
        raise BadSignature("The signature does not fit the message.")
    if abs((time.time() if now is None else now) - moment) > TOLERANCE:
        raise BadSignature("The message is too old.")
