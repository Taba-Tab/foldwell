"""The state of a payment, read from all messages that have arrived.

Messages come twice, late or in the wrong order. So the state never depends on the order of arrival: money that was paid
stays paid, whatever else is said about the same payment page.
"""

from collections.abc import Iterable

COMPLETED = "checkout.session.completed"
LATER_PAID = "checkout.session.async_payment_succeeded"
LATER_FAILED = "checkout.session.async_payment_failed"
EXPIRED = "checkout.session.expired"
REFUND_CREATED, REFUND_UPDATED, REFUND_FAILED = "refund.created", "refund.updated", "refund.failed"

PAGE_MESSAGES = {COMPLETED, LATER_PAID, LATER_FAILED, EXPIRED}
REFUND_MESSAGES = {REFUND_CREATED, REFUND_UPDATED, REFUND_FAILED}


def says_paid(kind: str, payment_status: str) -> bool:
    """A finished page can still wait for its money, for example with a bank transfer."""
    return kind == LATER_PAID or (kind == COMPLETED and payment_status in ("paid", "no_payment_required"))


def state_from(messages: Iterable[tuple[str, str]]) -> str:
    """paid, declined, expired or open. Each message is a pair of its kind and its payment_status."""
    found = list(messages)
    if any(says_paid(kind, status) for kind, status in found):
        return "paid"
    kinds = {kind for kind, _ in found}
    if LATER_FAILED in kinds:
        return "declined"
    return "expired" if EXPIRED in kinds else "open"
