"""What time alone changes: holds and quotes come to their end, and an open balance gets a friendly reminder.

The worker calls this again and again for every living company. Running it twice changes nothing.
"""

from datetime import timedelta

from sqlalchemy import func, or_, select

from app.core.clock import local, local_day, utc_now
from app.core.database import Role, open_session
from app.domain.orders import balance_due_on
from app.models import Email, Order, OrderState, Workspace, WorkspaceKind
from app.services.context import CompanyFacts, Context, work_in
from app.services.emails import last_written
from app.services.holds import release_expired
from app.services.ledger import money_of
from app.services.office_orders import remind
from app.services.orders import lock_order, set_state

REMIND_BEFORE = 3  # days before the rest is due


def look_after(company: CompanyFacts) -> None:
    release_expired(company)
    with work_in(company) as ctx:
        end_old_quotes(ctx)
        if 8 <= local(ctx.now).hour < 20:  # nobody wants to read about money at night
            remind_of_balances(ctx)


def end_old_quotes(ctx: Context) -> None:
    for order_id in ctx.db.scalars(select(Order.id).where(Order.state == OrderState.QUOTE, Order.quote_ends_on < ctx.today).order_by(Order.id)).all():
        order = lock_order(ctx, order_id)
        if order.state == OrderState.QUOTE:
            set_state(ctx, order, OrderState.EXPIRED)


def remind_of_balances(ctx: Context) -> None:
    """One email three days before the rest is due, and one more when the day has passed. Reminders of the office count too."""
    days = ctx.terms.booking.balance_due_days
    soon = select(Order.id).where(Order.state == OrderState.BOOKED, Order.delivery_day <= ctx.today + timedelta(days=days + REMIND_BEFORE))
    order_ids = ctx.db.scalars(soon.order_by(Order.id)).all()
    today = {order_id for order_id, at in last_written(ctx, "reminder", order_ids).items() if local_day(at) == ctx.today}
    for order_id in [one for one in order_ids if one not in today]:
        order = lock_order(ctx, order_id)
        wanted = 1 if ctx.today <= balance_due_on(order.delivery_day, days) else 2
        sent = ctx.db.scalar(select(func.count()).select_from(Email).where(Email.order_id == order_id, Email.kind == "reminder")) or 0
        if order.state == OrderState.BOOKED and sent < wanted and money_of(ctx, order_id).balance > 0:
            remind(ctx, order)


def living_companies() -> list[CompanyFacts]:
    """The company that everybody sees, and every private copy whose time is not over."""
    copies = Workspace.kind.in_([WorkspaceKind.VISITOR, WorkspaceKind.PROOF]) & (Workspace.ends_at > utc_now())
    with open_session(Role.APP) as db:
        return [CompanyFacts.of(row) for row in db.scalars(select(Workspace).where(or_(Workspace.is_current, copies)).order_by(Workspace.created_at))]


def look_after_all() -> None:
    for company in living_companies():
        look_after(company)
