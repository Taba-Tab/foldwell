"""The steps of an order, its money terms and what they mean in words."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from app.domain.prices import ZERO, cents, dollars

NEXT_STEPS: dict[str, tuple[str, ...]] = {
    "quote": ("held", "expired", "cancelled"),
    "held": ("booked", "expired", "cancelled"),
    "booked": ("delivered", "cancelled"),
    "delivered": ("picked_up",),
    "picked_up": ("closed",),
    "closed": (),
    # A payment that arrives after the hold can still book the order, if everything is free.
    "expired": ("held", "booked", "cancelled"),
    "cancelled": (),
}

STATE_WORDS = {
    "quote": "Quote", "held": "Held", "booked": "Booked", "delivered": "Set up", "picked_up": "Picked up", "closed": "Closed",
    "expired": "Expired", "cancelled": "Cancelled",
}  # fmt: skip


def may_become(state: str, goal: str) -> bool:
    return goal in NEXT_STEPS[state]


@dataclass(frozen=True, slots=True)
class CancelTerms:
    full_refund_days: int = 30
    half_deposit_days: int = 14


@dataclass(frozen=True, slots=True)
class Cancellation:
    refund: Decimal
    kept: Decimal
    reason: str


def cancellation(total: Decimal, paid: Decimal, deposit_percent: Decimal, days_left: int, terms: CancelTerms) -> Cancellation:
    """How much money comes back when an order is cancelled so many days before the event."""
    if days_left >= terms.full_refund_days:
        return Cancellation(paid, ZERO, f"More than {terms.full_refund_days} days are left, so you get everything back.")
    if days_left >= terms.half_deposit_days:
        kept = min(paid, cents(total * deposit_percent / 100 / 2))
        return Cancellation(paid - kept, kept, f"Less than {terms.full_refund_days} days are left. We keep half of the deposit, {dollars(kept)}.")
    return Cancellation(ZERO, paid, f"Less than {terms.half_deposit_days} days are left, so nothing comes back.")


def balance_due_on(delivery_day: date, days_before: int) -> date:
    return delivery_day - timedelta(days=days_before)
