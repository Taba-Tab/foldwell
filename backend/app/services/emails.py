"""Writes an email in the same transaction as the change it reports. A job sends it later.

So there is no order without its email, and no email without its order.
"""

import re
import smtplib
from collections.abc import Iterable
from datetime import datetime
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape
from sqlalchemy import func, select

from app.core.settings import get_settings
from app.jobs.queue import MOST_TRIES, enqueue, handles
from app.models import Email, EmailState, Job, Order
from app.services.context import Context, work_for
from app.services.letters import Letter

# The links in these emails open an account. Nobody but the receiver may read them.
PRIVATE = {"sign_in", "invitation"}

TEMPLATES = Path(__file__).parent.parent / "website" / "templates"
pages = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html"]), undefined=StrictUndefined, trim_blocks=False)


def write(ctx: Context, kind: str, letter: Letter, name: str, address: str, order: Order | None = None) -> Email | None:
    """Puts an email into the outbox. Without an address there is nothing to send, for example before the customer has typed it."""
    if not address:
        return None
    values = {"letter": letter, "greeting": greeting(name, letter.language), "business": ctx.terms.business}
    email = Email(
        workspace_id=ctx.workspace_id,
        kind=kind,
        to_name=name,
        to_address=address,
        subject=letter.subject,
        text_body=pages.get_template("email/letter.txt").render(values).strip() + "\n",
        html_body=pages.get_template("email/letter.html").render(values),
        state=EmailState.WAITING,
        order_id=order.id if order else None,
        created_at=ctx.now,
    )
    ctx.db.add(email)
    ctx.db.flush()
    enqueue(ctx.db, "send_email", ctx.workspace_id, email_id=email.id)
    return email


def last_written(ctx: Context, kind: str, order_ids: Iterable[int]) -> dict[int, datetime]:
    """When the customer of each order last got an email of this kind."""
    rows = select(Email.order_id, func.max(Email.created_at)).where(Email.kind == kind, Email.order_id.in_(order_ids)).group_by(Email.order_id)
    return {order_id: at for order_id, at in ctx.db.execute(rows) if order_id is not None}


def greeting(name: str, language: str) -> str:
    first = f" {name.split()[0]}" if name.strip() else ""
    return f"Hola{first}:" if language == "es" else f"Hello{first},"


class NotSent(RuntimeError):
    """The mail server did not take an email. Says why without the address, because the text of errors goes into the log."""


@handles("send_email")
def send_email(job: Job) -> None:
    """Talks to the mail server outside of any transaction. If the app stops in between, the email leaves twice, but never not at all."""
    with work_for(job.workspace_id) as ctx:
        email = ctx.db.get(Email, (ctx.workspace_id, job.data["email_id"]))
        if email is None or email.state == EmailState.SENT:
            return
        message = _message(email)
    try:
        deliver(message)
    except NotSent:
        if job.tries >= MOST_TRIES:
            with work_for(job.workspace_id) as ctx:
                ctx.db.get_one(Email, (ctx.workspace_id, job.data["email_id"])).state = EmailState.FAILED
        raise
    with work_for(job.workspace_id) as ctx:
        email = ctx.db.get_one(Email, (ctx.workspace_id, job.data["email_id"]))
        email.state, email.sent_at = EmailState.SENT, ctx.now
        if email.kind in PRIVATE and get_settings().email_provider != "outbox":
            # We keep that it was sent, but not the secret in it.
            email.text_body, email.html_body = (re.sub(r"#[\w-]{20,}", "#", body) for body in (email.text_body, email.html_body))


def _message(email: Email) -> EmailMessage:
    message = EmailMessage()
    message["From"], message["Subject"] = get_settings().email_from, email.subject
    message["To"] = formataddr((email.to_name, email.to_address))
    message.set_content(email.text_body)
    message.add_alternative(email.html_body, subtype="html")
    return message


def deliver(message: EmailMessage) -> None:
    """The outbox is the end of the way in the demo. With SMTP the same email really leaves."""
    settings = get_settings()
    if settings.email_provider == "outbox":
        return
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as server:
            if settings.smtp_starttls:
                server.starttls()
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password.get_secret_value())
            server.send_message(message)
    except (OSError, smtplib.SMTPException) as error:
        raise NotSent(_reason(error)) from None


def _reason(error: Exception) -> str:
    match error:
        case smtplib.SMTPRecipientsRefused():
            return f"The mail server refused the receiver, answer {', '.join(str(code) for code, _ in error.recipients.values())}."
        case smtplib.SMTPAuthenticationError():
            return "The mail server refused our user name or password."
        case smtplib.SMTPResponseException():
            return f"The mail server gave the answer {error.smtp_code}."
        case _:
            return f"The mail server could not be reached ({type(error).__name__})."
