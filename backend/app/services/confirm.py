"""The moment an order becomes real: stock, charge, delivery, email and history in one transaction."""

from decimal import Decimal

from app.domain.orders import balance_due_on
from app.domain.planning.pieces import bill
from app.domain.prices import deposit
from app.models import EntryKind, Order, OrderState, ReservationState
from app.services import letters
from app.services.context import Context
from app.services.emails import write
from app.services.holds import end_hold
from app.services.ledger import add_entry, money_of
from app.services.orders import customer_of, document_of, set_state, version_of
from app.services.stock import Shortage, reserve, uses_for, uses_of
from app.services.stops import plan_stops


def first_payment(ctx: Context, order: Order) -> tuple[Decimal, bool]:
    """What has to be paid to book this order today, and whether that is everything."""
    terms, days_left = ctx.terms.booking, (order.event_date - ctx.today).days
    total = version_of(ctx, order).total
    return deposit(total, days_left, terms.deposit_percent, terms.full_payment_days), days_left < terms.full_payment_days


def book(ctx: Context, order: Order) -> list[Shortage]:
    """Books a held order, or tries again for one whose hold is over. If something is gone, nothing changes and the list says what.

    The caller has locked the order.
    """
    version = version_of(ctx, order)
    uses = uses_of(ctx, order.id) or uses_for(ctx, bill(document_of(version).drawing()), order.delivery_day, order.pickup_day)
    missing = reserve(ctx, order, uses, ReservationState.BOOKED)
    if missing:
        return missing
    end_hold(ctx, order.id, "booked")
    set_state(ctx, order, OrderState.BOOKED)
    order.booked_at, order.needs_person = ctx.now, ""
    add_entry(ctx, order.id, EntryKind.CHARGE, version.total, f"Price of the order, version {version.number}", f"charge:{order.id}:{version.number}")
    plan_stops(ctx, order)
    customer = customer_of(ctx, order)
    if customer:
        due = balance_due_on(order.delivery_day, ctx.terms.booking.balance_due_days)
        letter = letters.confirmation(order, version.total, money_of(ctx, order.id), due)
        write(ctx, "confirmation", letter, customer.name, customer.email, order)
    return []
