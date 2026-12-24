"""Orders: finding, reading, changing, money, messages and documents."""

from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Query, Response

from app.api.deps import OfficeRead, OfficeWrite
from app.api.files import send_file
from app.core.errors import not_found
from app.models import Order
from app.schemas.orders import AnswerIn, ContactIn, HoldIn, LookIn, MessageIn, NoteIn, OfficeCancelIn, PlanChangeIn, QuoteIn, RefundIn
from app.schemas.plans import PlanOut
from app.services import office_orders as office
from app.services import order_view as view
from app.services.booking import cancel
from app.services.context import Context
from app.services.inbox import get_inquiry
from app.services.orders import check_revision, lock_order
from app.services.plans import look_at
from app.services.portal import compare, document

router = APIRouter(prefix="/orders")
Page = Annotated[int, Query(ge=1, le=10_000)]


def order_out(ctx: Context, order: Order) -> dict[str, Any]:
    ctx.db.flush()
    return office.detail(ctx, order)


def find(ctx: Context, order_id: int) -> Order:
    order = ctx.db.get(Order, (ctx.workspace_id, order_id))
    if order is None:
        raise not_found("order")
    return order


@router.get("")
def list_orders(ctx: OfficeRead, text: Annotated[str, Query(max_length=100)] = "", state: str = "", when: str = "", page: Page = 1) -> dict[str, Any]:
    return office.search(ctx, text, state, when, page)


@router.post("", status_code=201)
def make_quote(wish: QuoteIn, ctx: OfficeWrite) -> dict[str, Any]:
    """A quote with its email. The price comes from the server, whatever the browser shows."""
    person = {"name": wish.name, "email": wish.email, "phone": wish.phone, "company_name": wish.company_name}
    inquiry = get_inquiry(ctx, wish.inquiry, lock=True) if wish.inquiry else None
    order = office.make_quote(ctx, wish.document, person, wish.discount, wish.discount_reason, wish.reply, inquiry)
    order.title = wish.title or order.title
    return order_out(ctx, order)


@router.post("/look")
def look_at_quote(wish: LookIn, ctx: OfficeRead, versions: bool = False) -> PlanOut:
    """The price of a new quote with its discount. Whether this person may give so much is checked when it is sent."""
    return look_at(ctx, wish.document, versions=versions, ways=False, discount=wish.discount or Decimal(0))


@router.get("/{order_id}")
def read_order(order_id: int, ctx: OfficeRead) -> dict[str, Any]:
    return office.detail(ctx, find(ctx, order_id))


@router.get("/{order_id}/versions/{number}")
def read_version(order_id: int, number: int, ctx: OfficeRead) -> dict[str, Any]:
    """An older plan with the price that was agreed then."""
    return view.plan_facts(ctx, find(ctx, order_id), number)


@router.get("/{order_id}/documents/{name}")
def read_document(order_id: int, name: str, ctx: OfficeRead) -> Response:
    return send_file(*document(ctx, find(ctx, order_id), name))


@router.post("/{order_id}/look")
def look_at_change(order_id: int, wish: LookIn, ctx: OfficeRead) -> dict[str, Any]:
    """What another plan would change in items, stock and price. Saves nothing."""
    return compare(ctx, find(ctx, order_id), wish.document, wish.discount)


@router.post("/{order_id}/plan")
def change_plan(order_id: int, wish: PlanChangeIn, ctx: OfficeWrite) -> dict[str, Any]:
    """Saves a new version. If somebody else was faster, nothing is saved and the answer says what is new."""
    order = lock_order(ctx, order_id)
    check_revision(ctx, order, wish.revision)
    office.change_by_office(ctx, order, wish.document, wish.reason, wish.discount, wish.discount_reason)
    return order_out(ctx, order)


@router.post("/{order_id}/changes/{change_id}")
def answer_change(order_id: int, change_id: int, wish: AnswerIn, ctx: OfficeWrite) -> dict[str, Any]:
    order = lock_order(ctx, order_id)
    office.answer_change(ctx, order, change_id, wish.accept, wish.answer)
    return order_out(ctx, order)


@router.post("/{order_id}/contact")
def change_contact(order_id: int, wish: ContactIn, ctx: OfficeWrite) -> dict[str, Any]:
    order = lock_order(ctx, order_id)
    check_revision(ctx, order, wish.revision)
    office.save_contact(ctx, order, wish.model_dump(exclude={"place", "revision"}) | {"place": wish.place.model_dump(exclude_defaults=True)})
    return order_out(ctx, order)


@router.post("/{order_id}/hold")
def hold(order_id: int, wish: HoldIn, ctx: OfficeWrite) -> dict[str, Any]:
    order = lock_order(ctx, order_id)
    office.hold_quote(ctx, order, wish.days, wish.reason)
    return order_out(ctx, order)


@router.post("/{order_id}/cancel")
def cancel_order(order_id: int, wish: OfficeCancelIn, ctx: OfficeWrite) -> dict[str, Any]:
    """Frees everything at once. A refund that differs from the terms is an exception and keeps its reason."""
    order = lock_order(ctx, order_id)
    check_revision(ctx, order, wish.revision)
    cancel(ctx, order, wish.reason, wish.refund)
    return order_out(ctx, order)


@router.post("/{order_id}/refund")
def refund(order_id: int, wish: RefundIn, ctx: OfficeWrite) -> dict[str, Any]:
    order = lock_order(ctx, order_id)
    office.refund(ctx, order, wish.amount, wish.reason)
    return order_out(ctx, order)


@router.post("/{order_id}/book-again")
def book_again(order_id: int, ctx: OfficeWrite) -> dict[str, Any]:
    """Paid too late, but by now everything is free."""
    order = lock_order(ctx, order_id)
    office.try_again(ctx, order)
    return order_out(ctx, order)


@router.post("/{order_id}/send-back")
def send_back(order_id: int, ctx: OfficeWrite) -> dict[str, Any]:
    """For money that has no order any more, and for a refund that did not arrive."""
    order = lock_order(ctx, order_id)
    office.send_money_back(ctx, order)
    return order_out(ctx, order)


@router.post("/{order_id}/remind")
def remind(order_id: int, ctx: OfficeWrite) -> dict[str, Any]:
    order = lock_order(ctx, order_id)
    subject = office.remind(ctx, order)
    return order_out(ctx, order) | {"reminded_of": subject}


@router.post("/{order_id}/messages")
def write_message(order_id: int, wish: MessageIn, ctx: OfficeWrite) -> dict[str, Any]:
    order = lock_order(ctx, order_id)
    office.write_to_customer(ctx, order, wish.text)
    return order_out(ctx, order)


@router.post("/{order_id}/seen")
def seen(order_id: int, ctx: OfficeWrite) -> dict[str, bool]:
    """Somebody has read the messages of the customer."""
    office.mark_seen(ctx, find(ctx, order_id).id)
    return {"ok": True}


@router.post("/{order_id}/notes")
def add_note(order_id: int, wish: NoteIn, ctx: OfficeWrite) -> dict[str, Any]:
    """For colleagues only. The customer never sees it."""
    order = find(ctx, order_id)
    ctx.record("order", order.id, "note", "", wish.text)
    return order_out(ctx, order)
