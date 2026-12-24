"""Starts the application for the browser tests: own database, fresh demo company, port 8056, high limits.

python -m scripts.e2e_server
"""

import os
import shutil
from pathlib import Path

import uvicorn

PORT = int(os.environ.get("E2E_PORT", "8056"))
DATABASE = "foldwell_e2e"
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


def main() -> None:
    from alembic.config import Config

    from alembic import command
    from app.core.database import Role, address
    from app.services.demo import build_company

    if not address(Role.OWNER).endswith("_e2e"):
        raise SystemExit("Browser tests only run on a database whose name ends with _e2e.")
    shutil.rmtree(FILES, ignore_errors=True)
    FILES.mkdir(parents=True)
    config = Config(str(ROOT / "backend" / "alembic.ini"))
    config.attributes["quiet"] = True
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    build_company()
    uvicorn.run("app.main:app", host="127.0.0.1", port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
