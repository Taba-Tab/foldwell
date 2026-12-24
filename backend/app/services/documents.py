"""Collects the facts of an order and prints them. The same drawing is in every document."""

from decimal import Decimal

from app.core.clock import local_day
from app.data.terms import terms_for
from app.documents import papers
from app.documents.papers import Entry, OrderFacts, Signed
from app.domain.orders import STATE_WORDS, balance_due_on
from app.models import EntryKind, LedgerEntry, Order, OrderState, OrderVersion
from app.schemas.plans import LineOut, PlanDocument
from app.services.catalog import load_catalog
from app.services.context import Context
from app.services.ledger import entries, money_of
from app.services.letters import link
from app.services.orders import customer_of, document_of, version_of
from app.services.pricing import Quote, price_out, quote_for, tent_sqft


def order_number(order: Order) -> str:
    return f"F-{order.number}"


def facts_of(ctx: Context, order: Order, version: OrderVersion | None = None) -> OrderFacts:
    version = version or version_of(ctx, order)
    customer, price = customer_of(ctx, order), version.price
    return OrderFacts(
        business=ctx.terms.business,
        number=order_number(order),
        title=order.title,
        document=document_of(version),
        event_date=order.event_date,
        delivery_day=order.delivery_day,
        pickup_day=order.pickup_day,
        customer=customer.name if customer else "",
        company_name=customer.company_name if customer else "",
        address=order.address,
        version=version.number,
        lines=[LineOut.model_validate(line) for line in price["lines"]],
        total=version.total,
        deposit=Decimal(price["deposit"]),
        pay_all_now=price["pay_all_now"],
        models=load_catalog(ctx).models,
    )


def terms_of(ctx: Context, order: Order) -> list[tuple[str, str]]:
    counts = version_of(ctx, order).price["items"]
    document = document_of(version_of(ctx, order))
    sqft = tent_sqft({code: sum(piece.kind == "tent" and f"tent-{piece.size}" == code for piece in document.pieces) for code in counts})
    return terms_for(ctx.terms, order.event_date, order.delivery_day, order.pickup_day, sqft, bool(order.options.get("waiver")))


def contract_pdf(ctx: Context, order: Order, signed: Signed) -> bytes:
    return papers.contract(facts_of(ctx, order), terms_of(ctx, order), signed)


def quote_pdf(ctx: Context, order: Order) -> bytes:
    return papers.quote(facts_of(ctx, order), local_day(order.created_at), order.quote_ends_on, link(f"/quote/{order.code}"))


def invoice_pdf(ctx: Context, order: Order) -> bytes:
    rows, balance = entries(ctx, order.id), money_of(ctx, order.id).balance
    is_final = order.state == OrderState.CLOSED
    due = balance_due_on(order.delivery_day, ctx.terms.booking.balance_due_days)
    printed_on = local_day(order.closed_at) if is_final and order.closed_at else ctx.today
    return papers.invoice(facts_of(ctx, order), printed_on, [_entry(row) for row in rows], balance, max(due, printed_on), is_final)


def _entry(row: LedgerEntry) -> Entry:
    return Entry(local_day(row.created_at), row.label, row.amount)


def receipt_pdf(ctx: Context, order: Order, entry: LedgerEntry) -> bytes:
    """For one payment or one refund, with what was open directly after it. A deposit and its order are written at the same moment."""
    balance = sum((row.amount for row in entries(ctx, order.id) if row.created_at <= entry.created_at), Decimal(0))
    is_refund = entry.kind == EntryKind.REFUND
    label = "Refund" if is_refund else entry.label
    return papers.receipt(facts_of(ctx, order), local_day(entry.created_at), label, abs(entry.amount), entry.provider_ref or "-", balance, is_refund)


def plan_pdf(ctx: Context, document: PlanDocument, is_free: bool) -> bytes:
    """The printed plan from the planner, before anything is booked."""
    quote: Quote = quote_for(ctx, document)
    price = price_out(quote)
    answers = document.answers
    facts = OrderFacts(
        business=ctx.terms.business, number="Not booked yet", title=answers.title, document=document, event_date=answers.event_date,
        delivery_day=quote.delivery_day, pickup_day=quote.pickup_day, customer="", company_name="", address=price.zone, version=0, lines=price.lines,
        total=price.total, deposit=price.deposit, pay_all_now=price.pay_all_now, models=load_catalog(ctx).models,
    )  # fmt: skip
    return papers.plan_sheet(facts, "Free that day" if is_free else "Not free that day")


def state_words(order: Order) -> str:
    return STATE_WORDS[order.state]
