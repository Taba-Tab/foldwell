"""Payments: opening the payment page, and turning signed messages into ledger entries.

A message is stored first and worked on later. Its work can run twice, or at the same moment as the check on the page after
the payment. It is safe because everybody locks the order first, and because the ledger accepts a payment reference once.
"""

import json
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.adapters.payments import Message, PageRequest, get_provider
from app.adapters.payments.base import parse_message
from app.adapters.payments.simulator import signed
from app.core.clock import utc_now
from app.core.database import Role, open_session
from app.core.errors import AppError
from app.core.settings import get_settings
from app.domain.payment_states import PAGE_MESSAGES, REFUND_FAILED, REFUND_MESSAGES, says_paid, state_from
from app.domain.prices import dollars
from app.jobs.queue import enqueue, handles
from app.models import Customer, EntryKind, Job, Order, OrderState, Payment, PaymentMessage, PaymentState, Refund
from app.services import letters
from app.services.confirm import book, first_payment
from app.services.context import Actor, CompanyFacts, Context, work_for, work_in
from app.services.contracts import contract_of
from app.services.emails import write
from app.services.holds import hold_for_checkout, release_expired
from app.services.ledger import add_entry, money_of
from app.services.orders import customer_of, lock_order, order_by_code, shortage_text

DEPOSIT, FULL, REST = "deposit", "full", "rest"
PURPOSES = {DEPOSIT: "Deposit", FULL: "Full payment", REST: "Rest"}


# ---------------------------------------------------------------- the way to the payment page


def start_payment(company: CompanyFacts, actor: Actor, order_code: str) -> str:
    """Returns the address of the payment page. Clicking twice leads to the same page."""
    release_expired(company)
    with work_in(company, actor) as ctx:
        order = order_by_code(ctx, order_code, lock=True)
        amount, purpose = due_now(ctx, order)
        if order.state == OrderState.HELD:
            if contract_of(ctx, order) is None:
                raise AppError(409, "not_signed", "Please read and sign the contract first. It is one page back.")
            hold_for_checkout(ctx, order)
        payment = _open_payment(ctx, order, amount, purpose)
        customer = customer_of(ctx, order)
        request = _page_request(ctx, order, customer, payment)
        payment_id, known = payment.id, payment.url
    if known:
        return known
    # Outside of the transaction, because the provider may take a moment and nobody should wait for our locks.
    page = get_provider().open_page(request)
    with work_in(company, actor) as ctx:
        saved = ctx.db.get_one(Payment, (ctx.workspace_id, payment_id), with_for_update=True)
        saved.reference, saved.url = page.reference, page.url
    return page.url


def due_now(ctx: Context, order: Order) -> tuple[Decimal, str]:
    """What the customer pays next: the deposit or everything to book, and later the rest."""
    if order.state == OrderState.HELD:
        amount, is_all = first_payment(ctx, order)
        return amount, FULL if is_all else DEPOSIT
    balance = money_of(ctx, order.id).balance
    if order.state in (OrderState.BOOKED, OrderState.DELIVERED, OrderState.PICKED_UP, OrderState.CLOSED) and balance > 0:
        return balance, REST
    if order.state == OrderState.EXPIRED:
        raise AppError(409, "hold_over", "The time to pay is over, and the pieces are free again. Book the plan once more, that takes one click.")
    raise AppError(409, "nothing_due", "There is nothing to pay at the moment.")


def _open_payment(ctx: Context, order: Order, amount: Decimal, purpose: str) -> Payment:
    """One open payment per order. It is used again while the page lives and the amount is the same."""
    found = ctx.db.scalar(select(Payment).where(Payment.order_id == order.id, Payment.state == PaymentState.OPEN).with_for_update())
    if found and found.amount == amount and found.expires_at > ctx.now + timedelta(minutes=2):
        return found
    if found:
        # If somebody still pays on the old page, its message is counted anyway. Money is never ignored.
        found.state = PaymentState.EXPIRED
        ctx.db.flush()
    payment = Payment(
        workspace_id=ctx.workspace_id, order_id=order.id, purpose=purpose, amount=amount, provider=get_provider().name, state=PaymentState.OPEN,
        created_at=ctx.now, expires_at=ctx.now + timedelta(minutes=ctx.terms.booking.payment_page_minutes),
    )  # fmt: skip
    ctx.db.add(payment)
    ctx.db.flush()
    return payment


