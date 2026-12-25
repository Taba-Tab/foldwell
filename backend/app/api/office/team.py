"""Who works here. Only the owner sees and changes this."""

from typing import Any

from fastapi import APIRouter

from app.api.deps import OwnerRead, OwnerWrite
from app.schemas.office import MemberIn, NewMemberIn
from app.services import sign_in, team

router = APIRouter(prefix="/team")


@router.get("")
def read_team(ctx: OwnerRead) -> dict[str, Any]:
    return team.overview(ctx)


@router.post("", status_code=201)
def invite(wish: NewMemberIn, ctx: OwnerWrite) -> dict[str, Any]:
    sign_in.invite(ctx, wish.name, wish.email, wish.role, wish.phone)
    return team.overview(ctx)


@router.put("/{member_id}")
def change(member_id: int, wish: MemberIn, ctx: OwnerWrite) -> dict[str, Any]:
    team.change(ctx, member_id, wish.name, wish.phone, wish.role, wish.is_active)
    return team.overview(ctx)


@router.post("/{member_id}/link")
def send_link(member_id: int, ctx: OwnerWrite) -> dict[str, Any]:
    team.send_link(ctx, member_id)
    return team.overview(ctx)
