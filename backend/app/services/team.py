"""The people of the company: who works here, what they may do, and what happens at once when somebody leaves."""

from typing import Any

from sqlalchemy import delete, func, select

from app.core.errors import AppError, not_found
from app.core.settings import get_settings
from app.models import Activity, LoginSession, Member, MemberRole, SignInLink, Trip, TripCrew
from app.services.activity import history_of_all
from app.services.context import Context
from app.services.sign_in import send_invitation
from app.services.trucks import take_off_trucks

ROLE_NAMES = {MemberRole.OWNER: "Owner", MemberRole.OFFICE: "Office", MemberRole.CREW: "Crew"}


def _waiting(ctx: Context) -> set[int]:
    """People who got an invitation and have not chosen a password yet."""
    invited = ctx.db.scalars(select(Activity.subject_id).where(Activity.subject == "member", Activity.action == "invited"))
    without_password = set(ctx.db.scalars(select(Member.id).where(Member.password_hash == "")))
    return {member_id for member_id in invited if member_id is not None} & without_password


def overview(ctx: Context) -> dict[str, Any]:
    waiting = _waiting(ctx)
    coming = select(TripCrew.member_id, func.count()).join(Trip, Trip.id == TripCrew.trip_id).where(Trip.day >= ctx.today).group_by(TripCrew.member_id)
    days = dict(ctx.db.execute(coming).tuples().all())
    order = {role: place for place, role in enumerate(ROLE_NAMES)}
    people = sorted(ctx.db.scalars(select(Member)), key=lambda member: (not member.is_active, order[member.role], member.id))
    return {
        "people": [_facts(ctx, member, member.id in waiting) | {"days": days.get(member.id, 0)} for member in people],
        "history": history_of_all(ctx, "member", 12),
        # A visitor of the demo plays all roles, so the invitation can be opened in the mailbox of the demo.
        "has_mailbox": get_settings().demo_mode and ctx.company.is_copy,
    }


def _facts(ctx: Context, member: Member, is_waiting: bool) -> dict[str, Any]:
    return {
        "id": member.id, "name": member.name, "email": member.email, "phone": member.phone, "role": member.role, "role_name": ROLE_NAMES[member.role],
        "state": "left" if not member.is_active else "waiting" if is_waiting else "active", "is_me": member.id == ctx.actor.member_id,
    }  # fmt: skip


def _team(ctx: Context) -> dict[int, Member]:
    """Two owners who send each other away at the same moment wait here. The second one is not an owner any more then."""
    members = {member.id: member for member in ctx.db.scalars(select(Member).order_by(Member.id).with_for_update().execution_options(populate_existing=True))}
    me = members.get(ctx.actor.member_id or 0)
    if me is None or not me.is_active or me.role != MemberRole.OWNER:
        raise AppError(403, "not_allowed", "Only an owner can change the team.")
    return members


def _find(ctx: Context, member_id: int) -> Member:
    member = _team(ctx).get(member_id)
    if member is None:
        raise not_found("person")
    return member


def change(ctx: Context, member_id: int, name: str, phone: str, role: MemberRole, is_active: bool) -> None:
    member = _find(ctx, member_id)
    if member.id == ctx.actor.member_id and (role != member.role or not is_active):
        raise AppError(409, "own_rights", "You can't change your own rights. Another owner can do that.", {"role": "Another owner has to change this."})
    before = (member.name, member.phone, member.role, member.is_active)
    if (name, phone, role, is_active) == before:
        return
    stops_driving = member.role == MemberRole.CREW and member.is_active and (role != MemberRole.CREW or not is_active)
    member.name, member.phone, member.role, member.is_active = name, phone, role, is_active
    for action, old, new in (
        ("name", before[0], name),
        ("phone", before[1], phone),
        ("role", ROLE_NAMES[before[2]], ROLE_NAMES[role]),
        ("state", "in the team" if before[3] else "not in the team", "in the team" if is_active else "not in the team"),
    ):
        if old != new:
            ctx.record("member", member.id, action, old, new)
    if stops_driving:
        take_off_trucks(ctx, member.id)
    if not is_active:
        # Nobody has to wait until a cookie runs out: the open browsers and the open invitation end now.
        ctx.db.execute(delete(LoginSession).where(LoginSession.workspace_id == ctx.workspace_id, LoginSession.member_id == member.id))
        ctx.db.execute(delete(SignInLink).where(SignInLink.workspace_id == ctx.workspace_id, SignInLink.member_id == member.id))
    ctx.db.flush()


def send_link(ctx: Context, member_id: int) -> None:
    """The invitation once more, or a way back in for somebody who has forgotten the password. Older links stop working."""
    member = _find(ctx, member_id)
    if not member.is_active:
        raise AppError(409, "not_in_team", f"{member.name} is not in the team any more.")
    is_new = member.id in _waiting(ctx)
    ctx.db.execute(delete(SignInLink).where(SignInLink.workspace_id == ctx.workspace_id, SignInLink.member_id == member.id))
    send_invitation(ctx, member, is_new)
    ctx.record("member", member.id, "invitation sent again" if is_new else "link for a new password sent", "", member.email)
