"""The people we work for."""

from typing import Annotated, Any

from fastapi import APIRouter, Query

from app.api.deps import OfficeRead, OfficeWrite
from app.schemas.office import CustomerIn
from app.services import customers

router = APIRouter(prefix="/customers")


@router.get("")
def list_customers(ctx: OfficeRead, text: str = "", kind: str = "", sort: str = "", page: Annotated[int, Query(ge=1, le=10_000)] = 1) -> dict[str, Any]:
    return customers.listing(ctx, text, kind, sort, page)


@router.get("/{customer_id}")
def read_customer(customer_id: int, ctx: OfficeRead) -> dict[str, Any]:
    return customers.detail(ctx, customers.get_customer(ctx, customer_id))


@router.put("/{customer_id}")
def save_customer(customer_id: int, wish: CustomerIn, ctx: OfficeWrite) -> dict[str, Any]:
    customer = customers.get_customer(ctx, customer_id, lock=True)
    customers.save(ctx, customer, wish.model_dump())
    return customers.detail(ctx, customer)
