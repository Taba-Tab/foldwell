"""Emails leave the company once, in order, and without telling secrets to anybody else."""

import logging
import socket
from collections.abc import Callable, Iterator
from datetime import date, timedelta
from email import message_from_bytes, policy
from email.message import EmailMessage
from typing import Any

import pytest
from aiosmtpd.controller import Controller
from sqlalchemy import select

from app.core.clock import day_text, utc_now
from app.jobs.queue import MOST_TRIES, run_all
from app.models import Email, EmailState, Job, JobState, MemberRole
from app.services import letters
from app.services.context import CompanyFacts, Context, work_in
from app.services.emails import write
from app.services.office_orders import find_or_add_customer
from app.services.sign_in import invite, send_portal_link
from app.services.upkeep import look_after
from tests.helpers import booked, document, get_order, on_day, saturday
from tests.web import Someone, order_id

OUTBOX = "/api/office/outbox"


class MailServer:
    """A real mail server on this computer. It keeps what it gets, or says no."""

    def __init__(self) -> None:
        self.received: list[EmailMessage] = []
        self.answer = "250 OK"

    async def handle_RCPT(self, server: Any, session: Any, envelope: Any, address: str, options: Any) -> str:
        if self.answer.startswith("250"):
            envelope.rcpt_tos.append(address)
        return self.answer

    async def handle_DATA(self, server: Any, session: Any, envelope: Any) -> str:
        self.received.append(message_from_bytes(envelope.content, policy=policy.default))
        return "250 OK"


@pytest.fixture
def mail(set_env: Callable[..., None]) -> Iterator[MailServer]:
    server = MailServer()
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    controller = Controller(server, hostname="127.0.0.1", port=port)
    controller.start()
    set_env(EMAIL_PROVIDER="smtp", EMAIL_FROM="Foldwell <hello@example.com>", SMTP_HOST="127.0.0.1", SMTP_PORT=port, SMTP_STARTTLS="false", SMTP_USER="")
    yield server
    controller.stop()


def write_one(ctx: Context, address: str = "ana@example.com", name: str = "Ana Solís", subject: str = "Hello") -> int:
    email = write(ctx, "message", letters.plain(subject, "The tent is **white**.\n\nSee you soon."), name, address)
    assert email
    return email.id


def emails(company: CompanyFacts) -> list[Email]:
    with work_in(company) as ctx:
        return list(ctx.db.scalars(select(Email).order_by(Email.id)))


def hurry(company: CompanyFacts) -> None:
    """A job that waits for its next try does not wait any more."""
    with work_in(company) as ctx:
        for job in ctx.db.scalars(select(Job).where(Job.workspace_id == company.id, Job.state == JobState.WAITING)):
            job.run_at = utc_now()
    run_all(company.id)


# ---------------------------------------------------------------- the way out


def test_an_email_really_leaves_with_both_forms(company: CompanyFacts, mail: MailServer) -> None:
    with work_in(company) as ctx:
        write_one(ctx)
    run_all(company.id)
    [message] = mail.received
    assert (message["From"], message["Subject"]) == ("Foldwell <hello@example.com>", "Hello")
    assert message["To"].addresses[0].display_name == "Ana Solís" and message["To"].addresses[0].addr_spec == "ana@example.com"
    text, page = message.get_body(("plain",)), message.get_body(("html",))
    assert text and page and "Hello Ana," in text.get_content() and "<html" in page.get_content()
    [email] = emails(company)
    assert email.state == EmailState.SENT and email.sent_at
    # A second run of the same job sends nothing.
    run_all(company.id)
    assert len(mail.received) == 1


def test_a_strange_name_cannot_add_a_receiver(company: CompanyFacts, mail: MailServer) -> None:
    with work_in(company) as ctx:
        write_one(ctx, name='Ana" <eve@example.com>, "x')
    run_all(company.id)
    assert [one.addr_spec for one in mail.received[0]["To"].addresses] == ["ana@example.com"]


