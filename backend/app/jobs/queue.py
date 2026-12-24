"""Background work as rows in PostgreSQL. A job is written in the same transaction as the change that needs it."""

from collections.abc import Callable
from datetime import datetime, timedelta
from threading import Event
from typing import Any
from uuid import UUID

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.core.clock import utc_now
from app.core.database import Role, open_session
from app.core.errors import CompanyGone
from app.core.logs import log, request_number
from app.models import Job, JobState, Workspace, WorkspaceKind

MOST_TRIES = 5
# A job that has run for so long belongs to a process that was stopped. Another worker may take it.
LOST_AFTER = timedelta(minutes=5)
# Rings when a request has written a job, so that the worker does not wait for its next round.
bell = Event()

Handler = Callable[[Job], None]
HANDLERS: dict[str, Handler] = {}


def handles(kind: str) -> Callable[[Handler], Handler]:
    def add(handler: Handler) -> Handler:
        HANDLERS[kind] = handler
        return handler

    return add


def enqueue(db: Session, kind: str, workspace_id: UUID | None = None, run_at: datetime | None = None, **data: Any) -> None:
    db.add(Job(kind=kind, workspace_id=workspace_id, data=data, run_at=run_at or utc_now()))
    db.info["rings_bell"] = True


def pause(tries: int) -> timedelta:
    """Growing pauses between the tries: 10 seconds, 1 minute, 6 minutes, 36 minutes."""
    return timedelta(seconds=10 * 6 ** (tries - 1))


def take(db: Session, workspace_id: UUID | None = None) -> Job | None:
    """The next job that is due. SKIP LOCKED lets several workers look at the same time without waiting."""
    now = utc_now()
    waiting = select(Job).where(Job.state == JobState.WAITING, Job.run_at <= now)
    if workspace_id:
        waiting = waiting.where(Job.workspace_id == workspace_id)
    else:
        # A demo company that is still being built runs its own jobs, because its clock jumps from day to day.
        in_work = select(Workspace.id).where(Workspace.kind == WorkspaceKind.DEMO, Workspace.is_current.is_(False))
        waiting = waiting.where(or_(Job.workspace_id.is_(None), Job.workspace_id.not_in(in_work)))
    job = db.scalar(waiting.order_by(Job.run_at, Job.id).limit(1).with_for_update(skip_locked=True))
    if job:
        job.state, job.tries, job.started_at = JobState.RUNNING, job.tries + 1, now
    return job


def run_one(workspace_id: UUID | None = None) -> bool:
    """Takes and runs one job. The result is saved separately, so a job that fails is never forgotten."""
    with open_session(Role.APP) as db:
        with db.begin():
            job = take(db, workspace_id)
        if job is None:
            return False
        request_number.set(f"job-{job.id}")
        problem = ""
        try:
            HANDLERS[job.kind](job)
        except CompanyGone:
            log.info("Job %s has no company any more", job.kind)
        except Exception as error:
            problem = f"{type(error).__name__}: {error}"[:500]
            log.exception("Job %s failed in try %s", job.kind, job.tries)
        with db.begin():
            finish(db, job, problem)
    return True


def finish(db: Session, job: Job, problem: str) -> None:
    now = utc_now()
    values: dict[str, Any] = {"state": JobState.DONE, "finished_at": now, "last_error": ""}
    if problem:
        gives_up = job.tries >= MOST_TRIES
        values = {"state": JobState.FAILED if gives_up else JobState.WAITING, "last_error": problem, "finished_at": now if gives_up else None}
        values["run_at"] = now if gives_up else now + pause(job.tries)
    db.execute(update(Job).where(Job.id == job.id).values(**values))


def run_all(workspace_id: UUID | None = None, most: int = 1000) -> int:
    """Runs everything that is due. Used by tests, by the proof page and by the script that builds the demo."""
    done = 0
    while done < most and run_one(workspace_id):
        done += 1
    return done


def rescue_lost() -> int:
    """After a crash, jobs that were running wait again. All of them are safe to run twice."""
    with open_session(Role.APP) as db, db.begin():
        lost = update(Job).where(Job.state == JobState.RUNNING, Job.started_at < utc_now() - LOST_AFTER).values(state=JobState.WAITING)
        return db.execute(lost).rowcount  # type: ignore[attr-defined, no-any-return]


def try_again(db: Session, job_id: int) -> bool:
    """The button on the system page: a failed job starts from the beginning."""
    again = update(Job).where(Job.id == job_id, Job.state == JobState.FAILED).values(state=JobState.WAITING, tries=0, run_at=utc_now())
    db.info["rings_bell"] = True
    return bool(db.execute(again).rowcount)  # type: ignore[attr-defined]
