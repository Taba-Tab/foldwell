"""Holds keep the pieces of an order while somebody decides. After their time the pieces are free again.

The booking step ends old holds first. So the answer "free or not" never depends on a background job.
"""

from datetime import datetime, timedelta

from sqlalchemy import select

from app.models import Hold, HoldKind, Order, OrderState
from app.services.context import SYSTEM, CompanyFacts, Context, work_in
from app.services.orders import lock_order, set_state
from app.services.stock import release


def open_hold(ctx: Context, order_id: int, lock: bool = False) -> Hold | None:
    found = select(Hold).where(Hold.order_id == order_id, Hold.ended_at.is_(None))
    return ctx.db.scalar(found.with_for_update().execution_options(populate_existing=True) if lock else found)


def hold_for_checkout(ctx: Context, order: Order) -> datetime:
    """Starts the hold of the checkout or makes it longer. It always outlives the payment page by five minutes."""
    until = ctx.now + timedelta(minutes=ctx.terms.booking.checkout_hold_minutes)
    return _hold_until(ctx, order, until, HoldKind.CHECKOUT, "")


def hold_by_office(ctx: Context, order: Order, days: int, reason: str) -> datetime:
    days = max(1, min(days, ctx.terms.booking.office_hold_days))
    return _hold_until(ctx, order, ctx.now + timedelta(days=days), HoldKind.OFFICE, reason)


def _hold_until(ctx: Context, order: Order, until: datetime, kind: HoldKind, reason: str) -> datetime:
    hold = open_hold(ctx, order.id, lock=True)
    if hold is None:
        hold = Hold(workspace_id=ctx.workspace_id, order_id=order.id, kind=kind, until=until, reason=reason, member_id=ctx.actor.member_id, created_at=ctx.now)
        ctx.db.add(hold)
    elif hold.until < until:
        hold.until = until
    ctx.db.flush()
    return hold.until


def end_hold(ctx: Context, order_id: int, why: str) -> None:
    hold = open_hold(ctx, order_id, lock=True)
    if hold:
        hold.ended_at, hold.ended_by = ctx.now, why
        ctx.db.flush()


def release_expired(company: CompanyFacts) -> int:
    """Ends every hold whose time is over, each one in its own short transaction."""
    with work_in(company) as ctx:
        old = select(Hold.order_id).where(Hold.ended_at.is_(None), Hold.until <= ctx.now).order_by(Hold.order_id)
        order_ids = list(ctx.db.scalars(old))
    return sum(_expire(company, order_id) for order_id in order_ids)


def _expire(company: CompanyFacts, order_id: int) -> bool:
    with work_in(company, SYSTEM) as ctx:
        order = lock_order(ctx, order_id)
        hold = open_hold(ctx, order_id, lock=True)
        # Somebody may have paid, or made the hold longer, while we were waiting for the lock.
        if hold is None or hold.until > ctx.now or order.state != OrderState.HELD:
            return False
        end_hold(ctx, order_id, "time over")
        release(ctx, order)
        set_state(ctx, order, OrderState.EXPIRED)
        return True