def _page_request(ctx: Context, order: Order, customer: Customer | None, payment: Payment) -> PageRequest:
    site = get_settings().site_url.rstrip("/")
    minutes = ctx.terms.booking.payment_page_minutes
    return PageRequest(
        key=f"payment-{ctx.workspace_id}-{payment.id}",
        title=f"{PURPOSES[payment.purpose]} for order F-{order.number}, {order.title}",
        amount=payment.amount,
        email=customer.email if customer else "",
        order_code=order.code,
        labels={"workspace": str(ctx.workspace_id), "payment": str(payment.id)},
        success_url=f"{site}/booking/{order.code}/thank-you?payment={payment.id}",
        cancel_url=f"{site}/booking/{order.code}",
        # The provider lives in real time, even when a test has moved the clock of the company.
        expires_at=utc_now() + timedelta(minutes=minutes, seconds=20),
    )


# ---------------------------------------------------------------- messages


def receive(provider: str, body: bytes, signature: str) -> bool:
    """Checks and stores a message, nothing else. The answer goes out at once, the work is done by a job.

    Returns False when the same message was there before. Raises BadSignature when it cannot be trusted.
    """
    return store(provider, get_provider(provider).read_message(body, signature))


def store(provider: str, message: Message) -> bool:
    workspace, payment = _uuid(message.labels.get("workspace")), message.labels.get("payment", "")
    row = {
        "provider": provider, "event_id": message.id, "kind": message.kind, "body": message.body, "workspace_id": workspace,
        "payment_id": int(payment) if payment.isdigit() else None,
    }  # fmt: skip
    with open_session(Role.APP) as db, db.begin():
        new_id = db.scalar(insert(PaymentMessage).values(**row).on_conflict_do_nothing().returning(PaymentMessage.id))
        if new_id is not None:
            enqueue(db, "payment_message", workspace, message_id=new_id)
    return new_id is not None


def _uuid(value: str | None) -> UUID | None:
    try:
        return UUID(value or "")
    except ValueError:
        return None


@handles("simulator_send")
def simulator_message(job: Job) -> None:
    """A message of the simulator arrives. It is signed here, at the moment of sending, and then goes the same way as a message of Stripe."""
    body = job.data["body"].encode()
    signature = signed(body)
    receive("simulator", body, signature.replace("v1=", "v1=0") if job.data.get("bad") else signature)


@handles("payment_message")
def work_on_message(job: Job) -> None:
    with open_session(Role.APP) as db:
        row = db.get_one(PaymentMessage, job.data["message_id"])
    result = "ignored, not a kind we use"
    if row.kind in PAGE_MESSAGES | REFUND_MESSAGES:
        if row.payment_id is None or row.workspace_id is None:
            result = "ignored, it does not name a payment of ours"
        elif row.kind in REFUND_MESSAGES:
            result = settle_refund(row.workspace_id, parse_message(row.body.encode()))
        else:
            result = settle(row.workspace_id, row.payment_id)
    with open_session(Role.APP) as db, db.begin():
        done = db.get_one(PaymentMessage, row.id)
        done.handled_at, done.result = utc_now(), result


@dataclass(frozen=True, slots=True)
class Told:
    """What all messages about one payment page say together."""

    state: str
    amount: Decimal
    intent: str


