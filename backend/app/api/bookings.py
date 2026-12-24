"""The steps of a booking: hold, details, contract, payment. A double click never creates a second order or payment."""

from typing import Any

from fastapi import APIRouter

from app.api.deps import PublicRead, SavingVisitor, Visitor, limited
from app.core.errors import not_found
from app.core.settings import get_settings
from app.models import Order, OrderState
from app.schemas.orders import BookIn, CancelIn, CheckIn, DetailsIn, SignIn
from app.services.booking import Details, book_plan, book_quote, cancel_by_customer, save_details
from app.services.booking_view import booking_out, payment_out
from app.services.context import Context, work_in
from app.services.contracts import sign
from app.services.orders import order_by_code
from app.services.payments import check_payment, start_payment
from app.services.sessions import Browser, close_unproven, let_in, remember_booking
from app.website.view import on_this_site

router = APIRouter(prefix="/bookings", tags=["Bookings"])
limit = limited("booking", lambda: get_settings().limit_bookings * 6)


def is_mine(browser: Browser, order: Order) -> bool:
    """The browser that started the booking, or the signed-in customer. The link alone is not enough for names and money."""
    return order.code in browser.bookings or (order.customer_id is not None and browser.customer_id == order.customer_id)


def my_order(ctx: Context, browser: Browser, code: str, lock: bool = False) -> Order:
    order = order_by_code(ctx, code, lock)
    if not is_mine(browser, order):
        raise not_found("booking")
    return order


@router.post("", status_code=201, dependencies=[limited("booking", lambda: get_settings().limit_bookings)])
def book(wish: BookIn, browser: SavingVisitor) -> dict[str, Any]:
    """Checks stock and price again on the server and holds everything."""
    code = book_plan(browser.company, browser.actor, wish.plan) if wish.plan else book_quote(browser.company, browser.actor, wish.quote or "")
    if browser.session:
        remember_booking(browser.session, code)
    with work_in(browser.company, browser.actor) as ctx:
        return booking_out(ctx, order_by_code(ctx, code), True)


@router.get("/{code}")
def read_booking(code: str, browser: Visitor, ctx: PublicRead) -> dict[str, Any]:
    order = order_by_code(ctx, code)
    return booking_out(ctx, order, is_mine(browser, order))


@router.post("/{code}/details", dependencies=[limit])
def details(code: str, wish: DetailsIn, browser: SavingVisitor) -> dict[str, Any]:
    """Name, address and a few answers for the crew."""
    told = Details(**wish.model_dump(exclude={"place"}), place=wish.place.model_dump(exclude_defaults=True))
    with work_in(browser.company, browser.actor) as ctx:
        customer, is_new = save_details(ctx, my_order(ctx, browser, code, lock=True), told)
        customer_id = customer.id
    if browser.session and browser.customer_id != customer_id:
        if is_new and browser.role is None:
            let_in(browser.session, customer_id)
        else:
            close_unproven(browser.company.id, customer_id, browser.session)
    with work_in(browser.company, browser.actor) as ctx:
        return booking_out(ctx, order_by_code(ctx, code), True)


@router.post("/{code}/sign", dependencies=[limit])
def sign_contract(code: str, wish: SignIn, browser: SavingVisitor) -> dict[str, Any]:
    with work_in(browser.company, browser.actor) as ctx:
        order = my_order(ctx, browser, code, lock=True)
        sign(ctx, order, wish.name, wish.signature)
        return booking_out(ctx, order, True)


@router.post("/{code}/pay", dependencies=[limit])
def pay(code: str, browser: SavingVisitor) -> dict[str, str]:
    """The address of the payment page. Clicking twice leads to the same page."""
    with work_in(browser.company, browser.actor) as ctx:
        my_order(ctx, browser, code)
    return {"url": on_this_site(start_payment(browser.company, browser.actor, code))}


@router.post("/{code}/check", dependencies=[limited("check", lambda: get_settings().limit_bookings * 60)])
def check(code: str, wish: CheckIn, browser: Visitor) -> dict[str, Any]:
    """The page after the payment never decides that something is paid. It only starts the same check a little earlier."""
    with work_in(browser.company, browser.actor) as ctx:
        order = order_by_code(ctx, code)
        known = payment_out(ctx, order, wish.payment)
    if known["state"] == "unknown":
        raise not_found("payment")
    if not known["is_final"]:
        check_payment(browser.company, wish.payment)
    with work_in(browser.company, browser.actor) as ctx:
        order = order_by_code(ctx, code)
        return payment_out(ctx, order, wish.payment) | {"is_booked": order.state == OrderState.BOOKED}


@router.post("/{code}/cancel", dependencies=[limit])
def cancel(code: str, wish: CancelIn, browser: SavingVisitor) -> dict[str, Any]:
    with work_in(browser.company, browser.actor) as ctx:
        my_order(ctx, browser, code)
    cancel_by_customer(browser.company, browser.actor, code, wish.expected_refund)
    with work_in(browser.company, browser.actor) as ctx:
        return booking_out(ctx, order_by_code(ctx, code), True)
