"""Writes an email in the same transaction as the change it reports. A job sends it later.

So there is no order without its email, and no email without its order.
"""

import smtplib
from email.message import EmailMessage
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from app.core.settings import get_settings
from app.jobs.queue import enqueue, handles
from app.models import Email, EmailState, Job, Order
from app.services.context import Context, work_for
from app.services.letters import Letter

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


def greeting(name: str, language: str) -> str:
    first = f" {name.split()[0]}" if name.strip() else ""
    return f"Hola{first}:" if language == "es" else f"Hello{first},"


@handles("send_email")
def send_email(job: Job) -> None:
    with work_for(job.workspace_id) as ctx:
        email = ctx.db.get(Email, (ctx.workspace_id, job.data["email_id"]))
        if email and email.state != EmailState.SENT:
            deliver(email)
            email.state, email.sent_at = EmailState.SENT, ctx.now


def deliver(email: Email) -> None:
    """The outbox is the end of the way in the demo. With SMTP the same email really leaves."""
    settings = get_settings()
    if settings.email_provider == "outbox":
        return
    message = EmailMessage()
    message["From"], message["Subject"] = settings.email_from, email.subject
    message["To"] = f"{email.to_name} <{email.to_address}>" if email.to_name else email.to_address
    message.set_content(email.text_body)
    message.add_alternative(email.html_body, subtype="html")
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as server:
        if settings.smtp_starttls:
            server.starttls()
        if settings.smtp_user:
            server.login(settings.smtp_user, settings.smtp_password.get_secret_value())
        server.send_message(message)