def told_about(ctx: Context, payment: Payment) -> Told:
    """Reads every stored message again. So the order of their arrival has no influence."""
    rows = select(PaymentMessage.body).where(PaymentMessage.workspace_id == ctx.workspace_id, PaymentMessage.payment_id == payment.id)
    messages = [parse_message(body.encode()) for body in ctx.db.scalars(rows.order_by(PaymentMessage.id))]
    pages = [message for message in messages if message.kind in PAGE_MESSAGES]
    paid = next((message for message in pages if says_paid(message.kind, message.payment_status)), None)
    state = state_from([(message.kind, message.payment_status) for message in pages])
    return Told(state, paid.amount if paid else payment.amount, paid.intent if paid else "")


def settle(workspace_id: UUID, payment_id: int) -> str:
    """Brings payment, ledger and order to the state that the messages describe. Running it again changes nothing."""
    with work_for(workspace_id) as ctx:
        company = ctx.company
    release_expired(company)
    with work_in(company, Actor("Payment provider")) as ctx:
        known = ctx.db.get(Payment, (ctx.workspace_id, payment_id))
        if known is None:
            return "ignored, this payment does not exist"
        order = lock_order(ctx, known.order_id)
        payment = ctx.db.get_one(Payment, (ctx.workspace_id, payment_id), with_for_update=True, populate_existing=True)
        told = told_about(ctx, payment)
        if told.state != "paid":
            if payment.state == PaymentState.OPEN and told.state != "open":
                payment.state, payment.settled_at = PaymentState(told.state), ctx.now
            return f"{told.state}, nothing to record"
        reference = told.intent or payment.reference or f"payment-{payment.id}"
        if not add_entry(ctx, order.id, EntryKind.PAYMENT, told.amount, PURPOSES[payment.purpose], reference, payment_id=payment.id):
            return "paid, already counted"
        payment.state, payment.intent, payment.settled_at = PaymentState.PAID, told.intent, ctx.now
        ctx.record("order", order.id, "payment arrived", "", dollars(told.amount))
        if told.amount < payment.amount:
            # The page asks for our amount, so this cannot happen. If it ever does, a person looks at it before anything is booked.
            order.needs_person = "paid_too_little"
            return "paid too little, needs a person"
        return use_payment(ctx, order, payment)


def use_payment(ctx: Context, order: Order, payment: Payment) -> str:
    """The money is recorded. Now the order gets what the money was for."""
    customer = customer_of(ctx, order)
    if order.state in (OrderState.HELD, OrderState.EXPIRED):
        was_late = order.state == OrderState.EXPIRED
        missing = book(ctx, order)
        if not missing:
            return "paid late, but everything was still free: booked" if was_late else "paid, order booked"
        order.needs_person = "paid_too_late"
        ctx.record("order", order.id, "needs a person", "", f"Paid after the hold. Not free any more: {shortage_text(missing)}")
        if customer:
            names = ", ".join(shortage.name for shortage in missing)
            write(ctx, "paid_too_late", letters.paid_too_late(order, payment.amount, names), customer.name, customer.email, order)
        return "paid too late, needs a person"
    if order.state == OrderState.CANCELLED:
        order.needs_person = "paid_after_cancel"
        ctx.record("order", order.id, "needs a person", "", "A payment arrived for a cancelled order.")
        return "paid after the cancellation, needs a person"
    if customer:
        write(ctx, "receipt", letters.receipt(order, payment.amount, money_of(ctx, order.id)), customer.name, customer.email, order)
    return "paid, balance is lower"


def check_payment(company: CompanyFacts, payment_id: int) -> str:
    """The page after the payment asks here. It never decides anything itself, it only starts the same work a little earlier."""
    with work_in(company) as ctx:
        payment = ctx.db.get(Payment, (ctx.workspace_id, payment_id))
        if payment is None or payment.state == PaymentState.PAID or not payment.reference:
            return payment.state if payment else "unknown"
        reference, provider = payment.reference, payment.provider
    answer = get_provider(provider).ask(reference)
    if answer is None:
        return PaymentState.OPEN
    if answer.labels.get("payment") == str(payment_id) and answer.labels.get("workspace") == str(company.id):
        store(provider, answer)
        settle(company.id, payment_id)
    with work_in(company) as ctx:
        return ctx.db.get_one(Payment, (ctx.workspace_id, payment_id)).state


