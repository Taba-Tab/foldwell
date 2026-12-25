"""One backup: the database, all stored files, and the numbers that prove later that a restore is complete.

python -m scripts.backup [folder]

Database and numbers come from the same moment, although the app goes on working. The secrets of the .env file are not in it.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql
from sqlalchemy.engine import URL, make_url

from app.core.clock import utc_now
from app.core.database import Role, address, open_session
from app.core.settings import ROOT, get_settings
from app.models import SystemNote
from app.services.system import BACKUP

KEEP = 14
NAME = re.compile(r"\d{4}-\d{2}-\d{2}_\d{6}")


def tool(name: str) -> str:
    """The programs of PostgreSQL: from FOLDWELL_PG_BIN, from the path, or from the usual folder on Windows."""
    folder = os.environ.get("FOLDWELL_PG_BIN") or shutil.which(name) or r"C:\Program Files\PostgreSQL\17\bin"
    found = shutil.which(name, path=folder) or shutil.which(name)
    if not found:
        raise SystemExit(f"{name} was not found. Set FOLDWELL_PG_BIN to the bin folder of PostgreSQL.")
    return found


def run(name: str, url: URL, *arguments: str) -> None:
    """The password goes through the environment, so it never appears in the list of running programs."""
    where = ["--host", url.host or "127.0.0.1", "--port", str(url.port or 5432), "--username", url.username or ""]
    done = subprocess.run([tool(name), *where, *arguments], env=os.environ | {"PGPASSWORD": url.password or ""}, capture_output=True, text=True, check=False)
    if done.returncode:
        raise SystemExit(f"{name} failed:\n{done.stderr.strip()}")


def connect(url: URL) -> psycopg.Connection:
    return psycopg.connect(host=url.host, port=url.port, dbname=url.database, user=url.username, password=url.password)


def numbers(connection: psycopg.Connection) -> dict[str, Any]:
    """Rows of every table and the sums of the ledger. The restore compares them."""
    tables = [name for (name,) in connection.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename")]
    rows = {name: connection.execute(sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(name))).fetchone() for name in tables}
    ledger = connection.execute("SELECT coalesce(sum(amount), 0)::text, coalesce(sum(abs(amount)), 0)::text FROM ledger_entry").fetchone()
    assert ledger
    return {"rows": {name: row[0] for name, row in rows.items() if row}, "ledger": ledger[0], "ledger_moved": ledger[1]}


def main() -> None:
    started, url = datetime.now(UTC), make_url(address(Role.OWNER))
    home = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / ".backups"
    goal = home / started.strftime("%Y-%m-%d_%H%M%S")
    goal.mkdir(parents=True)

    with connect(url) as connection:
        connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        moment = connection.execute("SELECT pg_export_snapshot()").fetchone()
        assert moment
        run("pg_dump", url, "--format=custom", f"--snapshot={moment[0]}", f"--file={goal / 'database.dump'}", url.database or "")
        facts = numbers(connection)

    # The files come after the database. So every file that the database knows is there, and perhaps one more.
    folder, count = get_settings().files_folder, 0
    with zipfile.ZipFile(goal / "files.zip", "w", zipfile.ZIP_STORED) as box:
        for file in sorted(folder.rglob("*")) if folder.exists() else []:
            if file.is_file():
                box.write(file, file.relative_to(folder).as_posix())
                count += 1
    facts |= {"made_at": started.isoformat(), "files": count}
    (goal / "numbers.json").write_text(json.dumps(facts, indent=2), encoding="utf-8")

    size = sum(file.stat().st_size for file in goal.iterdir()) / 1_000_000
    words = f"{size:.1f} MB, {sum(facts['rows'].values()):,} rows and {count:,} files"
    with open_session(Role.APP) as db, db.begin():
        db.merge(SystemNote(key=BACKUP, value={"words": words}, at=utc_now()))
    for old in sorted(entry for entry in home.iterdir() if entry.is_dir() and NAME.fullmatch(entry.name))[:-KEEP]:
        shutil.rmtree(old)
    print(f"{goal}\n{words}, in {(datetime.now(UTC) - started).total_seconds():.1f} seconds. The newest {KEEP} backups are kept.")


if __name__ == "__main__":
    main()
