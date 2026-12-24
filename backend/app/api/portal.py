"""The portal of a customer. Every route finds the event with the rights of this customer first. Then it is changed, if needed."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from fastapi import APIRouter, Response

from app.api.deps import Customer, PortalRead, SavingCustomer, limited, portal_work
from app.api.files import send_file
from app.core.errors import AppError
from app.core.settings import get_settings
from app.models import Order
from app.schemas.orders import CancelIn, ChangeIn, DamageAnswerIn, LookIn, MessageIn
from app.services import portal
from app.services.booking import cancel_by_customer
from app.services.context import Context, work_in
from app.services.orders import lock_order
from app.services.payments import start_payment
from app.services.returns import answer_damage, lock_damage
from app.services.sessions import Browser
from app.website.view import on_this_site

router = APIRouter(prefix="/portal/events", tags=["Portal"])
writing = limited("message", lambda: get_settings().limit_messages * 3)


def visible(browser: Browser, order_id: int) -> str:
    """Asks the database with the rights of the customer. Somebody else's event is "not found". Returns the code of the order."""
    with portal_work(browser) as ctx:
        return portal.own_order(ctx, order_id).code


@contextmanager
def change(browser: Browser, order_id: int) -> Iterator[tuple[Context, Order]]:
    """First visible for this customer, then locked and changed with the rights of the app."""
    visible(browser, order_id)
    with work_in(browser.company, browser.actor) as ctx:
        yield ctx, lock_order(ctx, order_id)


def shown(browser: Browser, order_id: int) -> dict[str, Any]:
    with portal_work(browser) as ctx:
        return portal.event(ctx, order_id)


@router.get("")
def events(ctx: PortalRead) -> list[dict[str, Any]]:
    return portal.events(ctx)


@router.get("/{order_id}")
def event(order_id: int, ctx: PortalRead) -> dict[str, Any]:
    return portal.event(ctx, order_id)


@router.get("/{order_id}/documents/{name}")
def document(order_id: int, name: str, browser: Customer) -> Response:
    """Quote, contract, invoice and receipts as PDF."""
    visible(browser, order_id)
    with work_in(browser.company, browser.actor) as ctx:
        return send_file(*portal.document(ctx, portal.own_order(ctx, order_id), name))


@router.post("/{order_id}/messages", dependencies=[writing])
def message(order_id: int, wish: MessageIn, browser: SavingCustomer) -> dict[str, Any]:
    with change(browser, order_id) as (ctx, order):
        portal.write_message(ctx, order, "customer", wish.text)
    return shown(browser, order_id)


@router.post("/{order_id}/look", dependencies=[limited("draw", lambda: get_settings().limit_plans * 10)])
def look(order_id: int, wish: LookIn, browser: Customer) -> dict[str, Any]:
    """What a changed plan would mean for this event: pieces, stock and price. Saves nothing."""
    if wish.discount is not None:
        raise AppError(422, "not_valid", "Only the office can give a discount.")
    visible(browser, order_id)
    with work_in(browser.company, browser.actor) as ctx:
        return portal.compare(ctx, portal.own_order(ctx, order_id), wish.document)


@router.post("/{order_id}/changes", dependencies=[writing])
def ask_for_change(order_id: int, wish: ChangeIn, browser: SavingCustomer) -> dict[str, Any]:
    with change(browser, order_id) as (ctx, order):
        portal.ask_for_change(ctx, order, wish.document, wish.note)
    return shown(browser, order_id)


@router.post("/{order_id}/pay", dependencies=[limited("booking", lambda: get_settings().limit_bookings * 6)])
def pay(order_id: int, browser: SavingCustomer) -> dict[str, str]:
    return {"url": on_this_site(start_payment(browser.company, browser.actor, visible(browser, order_id)))}


@router.post("/{order_id}/cancel")
def cancel(order_id: int, wish: CancelIn, browser: SavingCustomer) -> dict[str, Any]:
    cancel_by_customer(browser.company, browser.actor, visible(browser, order_id), wish.expected_refund)
    return shown(browser, order_id)


@router.post("/{order_id}/damages/{damage_id}", dependencies=[writing])
def answer(order_id: int, damage_id: int, wish: DamageAnswerIn, browser: SavingCustomer) -> dict[str, Any]:
    """The customer agrees with a charge, or says what they see differently."""
    with change(browser, order_id) as (ctx, order):
        answer_damage(ctx, order, lock_damage(ctx, order, damage_id), wish.agrees, wish.note)
    return shown(browser, order_id)