# ---------------------------------------------------------------- money back


def refundable(ctx: Context, order_id: int) -> list[tuple[Payment, Decimal]]:
    """Every payment of an order with the part that has not been sent back, the newest first."""
    paid = list(ctx.db.scalars(select(Payment).where(Payment.order_id == order_id, Payment.state == PaymentState.PAID).order_by(Payment.id.desc())))
    back: dict[int, Decimal] = {}
    for refund in ctx.db.scalars(select(Refund).where(Refund.order_id == order_id, Refund.state.in_(["requested", "done"]))):
        back[refund.payment_id] = back.get(refund.payment_id, Decimal(0)) + refund.amount
    return [(payment, payment.amount - back.get(payment.id, Decimal(0))) for payment in paid]


def request_refund(ctx: Context, order: Order, amount: Decimal, reason: str) -> Decimal:
    """Asks for money back, spread over the payments. The ledger entry follows when the provider confirms it."""
    left = amount
    for payment, possible in refundable(ctx, order.id):
        part = min(left, possible)
        if part <= 0:
            continue
        refund = Refund(
            workspace_id=ctx.workspace_id,
            order_id=order.id,
            payment_id=payment.id,
            amount=part,
            reason=reason,
            member_id=ctx.actor.member_id,
            created_at=ctx.now,
        )
        ctx.db.add(refund)
        ctx.db.flush()
        enqueue(ctx.db, "send_refund", ctx.workspace_id, refund_id=refund.id)
        left -= part
    if amount > left:
        ctx.record("order", order.id, "refund requested", "", f"{dollars(amount - left)}. {reason}")
    return amount - left


@handles("send_refund")
def send_refund(job: Job) -> None:
    with work_for(job.workspace_id) as ctx:
        refund = ctx.db.get_one(Refund, (ctx.workspace_id, job.data["refund_id"]))
        payment = ctx.db.get_one(Payment, (ctx.workspace_id, refund.payment_id))
        if refund.reference:
            return
        labels = {"workspace": str(ctx.workspace_id), "payment": str(payment.id), "refund": str(refund.id)}
        provider, intent, amount = payment.provider, payment.intent, refund.amount
    # The key makes a second try after a lost answer harmless: the provider sends the money once.
    reference = get_provider(provider).refund(intent, amount, f"refund-{labels['workspace']}-{labels['refund']}", labels)
    with work_for(job.workspace_id) as ctx:
        ctx.db.get_one(Refund, (ctx.workspace_id, job.data["refund_id"]), with_for_update=True).reference = reference


def settle_refund(workspace_id: UUID, message: Message) -> str:
    refund_id = message.labels.get("refund", "")
    with work_for(workspace_id, Actor("Payment provider")) as ctx:
        known = ctx.db.get(Refund, (ctx.workspace_id, int(refund_id))) if refund_id.isdigit() else None
        if known is None:
            return "ignored, this refund does not exist"
        order = lock_order(ctx, known.order_id)
        refund = ctx.db.get_one(Refund, (ctx.workspace_id, known.id), with_for_update=True, populate_existing=True)
        if message.kind == REFUND_FAILED or message.refund_status in ("failed", "canceled"):
            refund.state, order.needs_person = "failed", "refund_failed"
            return "refund failed, needs a person"
        if message.refund_status != "succeeded":
            return "refund is on its way"
        refund.reference = refund.reference or message.refund
        if not add_entry(ctx, order.id, EntryKind.REFUND, message.amount, "Refund", message.refund, payment_id=refund.payment_id):
            return "refund, already counted"
        refund.state = "done"
        ctx.record("order", order.id, "refund sent", "", dollars(message.amount))
        customer = customer_of(ctx, order)
        if customer:
            write(ctx, "refund", letters.refund_sent(order, message.amount), customer.name, customer.email, order)
        return "refund recorded"


def body_of(message: PaymentMessage) -> str:
    """For the system page: the message in a readable form."""
    return json.dumps(json.loads(message.body), indent=2)
