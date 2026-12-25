"""The background worker. It runs as a thread inside the app, and a second process would be safe too."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from threading import Event, Thread
from time import monotonic

from sqlalchemy import delete, event
from sqlalchemy.orm import Session

from app.adapters.payments.simulator import close_old_pages
from app.core.clock import utc_now
from app.core.database import Role, open_session
from app.core.limits import forget_old_hits
from app.core.logs import log
from app.jobs import handlers as handlers  # tells the queue who does which job
from app.jobs.queue import bell, rescue_lost, run_all
from app.models import ErrorNote, Job, JobState, ProofRun, SimulatorPage
from app.services.demo import keep_fresh
from app.services.files import delete_lost_files
from app.services.sessions import forget_old_sessions
from app.services.sign_in import forget_old_links
from app.services.upkeep import look_after_all
from app.services.workspaces import delete_ended

ROUND = 2.0  # seconds between two looks when nobody rings the bell


@event.listens_for(Session, "after_commit")
def ring(session: Session) -> None:
    """A request has saved a new job. The worker starts at once instead of waiting for its next round."""
    if session.info.pop("rings_bell", False):
        bell.set()


@dataclass
class Chore:
    """Something the worker does again and again."""

    every: float
    work: Callable[[], object]
    last: float = field(default=-1e9)


def clean_up() -> None:
    now = utc_now()
    forget_old_hits()
    forget_old_sessions(now)
    forget_old_links()
    with open_session(Role.APP) as db, db.begin():
        db.execute(delete(Job).where(Job.state == JobState.DONE, Job.finished_at < now - timedelta(days=2)))
        db.execute(delete(SimulatorPage).where(SimulatorPage.created_at < now - timedelta(days=9)))
        db.execute(delete(ProofRun).where(ProofRun.at < now - timedelta(days=90)))
        db.execute(delete(ErrorNote).where(ErrorNote.at < now - timedelta(days=90)))


CHORES = [
    Chore(15, close_old_pages), Chore(60, keep_fresh), Chore(60, delete_ended), Chore(60, rescue_lost), Chore(600, clean_up), Chore(1800, look_after_all),
    Chore(21_600, delete_lost_files),
]  # fmt: skip


class Worker:
    def __init__(self) -> None:
        self.stopping = Event()
        self.last_round = monotonic()
        self.thread = Thread(target=self.run, name="worker", daemon=True)

    def start(self) -> None:
        self.thread.start()

    def stop(self) -> None:
        self.stopping.set()
        bell.set()
        self.thread.join(timeout=10)

    @property
    def is_alive(self) -> bool:
        """A round can take minutes while a new demo company is built on a small server."""
        return self.thread.is_alive() and monotonic() - self.last_round < 300

    def run(self) -> None:
        while not self.stopping.is_set():
            bell.wait(timeout=ROUND)
            bell.clear()
            if self.stopping.is_set():
                return
            try:
                self.round()
            except Exception:
                # Most likely the database is away. The next round tries again, so the app recovers without a restart.
                log.exception("The worker had a problem")
                self.stopping.wait(ROUND)

    def round(self) -> None:
        run_all(most=200)
        for chore in CHORES:
            if monotonic() - chore.last > chore.every:
                chore.last = monotonic()
                chore.work()
        self.last_round = monotonic()
