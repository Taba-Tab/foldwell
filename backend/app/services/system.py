"""How the installation itself is doing: database, background work, emails, payments, backup and errors."""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from time import perf_counter
from typing import Any, Literal

from sqlalchemy import func, or_, select, text

from app.adapters.payments.base import API_VERSION
from app.core.clock import utc_now
from app.core.errors import AppError
from app.core.settings import get_settings
from app.jobs import queue
from app.models import Email, EmailState, ErrorNote, Job, JobState, SystemNote, Workspace, WorkspaceKind
from app.services import assistant
from app.services.checks import differences
from app.services.context import Context

BACKUP = "backup"
BACKUP_TOO_OLD = timedelta(days=2)
SHOWN = 20
KINDS = {
    "send_email": "Send an email", "read_message": "Read a message", "answer_question": "Answer a question",
    "simulator_send": "Payment message of the simulator",
    "payment_message": "Work on a payment", "send_refund": "Send money back",
}  # fmt: skip


@dataclass(frozen=True, slots=True)
class Part:
    name: str
    tone: Literal["ok", "wait", "act", "off"]
    words: str
    text: str = ""


def _database(ctx: Context) -> Part:
    start = perf_counter()
    ctx.db.execute(text("SELECT 1"))
    took = (perf_counter() - start) * 1000
    version, size = ctx.db.execute(text("SELECT current_setting('server_version'), pg_size_pretty(pg_database_size(current_database()))")).one()
    return Part("Database", "ok", "Works", f"PostgreSQL {version.split()[0]}, {size}, answers in {max(took, 1):.0f} ms")


def _worker(ctx: Context, is_alive: bool | None) -> Part:
    waiting = ctx.db.scalar(select(func.count()).where(Job.workspace_id == ctx.workspace_id, Job.state.in_((JobState.WAITING, JobState.RUNNING)))) or 0
    jobs = "No job is waiting" if waiting == 0 else "1 job is waiting" if waiting == 1 else f"{waiting} jobs are waiting"
    if is_alive is None:
        return Part("Background work", "wait", "Switched off here", f"{jobs}. WORKER is off in the settings of the server.")
    return Part("Background work", "ok" if is_alive else "act", "Works" if is_alive else "Stands still", jobs if is_alive else f"{jobs}. Restart the app.")


def _emails(ctx: Context) -> Part:
    failed = ctx.db.scalar(select(func.count()).where(Email.state == EmailState.FAILED)) or 0
    settings = get_settings()
    way = f"Sent through {settings.smtp_host}" if settings.email_provider == "smtp" else "Kept inside of the app, nothing leaves it"
    return Part("Emails", "act" if failed else "ok", f"{failed} did not arrive" if failed else "Works", way)


def _payments() -> Part:
    is_stripe = get_settings().payment_provider == "stripe"
    return Part("Payments", "ok", "Stripe, test mode" if is_stripe else "Simulator, no real money", f"Messages of version {API_VERSION}")


def _assistant() -> Part:
    facts = assistant.state()
    if facts["state"] == "off":
        return Part("Assistant", "off", "Simple rules", "No outside model is connected, so it costs nothing.")
    words = {"ok": "Works", "warning": "Close to the limit", "stopped": "Limit reached, simple rules answer"}[facts["state"]]
    return Part("Assistant", "ok" if facts["state"] == "ok" else "act", words, f"{facts['model']}, ${facts['spent']} of ${facts['limit']} this month")


def _backup(ctx: Context) -> Part:
    note = ctx.db.get(SystemNote, BACKUP)
    if note is None:
        return Part("Backup", "wait", "None yet", "scripts/backup.ps1 makes one. docs/runbook.md explains how to run it every night.")
    is_old = utc_now() - note.at > BACKUP_TOO_OLD
    return Part("Backup", "act" if is_old else "ok", "Too old" if is_old else "Made", str(note.value.get("words", "")))


def _copies(ctx: Context) -> Iterator[Part]:
    settings = get_settings()
    if settings.demo_mode:
        living = ctx.db.scalar(select(func.count()).where(Workspace.kind == WorkspaceKind.VISITOR, Workspace.ends_at > utc_now())) or 0
        full = living >= settings.demo_copies_total
        yield Part("Demo copies", "act" if full else "ok", f"{living} of {settings.demo_copies_total}", f"A copy lives for {settings.demo_copy_hours} hours.")


def _numbers(ctx: Context) -> Part:
    wrong = differences(ctx)
    if wrong:
        return Part("Stock and money", "act", f"{len(wrong)} do not match", "; ".join(wrong[:3]))
    return Part("Stock and money", "ok", "Everything adds up", "Every stock day, every order and every payment was compared just now.")


def overview(ctx: Context, worker: bool | None) -> dict[str, Any]:
    parts = [_database(ctx), _worker(ctx, worker), _numbers(ctx), _emails(ctx), _payments(), _assistant(), _backup(ctx), *_copies(ctx)]
    failed = ctx.db.scalars(select(Job).where(_ours(ctx), Job.state == JobState.FAILED).order_by(Job.id.desc()).limit(SHOWN)).all()
    errors = ctx.db.scalars(select(ErrorNote).order_by(ErrorNote.id.desc()).limit(SHOWN)).all()
    note = ctx.db.get(SystemNote, BACKUP)
    return {
        "parts": [{"name": part.name, "tone": part.tone, "words": part.words, "text": part.text} for part in parts],
        "backup_at": note.at.isoformat() if note else None,
        "failed": [
            {"id": job.id, "name": KINDS.get(job.kind, job.kind), "at": _iso(job.finished_at), "tries": job.tries, "reason": job.last_error} for job in failed
        ],
        "errors": [{"number": row.number, "at": row.at.isoformat(), "method": row.method, "route": row.route, "kind": row.kind} for row in errors],
    }


def _iso(moment: datetime | None) -> str | None:
    return moment.isoformat() if moment else None


def _ours(ctx: Context) -> Any:
    """Jobs lie outside of the company walls, so the company is named here. Jobs of nobody belong to the installation, never to a demo copy."""
    own = Job.workspace_id == ctx.workspace_id
    return own if get_settings().demo_mode else or_(own, Job.workspace_id.is_(None))


def run_again(ctx: Context, job_id: int) -> None:
    job = ctx.db.scalar(select(Job).where(_ours(ctx), Job.id == job_id))
    if job is None or not queue.try_again(ctx.db, job.id):
        raise AppError(409, "not_failed", "This job is not waiting for a new start any more.")
    ctx.record("setting", None, f"job started again: {KINDS.get(job.kind, job.kind).lower()}", "", "")
