"""The contract: the customer types a name, and the signed PDF is kept together with its fingerprint."""

from typing import Any

from sqlalchemy import select

from app.core.errors import AppError
from app.documents.papers import Signed
from app.domain.orders import STATE_WORDS
from app.models import Contract, Order, OrderState
from app.services.context import Context
from app.services.documents import contract_pdf, order_number
from app.services.files import store

SIGNABLE = (OrderState.HELD, OrderState.BOOKED)
MOST_POINTS = 6000


def contract_of(ctx: Context, order: Order, version: int | None = None) -> Contract | None:
    found = select(Contract).where(Contract.order_id == order.id, Contract.version == (version or order.version))
    return ctx.db.scalar(found)


def contracts_of(ctx: Context, order_id: int) -> list[Contract]:
    return list(ctx.db.scalars(select(Contract).where(Contract.order_id == order_id).order_by(Contract.version)))


def clean_signature(lines: list[list[list[float]]]) -> list[list[list[float]]]:
    """Points from 0 to 1 inside of the field. Everything else does not come from our page."""
    if sum(len(line) for line in lines) > MOST_POINTS:
        raise AppError(422, "wrong_signature", "This drawing is too large. Please sign again with fewer lines.", {"signature": "Too large."})
    for line in lines:
        for point in line:
            if len(point) != 2 or not all(0 <= value <= 1 for value in point):
                raise AppError(422, "wrong_signature", "This does not look like a signature. Please sign again.", {"signature": "Please sign again."})
    return [[[round(x, 4), round(y, 4)] for x, y in line] for line in lines if len(line) > 1]


def sign(ctx: Context, order: Order, name: str, signature: list[list[list[float]]]) -> Contract:
    """Signs the version of the order that is on the screen. A second click finds the first contract. The caller has locked the order."""
    known = contract_of(ctx, order)
    if known:
        return known
    if order.state not in SIGNABLE:
        raise AppError(409, "wrong_step", f"This order is {STATE_WORDS[order.state].lower()}. There is nothing to sign.")
    if order.customer_id is None or not order.address:
        raise AppError(409, "details_missing", "Please fill in your name and the address first.")
    lines = clean_signature(signature)
    pdf = contract_pdf(ctx, order, Signed(name, ctx.now, lines))
    file = store(ctx, pdf, f"Contract {order_number(order)}, version {order.version}.pdf", "application/pdf", "customer", order.id)
    contract = Contract(
        workspace_id=ctx.workspace_id, order_id=order.id, version=order.version, file_id=file.id, fingerprint=file.sha256, signer=name, signature=lines,
        signed_at=ctx.now,
    )  # fmt: skip
    ctx.db.add(contract)
    ctx.db.flush()
    ctx.record("order", order.id, "contract signed", "", f"{name}, version {order.version}")
    return contract


def contract_out(contract: Contract | None) -> dict[str, Any] | None:
    if contract is None:
        return None
    return {
        "version": contract.version, "file_id": contract.file_id, "signer": contract.signer, "signed_at": contract.signed_at.isoformat(),
        "fingerprint": contract.fingerprint,
    }  # fmt: skip
