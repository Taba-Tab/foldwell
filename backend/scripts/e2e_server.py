"""Starts the application for the browser tests: own database, fresh demo company, port 8056, high limits.

python -m scripts.e2e_server
"""

import os
import shutil
from hashlib import sha256
from pathlib import Path

import uvicorn

PORT = int(os.environ.get("E2E_PORT", "8056"))
DATABASE = "foldwell_e2e"
NOTE = "e2e_built_from"
ROOT = Path(__file__).resolve().parents[2]
FILES = ROOT / ".run" / "e2e-files"

os.environ |= {
    "DATABASE_NAME": DATABASE, "FILES_FOLDER": str(FILES), "SITE_URL": f"http://127.0.0.1:{PORT}",
    "ALLOWED_ORIGINS": f'["http://127.0.0.1:{PORT}", "http://localhost:{PORT}"]',
    "PAYMENT_PROVIDER": "simulator", "AI_PROVIDER": "rules", "EMAIL_PROVIDER": "outbox", "DEMO_MODE": "true", "ALLOW_TEST_CLOCK": "true",
    "DEMO_COPIES_TOTAL": "5000", "DEMO_COPIES_PER_VISITOR": "5000", "LOG_LEVEL": "WARNING",
}  # fmt: skip
os.environ |= {
    f"LIMIT_{name}": "100000"
    for name in ("SIGN_INS", "LINKS", "MESSAGES", "PLANS", "SAVED_PLANS", "BOOKINGS", "UPLOADS", "QUESTIONS", "PROOF_RUNS", "PROOF_RUNS_TOTAL")
}


def fingerprint() -> str:
    """The demo company depends on the day and on the code that builds it."""
    from app.core.clock import local_day, utc_now

    digest = sha256(local_day(utc_now()).isoformat().encode())
    folders = ("app/adapters", "app/core", "app/data", "app/documents", "app/domain", "app/jobs", "app/models", "app/schemas", "app/services", "alembic")
    for file in sorted(file for folder in folders for file in (ROOT / "backend" / folder).rglob("*.*") if file.suffix != ".pyc"):
        digest.update(file.read_bytes())
    return digest.hexdigest()


def is_built() -> bool:
    """Building takes half a minute. The company of an earlier run is used again as long as nothing has changed. Old copies go."""
    from sqlalchemy import update
    from sqlalchemy.exc import DBAPIError

    from app.core.clock import utc_now
    from app.core.database import Role, open_session
    from app.models import SystemNote, Workspace
    from app.services.workspaces import COPIES, delete_ended

    try:
        with open_session(Role.APP) as db, db.begin():
            note = db.get(SystemNote, NOTE)
            if note is None or note.value != {"code": fingerprint()} or not FILES.exists():
                return False
            db.execute(update(Workspace).where(Workspace.kind.in_(COPIES)).values(ends_at=utc_now()))
        delete_ended()
        return True
    except DBAPIError:
        return False


def main() -> None:
    from alembic.config import Config
    from sqlalchemy import text

    from alembic import command
    from app.core.clock import utc_now
    from app.core.database import Role, address, open_session
    from app.models import SystemNote
    from app.services.demo import build_company

    if not address(Role.OWNER).endswith("_e2e"):
        raise SystemExit("Browser tests only run on a database whose name ends with _e2e.")
    if not is_built():
        shutil.rmtree(FILES, ignore_errors=True)
        FILES.mkdir(parents=True)
        config = Config(str(ROOT / "backend" / "alembic.ini"))
        config.attributes["quiet"] = True
        with open_session(Role.OWNER) as db, db.begin():  # works even when a migration was changed since the last run
            db.execute(text("DROP SCHEMA public CASCADE"))
            db.execute(text("CREATE SCHEMA public"))
        command.upgrade(config, "head")
        build_company()
        with open_session(Role.APP) as db, db.begin():
            db.add(SystemNote(key=NOTE, value={"code": fingerprint()}, at=utc_now()))
    uvicorn.run("app.main:app", host="127.0.0.1", port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
