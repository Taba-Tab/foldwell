"""What the app needs from a payment provider."""

import json
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any, Protocol

from app.adapters.payments.signature import BadSignature, check

# The version of the Stripe API that this code was written for. The messages of the simulator look the same.
API_VERSION = "2026-12-16.endive"


@dataclass(frozen=True, slots=True)
class PageRequest:
    """One visit to the payment page."""

    # The same key always opens the same page. So a second try after a lost answer cannot create a second payment.
    key: str
    title: str
    amount: Decimal
    email: str
    order_code: str
    # Comes back in every message and tells us where the money belongs
    labels: dict[str, str]
    success_url: str
    cancel_url: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class OpenedPage:
    reference: str
    url: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class Message:
    """A checked message of the provider, reduced to what we use."""

    id: str
    kind: str
    reference: str = ""
    payment_status: str = ""
    intent: str = ""
    amount: Decimal = Decimal(0)
    refund: str = ""
    refund_status: str = ""
    labels: dict[str, str] = field(default_factory=dict)
    body: str = ""


class PaymentProvider(Protocol):
    name: str

    def open_page(self, request: PageRequest) -> OpenedPage: ...

    def read_message(self, body: bytes, signature: str) -> Message:
        """Raises BadSignature when the message cannot be trusted."""
        ...

    def ask(self, reference: str) -> Message | None:
        """The present state of a payment page, as if it had just been reported. None when nothing has happened yet."""
        ...

    def refund(self, intent: str, amount: Decimal, key: str, labels: dict[str, str]) -> str:
        """Asks for money back and returns the id of the refund. The provider reports the result in a message."""
        ...


def dollars_from(cents: Any) -> Decimal:
    return Decimal(int(cents or 0)) / 100


def parse_message(body: bytes) -> Message:
    """Reads the body of a message in the format of Stripe. Unknown kinds are read too, and ignored later."""
    try:
        event = json.loads(body)
        thing = event["data"]["object"]
        kind, event_id = str(event["type"]), str(event["id"])
    except (ValueError, KeyError, TypeError) as error:
        raise BadSignature("The message has an unknown form.") from error
    is_refund = thing.get("object") == "refund"
    return Message(
        id=event_id,
        kind=kind,
        reference="" if is_refund else str(thing.get("id", "")),
        payment_status=str(thing.get("payment_status") or ""),
        intent=str(thing.get("payment_intent") or ""),
        amount=dollars_from(thing.get("amount") if is_refund else thing.get("amount_total")),
        refund=str(thing.get("id", "")) if is_refund else "",
        refund_status=str(thing.get("status") or "") if is_refund else "",
        labels={str(key): str(value) for key, value in (thing.get("metadata") or {}).items()},
        body=body.decode(),
    )


def checked_message(body: bytes, signature: str, secret: str) -> Message:
    check(body, signature, secret)
    return parse_message(body)