def test_a_refused_address_is_tried_again_and_then_shown_to_a_person(company: CompanyFacts, mail: MailServer, caplog: pytest.LogCaptureFixture) -> None:
    mail.answer = "550 No such user"
    with work_in(company) as ctx, caplog.at_level(logging.INFO):
        write_one(ctx, "nobody@example.com", subject="Your receipt")
    office = Someone(company, MemberRole.OFFICE)
    for number in range(1, MOST_TRIES + 1):
        hurry(company)
        assert emails(company)[0].state == (EmailState.WAITING if number < MOST_TRIES else EmailState.FAILED)
    with work_in(company) as ctx:
        [job] = ctx.db.scalars(select(Job).where(Job.workspace_id == company.id))
        assert (job.state, job.last_error) == (JobState.FAILED, "NotSent: The mail server refused the receiver, answer 550.")
    # Neither the log nor the error names the person.
    assert "nobody@example.com" not in caplog.text and "NotSent" in caplog.text

    [task] = [task for task in office.get("/api/office/today")["now"] if task["kind"] == "email"]
    assert (task["title"], task["link"]) == ("An email could not be sent", "/office/outbox?state=failed")
    found = office.get(f"{OUTBOX}?state=failed")
    assert [letter["subject"] for letter in found["letters"]] == ["Your receipt"] and found["failed"] == 1 and found["really_sends"]

    mail.answer = "250 OK"
    office.post(f"{OUTBOX}/{found['letters'][0]['id']}/send")
    office.post(f"{OUTBOX}/{found['letters'][0]['id']}/send", None, 409)
    run_all(company.id)
    assert len(mail.received) == 1 and emails(company)[0].state == EmailState.SENT
    assert not [task for task in office.get("/api/office/today")["now"] if task["kind"] == "email"]
    with work_in(company) as ctx:
        # The same job did it, so nothing is left on the list of failed work.
        assert [job.state for job in ctx.db.scalars(select(Job).where(Job.workspace_id == company.id))] == [JobState.DONE]


def test_a_mail_server_that_is_away_stops_nothing(company: CompanyFacts, set_env: Callable[..., None]) -> None:
    set_env(EMAIL_PROVIDER="smtp", EMAIL_FROM="hello@example.com", SMTP_HOST="127.0.0.1", SMTP_PORT=9, SMTP_STARTTLS="false")
    with work_in(company) as ctx:
        write_one(ctx)
    run_all(company.id)
    with work_in(company) as ctx:
        [job] = ctx.db.scalars(select(Job).where(Job.workspace_id == company.id))
        assert job.state == JobState.WAITING and job.last_error.startswith("NotSent: The mail server could not be reached")
    assert emails(company)[0].state == EmailState.WAITING


# ---------------------------------------------------------------- who may read what


