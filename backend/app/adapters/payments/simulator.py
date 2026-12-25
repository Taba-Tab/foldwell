"""A payment provider inside the project. No money moves.

It behaves like Stripe as far as our app can see it: a payment page with a state, signed messages that can arrive twice,
late or in the wrong order, and refunds that are confirmed later. It keeps its own small table and never reads ours.
"""

import json
import secrets
from datetime import timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.payments.base import API_VERSION, Message, OpenedPage, PageRequest, checked_message, parse_message
from app.adapters.payments.signature import sign
from app.core.clock import utc_now
from app.core.database import Role, open_session
from app.core.security import keyed_hash
from app.core.settings import get_settings
from app.jobs.queue import enqueue
from app.models import SimulatorPage


class Button(StrEnum):
    """What a visitor can do on the test payment page."""

    PAY = "pay"
    DECLINE = "decline"
    PAY_AND_CLOSE = "pay-and-close"
    SEND_TWICE = "send-twice"
    SEND_LATE = "send-late"
    WRONG_ORDER = "wrong-order"


LATE = timedelta(seconds=20)


def secret() -> str:
    """The secret that signs messages. It is derived from the key of the app, so there is nothing to set up."""
    return "whsec_" + keyed_hash("payment simulator")


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(12)}"


def event_body(kind: str, thing: dict[str, Any], event_id: str = "") -> bytes:
    event = {
        "id": event_id or new_id("evt_test"),
        "object": "event",
        "api_version": API_VERSION,
        "created": int(utc_now().timestamp()),
        "livemode": False,
        "type": kind,
        "data": {"object": thing},
    }
    return json.dumps(event, separators=(",", ":")).encode()


def page_object(page: SimulatorPage) -> dict[str, Any]:
    return {
        "id": page.reference,
        "object": "checkout.session",
        "amount_total": page.amount_cents,
        "currency": "usd",
        "client_reference_id": page.details["order_code"],
        "metadata": page.details["labels"],
        "payment_intent": page.intent if page.payment_status == "paid" else None,
        "payment_status": page.payment_status,
        "status": page.status,
        "livemode": False,
    }


class Simulator:
    name = "simulator"

    def open_page(self, request: PageRequest) -> OpenedPage:
        with open_session(Role.APP) as db, db.begin():
            page = db.scalar(select(SimulatorPage).where(SimulatorPage.request_key == request.key))
            if page is None:
                page = SimulatorPage(
                    reference=new_id("cs_test"),
                    request_key=request.key,
                    title=request.title,
                    amount_cents=int(request.amount * 100),
                    intent=new_id("pi_test"),
                    details={"order_code": request.order_code, "labels": request.labels},
                    success_url=request.success_url,
                    cancel_url=request.cancel_url,
                    created_at=utc_now(),
                    expires_at=request.expires_at,
                )
                db.add(page)
            return OpenedPage(page.reference, f"{get_settings().site_url}/test-payment/{page.reference}", page.expires_at)

    def read_message(self, body: bytes, signature: str) -> Message:
        return checked_message(body, signature, secret())

    def ask(self, reference: str) -> Message | None:
        with open_session(Role.APP) as db:
            page = db.get(SimulatorPage, reference)
            if page is None or page.status == "open":
                return None
            kind = "checkout.session.completed" if page.status == "complete" else "checkout.session.expired"
            # An answer to our own question has a fixed id, so asking ten times is stored once.
            return parse_message(event_body(kind, page_object(page), f"asked_{reference}_{page.status}"))

    def refund(self, intent: str, amount: Decimal, key: str, labels: dict[str, str]) -> str:
        reference = "re_test_" + keyed_hash(key)[:24]
        with open_session(Role.APP) as db, db.begin():
            page = db.scalar(select(SimulatorPage).where(SimulatorPage.intent == intent).with_for_update())
            cents = int(amount * 100)
            if page is None or page.payment_status != "paid" or page.refunded_cents + cents > page.amount_cents:
                raise ValueError("This payment cannot be refunded.")
            page.refunded_cents += cents
            thing = {
                "id": reference, "object": "refund", "amount": cents, "currency": "usd", "payment_intent": intent, "status": "succeeded", "metadata": labels,
            }  # fmt: skip
            send(db, event_body("refund.created", thing, f"evt_{reference}"), labels.get("workspace"))
        return reference


def send(db: Session, body: bytes, workspace: str | None, delay: timedelta = timedelta(0), bad: bool = False) -> None:
    """Puts a message on its way. It is signed at the moment of sending, as a real provider does it."""
    enqueue(db, "simulator_send", UUID(workspace) if workspace else None, run_at=utc_now() + delay, body=body.decode(), bad=bad)


def signed(body: bytes) -> str:
    return sign(body, secret())


def press(reference: str, button: Button) -> SimulatorPage | None:
    """A visitor uses the test payment page. Returns the page, or None if it cannot be used any more."""
    with open_session(Role.APP) as db, db.begin():
        page = db.scalar(select(SimulatorPage).where(SimulatorPage.reference == reference).with_for_update())
        if page is None or page.status != "open":
            return None
        workspace = page.details["labels"].get("workspace")
        if button == Button.DECLINE:
            # Like at Stripe, a declined card leaves the page open, so the customer can try another card.
            return page
        early, paid = expired_message(page), complete(page)
        if button == Button.WRONG_ORDER:
            send(db, early, workspace)
        send(db, paid, workspace, LATE if button == Button.SEND_LATE else timedelta(0))
        if button == Button.SEND_TWICE:
            send(db, paid, workspace)
        return page


def expired_message(page: SimulatorPage) -> bytes:
    return event_body("checkout.session.expired", page_object(page) | {"status": "expired", "payment_status": "unpaid", "payment_intent": None})


def complete(page: SimulatorPage) -> bytes:
    """The money is there. Returns the message about it, which nobody has sent yet."""
    page.status, page.payment_status = "complete", "paid"
    return event_body("checkout.session.completed", page_object(page))


def pay_silently(reference: str) -> tuple[bytes, bytes]:
    """Somebody pays, and the messages stay here: "expired" and "paid". The proof page sends them itself, twice, late or in the wrong order."""
    with open_session(Role.APP) as db, db.begin():
        page = db.get_one(SimulatorPage, reference, with_for_update=True)
        return expired_message(page), complete(page)


def close_old_pages() -> int:
    """Pages end at their time and report it, like the pages of the real provider."""
    with open_session(Role.APP) as db, db.begin():
        old = select(SimulatorPage).where(SimulatorPage.status == "open", SimulatorPage.expires_at < utc_now()).limit(100)
        pages = list(db.scalars(old.with_for_update(skip_locked=True)))
        for page in pages:
            page.status = "expired"
            send(db, expired_message(page), page.details["labels"].get("workspace"))
        return len(pages)
