"""The page about the installation, the clean-up, and the first start of a real company."""

import os
import re
import time
from collections.abc import Callable, Iterator

import pytest
from sqlalchemy import select, text, update

from app.adapters.files import get_files
from app.core.clock import utc_now
from app.core.database import Role, open_session
from app.core.errors import AppError
from app.core.settings import ROOT, Settings
from app.jobs import handlers
from app.jobs.queue import HANDLERS
from app.models import ErrorNote, Job, JobState, MemberRole, Order, SystemNote, Workspace
from app.services.context import CompanyFacts, work_in
from app.services.files import delete_lost_files, store
from app.services.new_company import open_company
from app.services.system import BACKUP, KINDS
from app.services.workspaces import shared_company
from tests.web import Someone

URL = "/api/office/system"


@pytest.fixture
def owner(company: CompanyFacts) -> Someone:
    return Someone(company, MemberRole.OWNER)


def part(answer: dict, name: str) -> dict:
    return next(row for row in answer["parts"] if row["name"] == name)


def add_failed(company: CompanyFacts | None) -> int:
    with open_session(Role.APP) as db, db.begin():
        job = Job(
            workspace_id=company.id if company else None, kind="send_email", state=JobState.FAILED, tries=5, last_error="No answer", finished_at=utc_now()
        )
        db.add(job)
        db.flush()
        return job.id


def test_every_job_has_a_name_that_people_understand() -> None:
    assert handlers and set(HANDLERS) == set(KINDS)


def test_the_page_says_that_everything_works(owner: Someone) -> None:
    answer = owner.get(URL)
    assert [row["name"] for row in answer["parts"]][:3] == ["Database", "Background work", "Stock and money"]
    assert part(answer, "Database")["text"].startswith("PostgreSQL 17")
    assert part(answer, "Stock and money")["words"] == "Everything adds up"
    assert part(answer, "Payments")["words"] == "Simulator, no real money"
    assert answer["failed"] == []


def test_only_the_owner_sees_it(company: CompanyFacts) -> None:
    Someone(company, MemberRole.OFFICE).get(URL, 403)
    Someone(company).get(URL, 401)


def test_a_failed_job_starts_again_and_foreign_ones_stay_hidden(company: CompanyFacts, owner: Someone) -> None:
    from app.services.workspaces import make_copy

    own, foreign, nobody = add_failed(company), add_failed(make_copy()), add_failed(None)
    assert [job["id"] for job in owner.get(URL)["failed"]] == [own]
    for other in (foreign, nobody):
        owner.post(f"{URL}/jobs/{other}/again", {}, 409)
    assert owner.post(f"{URL}/jobs/{own}/again", {}, 200)["failed"] == []
    owner.post(f"{URL}/jobs/{own}/again", {}, 409)
    with open_session(Role.APP) as db:
        job = db.get_one(Job, own)
        assert (job.state, job.tries) == (JobState.WAITING, 0)


def test_a_backup_and_an_error_appear(owner: Someone) -> None:
    with open_session(Role.APP) as db, db.begin():
        db.add(SystemNote(key=BACKUP, value={"words": "12 MB, 40 files"}, at=utc_now()))
        db.add(ErrorNote(number="abc12345", method="GET", route="/api/plans/{code}", kind="KeyError"))
    try:
        answer = owner.get(URL)
        assert (part(answer, "Backup")["words"], part(answer, "Backup")["text"]) == ("Made", "12 MB, 40 files")
        assert answer["errors"][0]["number"] == "abc12345"
    finally:
        with open_session(Role.APP) as db, db.begin():
            db.execute(text("DELETE FROM system_note WHERE key = :key"), {"key": BACKUP})


def test_only_old_files_that_nobody_knows_are_deleted(company: CompanyFacts) -> None:
    files = get_files()
    with work_in(company) as ctx:
        known = store(ctx, b"known", "known.pdf", "application/pdf", "office").storage_key
    lost, young = files.save(b"lost", ".pdf"), files.save(b"young", ".pdf")
    stranger = files.folder / "00" / "holiday.pdf"
    stranger.parent.mkdir(exist_ok=True)
    stranger.write_bytes(b"not ours")
    old = time.time() - 3 * 86_400
    for path in (files.folder / known, files.folder / lost, stranger):
        os.utime(path, (old, old))
    delete_lost_files()
    assert files.read(known) == b"known" and files.read(young) == b"young" and stranger.exists()
    with pytest.raises(FileNotFoundError):
        files.read(lost)


# ---------------------------------------------------------------- a real company


@pytest.fixture
def without_demo(set_env: Callable[..., None]) -> Iterator[None]:
    before = shared_company()
    assert before
    set_env(DEMO_MODE="false")
    yield
    with open_session(Role.APP) as db, db.begin():
        db.execute(update(Workspace).where(Workspace.is_current).values(is_current=False, kind="visitor", ends_at=utc_now()))
        db.flush()
        db.execute(update(Workspace).where(Workspace.id == before.id).values(is_current=True, ends_at=None))


def test_a_real_company_starts_empty_with_one_invited_owner(without_demo: None) -> None:
    company, letter = open_company("Rowan Ellis", "rowan@example.com")
    with pytest.raises(AppError, match="has a company already"):
        open_company("Somebody Else", "else@example.com")

    visitor = Someone()
    page = visitor.client.get("/")
    assert page.status_code == 200 and "Concept project" not in page.text and "See it as" not in page.text
    visitor.post("/api/demo/role", {"role": "owner"}, 404)

    found = re.search(r"/office/invitation#([\w-]+)", letter)
    assert found
    owner = Someone()
    owner.post("/api/session/invitation", {"token": found[1], "password": "three yellow folding chairs"}, 200)
    assert owner.get("/api/office/today")["now"] == []
    assert len(owner.get("/api/office/settings")["trucks"]) == 3
    assert [row["name"] for row in owner.get("/api/office/team")["people"]] == ["Rowan Ellis"]
    assert "Demo copies" not in [row["name"] for row in owner.get(URL)["parts"]]
    with work_in(company) as ctx:
        assert ctx.db.scalars(select(Order.id)).all() == []


def test_a_real_company_does_not_start_beside_the_demo() -> None:
    with pytest.raises(AppError, match="DEMO_MODE is on"):
        open_company("Rowan Ellis", "rowan@example.com")


def test_the_example_of_the_settings_is_complete() -> None:
    """Every setting can be found in .env.example, and every line there is a real setting."""
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    named = {found[1].lower() for line in lines if (found := re.match(r"#?([A-Z_]+)=", line))}
    inside = {"allow_test_clock", "ai_timeout_seconds", "frontend_dist", "vite_dev_url", "worker"}  # for tests, development and measuring
    assert named == set(Settings.model_fields) - inside
