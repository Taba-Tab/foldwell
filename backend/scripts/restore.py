"""Puts a backup into a new, empty database and a new, empty folder, and compares every number with the original.

python -m scripts.restore <folder of the backup> <name of the new database> <new folder for the files>

Nothing that exists is ever overwritten. Afterwards two lines in the .env file let the app use the restored company.
"""

import json
import sys
import zipfile
from pathlib import Path
from time import perf_counter

from psycopg import errors, sql
from sqlalchemy.engine import make_url

from app.core.database import Role, address
from scripts.backup import connect, numbers, run


def main() -> None:
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    source, name, folder, started = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]).resolve(), perf_counter()
    if not (source / "numbers.json").exists():
        raise SystemExit(f"{source} is not a backup.")
    if folder.exists() and any(folder.iterdir()):
        raise SystemExit(f"{folder} is not empty. Please choose a new folder.")
    owner = make_url(address(Role.OWNER))
    with connect(owner) as connection:
        connection.autocommit = True
        try:
            connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        except errors.DuplicateDatabase:
            raise SystemExit(f"The database {name} exists already. Please choose a new name.") from None
    goal = owner.set(database=name)
    run("pg_restore", goal, "--exit-on-error", "--single-transaction", f"--dbname={name}", str(source / "database.dump"))

    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(source / "files.zip") as box:
        box.extractall(folder)

    before = json.loads((source / "numbers.json").read_text(encoding="utf-8"))
    with connect(goal) as connection:
        now = numbers(connection)
        keys = [key for (key,) in connection.execute("SELECT storage_key FROM stored_file")]
    lost = [key for key in keys if not (folder / key).exists()]
    wrong = [f"{table}: {before['rows'].get(table)} rows before, {count} now" for table, count in now["rows"].items() if before["rows"].get(table) != count]
    wrong += [f"{key}: {before[key]} before, {now[key]} now" for key in ("ledger", "ledger_moved") if before[key] != now[key]]
    wrong += [f"{len(lost)} files are missing"] if lost else []
    print(
        f"{len(now['rows'])} tables, {sum(now['rows'].values()):,} rows, sum of the ledger {now['ledger']}, {len(keys):,} rows with files, {before['files']:,} files"
    )
    if wrong:
        raise SystemExit("NOT THE SAME:\n" + "\n".join(wrong))
    print(f"Everything is the same as in the backup of {before['made_at']}. It took {perf_counter() - started:.1f} seconds.")
    print(f"To use it, write these two lines into .env and start the app again:\nDATABASE_NAME={name}\nFILES_FOLDER={folder.as_posix()}")


if __name__ == "__main__":
    main()
