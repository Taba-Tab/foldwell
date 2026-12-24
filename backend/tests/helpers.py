"""Short ways to plans, orders and payments, through the same services that the app uses."""

from datetime import date, timedelta
from typing import Any

from sqlalchemy import func, select

from app.adapters.payments.simulator import Button, press
from app.core.clock import at_local, utc_now
from app.core.security import new_code
from app.domain.planning.layout import draw
from app.jobs.queue import run_all
from app.models import Order, Payment, Plan, Reservation, StockDay
from app.schemas.plans import Answers, Ground, PieceModel, PlanDocument
from app.services.booking import Details, book_plan, save_details
from app.services.context import SYSTEM, CompanyFacts, Context, work_in
from app.services.contracts import sign
from app.services.orders import order_by_code
from app.services.payments import start_payment
from app.services.workspaces import move_clock


def saturday(ctx_or_day: Context | date, weeks: int = 20) -> date:
    """A Saturday some weeks ahead."""
    today = ctx_or_day.today if isinstance(ctx_or_day, Context) else ctx_or_day
    return today + timedelta(days=(5 - today.weekday()) % 7 + 7 * weeks)


def answers(day: date, **changes: Any) -> Answers:
    return Answers.model_validate({"event_date": day, "guests": 80, "zip": "92024"} | changes)


def document(day: date, **changes: Any) -> PlanDocument:
    said = answers(day, **changes)
    drawing = draw(said.wishes())
    return PlanDocument.of(said, drawing.pieces, drawing.yard)


def pieces_only(day: date, counts: dict[str, int], **changes: Any) -> PlanDocument:
    """A plan with nothing but single items, for tests that count exactly."""
    singles = [
        PieceModel(id=f"{code}-{i}", kind="tent" if code.startswith("tent") else "single", x=i, y=100 * row, size=code.removeprefix("tent-"))
        for row, (code, count) in enumerate(counts.items())
        for i in range(count)
    ]
    return PlanDocument(answers=answers(day, **changes), pieces=singles)


def save_plan(ctx: Context, plan: PlanDocument) -> str:
    row = Plan(workspace_id=ctx.workspace_id, code=new_code(), name="Test", document=plan.stored(), created_at=ctx.now, updated_at=ctx.now)
    ctx.db.add(row)
    ctx.db.flush()
    return row.code


def book(company: CompanyFacts, plan: PlanDocument, email: str = "maya@example.com") -> str:
    """Holds a plan, fills in the details and signs. Returns the code of the order."""
    with work_in(company) as ctx:
        code = save_plan(ctx, plan)
    order_code = book_plan(company, SYSTEM, code)
    with work_in(company) as ctx:
        details = Details("Maya Lindqvist", email, "(619) 555-0111", "12 Paper Lane, Encinitas", Ground(plan.answers.ground))
        order = order_by_code(ctx, order_code, lock=True)
        save_details(ctx, order, details)
        sign(ctx, order, "Maya Lindqvist", [])
    return order_code


def pay(company: CompanyFacts, order_code: str, button: Button = Button.PAY, work: bool = True) -> str:
    """Opens the payment page, presses a button there and lets the jobs run. Returns the reference of the page."""
    url = start_payment(company, SYSTEM, order_code)
    reference = url.rsplit("/", 1)[1]
    press(reference, button)
    if work:
        run_all(company.id)
    return reference


def booked(company: CompanyFacts, plan: PlanDocument, email: str = "maya@example.com") -> str:
    code = book(company, plan, email)
    pay(company, code)
    return code


def get_order(company: CompanyFacts, code: str) -> Order:
    with work_in(company) as ctx:
        return order_by_code(ctx, code)


def on_day(company: CompanyFacts, day: date, minute: int = 420) -> CompanyFacts:
    """Moves the clock of this company, normally to 7 in the morning."""
    return move_clock(company, int((at_local(day, minute) - utc_now()).total_seconds()))


def last_payment(ctx: Context, order: Order) -> Payment:
    return ctx.db.scalars(select(Payment).where(Payment.order_id == order.id).order_by(Payment.id.desc())).first()


def stock_differs(ctx: Context) -> list[str]:
    """Compares every stock row with the reservations of all orders. An empty list means that both say the same."""
    wrong = []
    for row in ctx.db.scalars(select(StockDay)):
        used = {
            state: ctx.db.scalar(
                select(func.coalesce(func.sum(Reservation.quantity), 0)).where(
                    Reservation.item_id == row.item_id, Reservation.state == state, Reservation.first_day <= row.day, Reservation.last_day >= row.day
                )
            )
            for state in ("held", "booked")
        }
        if (row.held, row.booked) != (used["held"], used["booked"]):
            wrong.append(f"item {row.item_id} on {row.day}: {row.held}/{row.booked}, orders say {used['held']}/{used['booked']}")
    return wrong
