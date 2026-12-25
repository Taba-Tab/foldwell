"""Stripe in test mode, with its own payment page. Used as soon as test keys are in the settings.

Written after the current documentation and the source of the installed package. It has never talked to Stripe from here,
because there are no keys. The report says so.
"""

import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import stripe

from app.adapters.payments.base import API_VERSION, Message, OpenedPage, PageRequest, checked_message, parse_message
from app.core.settings import get_settings


class StripeTest:
    name = "stripe"

    def __init__(self, client: Any = None) -> None:
        settings = get_settings()
        self._client = client or stripe.StripeClient(settings.stripe_secret_key.get_secret_value(), stripe_version=API_VERSION, max_network_retries=2)
        self._secret = settings.stripe_webhook_secret.get_secret_value()

    def open_page(self, request: PageRequest) -> OpenedPage:
        session = self._client.v1.checkout.sessions.create(
            params={
                "mode": "payment",
                "client_reference_id": request.order_code,
                "customer_email": request.email,
                "line_items": [
                    {
                        "quantity": 1,
                        "price_data": {"currency": "usd", "unit_amount": int(request.amount * 100), "product_data": {"name": request.title}},
                    }
                ],
                "metadata": request.labels,
                "payment_intent_data": {"metadata": request.labels},
                "success_url": request.success_url,
                "cancel_url": request.cancel_url,
                "expires_at": int(request.expires_at.timestamp()),
            },
            options={"idempotency_key": request.key},
        )
        return OpenedPage(session.id, session.url or "", datetime.fromtimestamp(session.expires_at, UTC))

    def read_message(self, body: bytes, signature: str) -> Message:
        return checked_message(body, signature, self._secret)

    def ask(self, reference: str) -> Message | None:
        session = self._client.v1.checkout.sessions.retrieve(reference)
        if session.status == "open":
            return None
        kind = "checkout.session.completed" if session.status == "complete" else "checkout.session.expired"
        event = {"id": f"asked_{reference}_{session.status}_{session.payment_status}", "type": kind, "data": {"object": session.to_dict()}}
        return parse_message(json.dumps(event, default=str).encode())

    def refund(self, intent: str, amount: Decimal, key: str, labels: dict[str, str]) -> str:
        refund = self._client.v1.refunds.create(
            params={"payment_intent": intent, "amount": int(amount * 100), "reason": "requested_by_customer", "metadata": labels},
            options={"idempotency_key": key},
        )
        return str(refund.id)