def test_the_office_never_reads_a_link_that_opens_an_account(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        find_or_add_customer(ctx, "Ana Solís", "ana@example.com", "", "")
        invite(ctx, "Second Owner", "second@example.com", MemberRole.OWNER)
        write_one(ctx)
    send_portal_link(company, "ana@example.com")
    office = Someone(company, MemberRole.OFFICE)
    found = {letter["kind"]: letter for letter in office.get(OUTBOX)["letters"]}
    for kind in ("sign_in", "invitation"):
        assert found[kind]["is_private"] and found[kind]["text"] == ""
        office.get(f"{OUTBOX}/{found[kind]['id']}", 404)
        # Not even the owner: an invitation belongs to the person who got it.
        Someone(company, MemberRole.OWNER).get(f"{OUTBOX}/{found[kind]['id']}", 404)
    assert not found["message"]["is_private"] and "The tent is" in found["message"]["text"]
    page = office.get(f"{OUTBOX}/{found['message']['id']}")
    assert "sandbox" in page.headers["content-security-policy"] and "The tent is" in page.text


def test_after_sending_the_secret_is_gone_from_our_copy(company: CompanyFacts, mail: MailServer) -> None:
    with work_in(company) as ctx:
        invite(ctx, "Sol Marek", "sol@example.com", MemberRole.CREW)
    run_all(company.id)
    body = mail.received[0].get_body(("plain",))
    assert body
    link = next(word for word in body.get_content().split() if "/office/invitation#" in word)
    assert len(link.split("#")[1]) > 20
    [email] = emails(company)
    assert "/office/invitation#" in email.text_body and link not in email.text_body and link not in email.html_body
    # The link in the email works all the same.
    assert Someone(company).post("/api/session/invitation", {"token": link.split("#")[1], "password": "seven quiet lanterns"})


def test_the_list_finds_and_filters(company: CompanyFacts) -> None:
    with work_in(company) as ctx:
        for number in range(45):
            write_one(ctx, f"person{number}@example.com", f"Person {number}", f"Letter {number}")
        write(ctx, "reply", letters.reply("Your party", "Yes, we can.", "en"), "Zoë Quist", "zoe@example.com")
    office = Someone(company, MemberRole.OFFICE)
    first = office.get(OUTBOX)
    assert (first["count"], first["pages"], len(first["letters"]), first["letters"][0]["to_name"]) == (46, 2, 40, "Zoë Quist")
    assert first["kinds"] == [["message", "Messages"], ["reply", "Answers from the inbox"]] and not first["really_sends"]
    assert [letter["subject"] for letter in office.get(f"{OUTBOX}?page=2")["letters"]][-1] == "Letter 0"
    assert [letter["to_name"] for letter in office.get(f"{OUTBOX}?text=zoe+quist")["letters"]] == ["Zoë Quist"]
    assert office.get(f"{OUTBOX}?kind=message&text=person12")["count"] == 1
    assert office.get(f"{OUTBOX}?state=waiting")["count"] == 46 and office.get(f"{OUTBOX}?state=sent")["count"] == 0
    office.get(f"{OUTBOX}?state=anything", 422)
    Someone(company, MemberRole.CREW).get(OUTBOX, 403)


# ---------------------------------------------------------------- reminders


def test_one_reminder_a_day_is_enough(company: CompanyFacts) -> None:
    code = booked(company, document(saturday(date.today(), 6)))
    number = order_id(company, code)
    office = Someone(company, MemberRole.OFFICE)
    office.post(f"/api/office/orders/{number}/remind")
    refused = office.post(f"/api/office/orders/{number}/remind", None, 409)
    assert refused["error"]["code"] == "reminded_today" and "One a day is enough." in refused["error"]["message"]
    reminders = [email for email in emails(company) if email.kind == "reminder"]
    assert len(reminders) == 1
    assert office.get(f"/api/office/orders/{number}")["money"]["reminded_at"] == reminders[0].created_at.isoformat()


def test_the_nightly_reminder_waits_when_the_office_was_quicker(company: CompanyFacts) -> None:
    code = booked(company, document(saturday(date.today(), 6)))
    due = get_order(company, code).delivery_day - timedelta(days=7)
    # Two days after the due day the app would write by itself, but this morning somebody in the office has done it.
    late = on_day(company, due + timedelta(days=2), 8 * 60 + 30)
    Someone(late, MemberRole.OFFICE).post(f"/api/office/orders/{order_id(late, code)}/remind")
    look_after(on_day(company, due + timedelta(days=2), 11 * 60))
    assert len([email for email in emails(company) if email.kind == "reminder"]) == 1
    look_after(on_day(company, due + timedelta(days=3), 11 * 60))
    assert len([email for email in emails(company) if email.kind == "reminder"]) == 2
    [task] = [task for task in Someone(company, MemberRole.OFFICE).get("/api/office/today")["now"] if task["kind"] == "money"]
    assert f"reminded on {day_text(due + timedelta(days=3))}." in task["text"] and task["button"] == "Call them"
