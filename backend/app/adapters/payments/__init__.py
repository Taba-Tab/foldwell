"""Payments: Stripe in test mode, or a simulator inside the project. PAYMENT_PROVIDER chooses."""

from functools import lru_cache

from app.adapters.payments.base import Message, OpenedPage, PageRequest, PaymentProvider
from app.adapters.payments.signature import BadSignature
from app.adapters.payments.simulator import Simulator
from app.core.settings import get_settings


@lru_cache
def get_provider(name: str = "") -> PaymentProvider:
    if (name or get_settings().payment_provider) == "stripe":
        from app.adapters.payments.stripe_test import StripeTest

        return StripeTest()
    return Simulator()


__all__ = ["BadSignature", "Message", "OpenedPage", "PageRequest", "PaymentProvider", "get_provider"]
