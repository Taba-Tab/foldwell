"""Ways to sign in: a link by email for customers, a password for the team, and an invitation for new team members."""

from datetime import timedelta

from sqlalchemy import delete, func, select

from app.core.clock import utc_now
from app.core.database import Role, open_session
from app.core.errors import AppError
from app.core.security import digest, hash_password, new_token, password_matches
from app.models import Customer, LinkPurpose, LoginSession, Member, MemberRole, SignInLink
from app.services import letters
from app.services.context import SYSTEM, Actor, CompanyFacts, Context, find_company, moment_of, work_in
from app.services.emails import write
from app.services.sessions import Browser, start_session

LINK_MINUTES = 15
INVITE_DAYS = 7
SHORTEST_PASSWORD = 12
LINK_OVER = AppError(410, "link_over", "This link has been used or is too old. Ask for a new one, it takes a few seconds.")


def _new_link(ctx: Context, purpose: LinkPurpose, lasts: timedelta, customer_id: int | None = None, member_id: int | None = None) -> str:
    """The token goes into the part of the address behind the #. Browsers never send this part, so it appears in no log."""
    token = new_token()
    link = SignInLink(
        token_hash=digest(token), workspace_id=ctx.workspace_id, purpose=purpose, customer_id=customer_id, member_id=member_id, expires_at=ctx.now + lasts
    )
    ctx.db.add(link)
    return token


def send_portal_link(company: CompanyFacts, email: str) -> None:
    """Writes the email only for a known address. The caller gives the same answer in both cases."""
    with work_in(company) as ctx:
        customer = ctx.db.scalar(select(Customer).where(Customer.email == email.strip().lower()))
        if customer:
            token = _new_link(ctx, LinkPurpose.PORTAL, timedelta(minutes=LINK_MINUTES), customer_id=customer.id)
            write(ctx, "sign_in", letters.sign_in(token), customer.name, customer.email)


def _find_link(token: str, purpose: LinkPurpose) -> tuple[SignInLink, CompanyFacts]:
    with open_session(Role.APP) as db:
        link = db.get(SignInLink, digest(token))
    company = find_company(link.workspace_id) if link else None
    if link is None or company is None or link.purpose != purpose or link.used_at or link.expires_at <= moment_of(company):
        raise LINK_OVER
    return link, company


def link_works(token: str, purpose: LinkPurpose) -> bool:
    """For the page behind the link. Opening it does not use the link up, so mail scanners can do no harm."""
    try:
        return _find_link(token, purpose) is not None
    except AppError:
        return False


def _use_link(token: str, purpose: LinkPurpose) -> tuple[SignInLink, CompanyFacts]:
    """Exactly one of two people who press at the same moment gets in."""
    link, company = _find_link(token, purpose)
    with open_session(Role.APP) as db, db.begin():
        row = db.scalar(select(SignInLink).where(SignInLink.token_hash == link.token_hash, SignInLink.used_at.is_(None)).with_for_update(skip_locked=True))
        if row is None:
            raise LINK_OVER
        row.used_at = moment_of(company)
    return link, company


def sign_in_with_link(token: str, old: Browser) -> Browser:
    link, company = _use_link(token, LinkPurpose.PORTAL)
    return start_session(company, customer_id=link.customer_id, old=old.session)


def sign_in_with_password(old: Browser, email: str, password: str) -> Browser:
    with work_in(old.company) as ctx:
        member = ctx.db.scalar(select(Member).where(Member.email == email.strip().lower(), Member.is_active))
        stored, member_id = (member.password_hash, member.id) if member else ("", None)
    if not password_matches(stored, password):
        raise AppError(401, "wrong_login", "Email or password is not right.")
    return start_session(old.company, member_id=member_id, old=old.session)


# ---------------------------------------------------------------- the team


def invite(ctx: Context, name: str, email: str, role: MemberRole, phone: str = "") -> Member:
    """The new person chooses the password. The owner never knows it."""
    email = email.strip().lower()
    if ctx.db.scalar(select(func.count()).select_from(Member).where(Member.email == email)):
        raise AppError(409, "known", "Somebody with this email is in the team already.", {"email": "Already in the team."})
    member = Member(workspace_id=ctx.workspace_id, name=name, email=email, role=role, phone=phone)
    ctx.db.add(member)
    ctx.db.flush()
    send_invitation(ctx, member)
    ctx.record("member", member.id, "invited", "", f"{name}, {role}")
    return member


def send_invitation(ctx: Context, member: Member, is_new: bool = True) -> None:
    """Also the way back in for somebody who has forgotten the password."""
    token = _new_link(ctx, LinkPurpose.INVITE, timedelta(days=INVITE_DAYS), member_id=member.id)
    letter = letters.invitation if is_new else letters.new_password
    write(ctx, "invitation", letter(ctx.actor.name, token), member.name, member.email)


def accept_invitation(token: str, password: str, old: Browser) -> Browser:
    if len(password) < SHORTEST_PASSWORD:
        raise AppError(422, "short_password", f"Please use at least {SHORTEST_PASSWORD} characters.", {"password": "Too short."})
    link, company = _use_link(token, LinkPurpose.INVITE)
    with work_in(company, SYSTEM) as ctx:
        member = ctx.db.get_one(Member, (company.id, link.member_id))
        action = "new password" if member.password_hash else "joined"
        member.password_hash = hash_password(password)
        # Whoever knew the old password is out.
        ctx.db.execute(delete(LoginSession).where(LoginSession.workspace_id == company.id, LoginSession.member_id == member.id))
        ctx.as_actor(Actor(member.name, member.id, member.role)).record("member", member.id, action, "", "")
    return start_session(company, member_id=link.member_id, old=old.session)


def forget_old_links() -> None:
    with open_session(Role.APP) as db, db.begin():
        db.execute(delete(SignInLink).where(SignInLink.expires_at < utc_now() - timedelta(days=1)))
