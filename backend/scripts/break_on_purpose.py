"""Takes out five protections, one after the other, and looks whether a test notices.

python -m scripts.break_on_purpose [--write]

Every break happens in a copy of the backend in the folder .run, so the real code is never touched. The sixth run uses a
copy without any break and must be green. With --write the results go to docs/proof/broken-on-purpose.md.
"""

import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from time import perf_counter

from app.core.clock import local_day, utc_now
from app.core.settings import ROOT

WORK = ROOT / ".run" / "broken"
PAGE = ROOT / "docs" / "proof" / "broken-on-purpose.md"
TABLES, WALLS = "alembic/versions/0001_tables.py", "alembic/versions/0002_walls.py"

LOCK = ("app/services/stock.py", "        .with_for_update(of=StockDay)\n", "")
RULE = (TABLES, '        sa.CheckConstraint("held + booked + repair <= owned + partner", name=op.f("ck_stock_day_never_more_than_owned")),\n', "")


@dataclass(frozen=True)
class Break:
    name: str
    title: str
    what: str
    test: str
    tests: str
    changes: tuple[tuple[str, str, str], ...] = ()


BREAKS = (
    Break(
        "stock", "The lock and the check constraint of the stock",
        "Bookings read the stock without locking its rows, and the database accepts more than the company owns.",
        "test_two_people_look_at_the_last_tent_at_the_same_moment", "tests/test_stock.py", (LOCK, RULE),
    ),
    Break(
        "looks", "The same, and the second look at the stock while booking",
        "A new booking also looks a second time, right before it writes. By then it holds the row that counts the order numbers, so only one booking gets that "
        "far at a time. This is why the test with 50 new bookings stays green in the first break. Here the second look is gone, too.",
        "test_50_customers_at_once_never_get_more_tents_than_we_own", "tests/test_stock.py",
        (
            LOCK, RULE,
            ("app/services/stock.py", "    if missing:\n        return missing\n    ordered = sorted(keys)", "    ordered = sorted(keys)"),
        ),
    ),
    Break(
        "payment", "The unique payment reference",
        "The ledger accepts two entries with the same reference of the payment provider.",
        "test_two_different_messages_about_the_same_payment_are_counted_once", "tests/test_payments.py",
        (
            ("app/services/ledger.py", '.on_conflict_do_nothing(constraint="uq_ledger_entry_provider_ref")', ""),
            (TABLES, '        sa.UniqueConstraint("workspace_id", "provider_ref", name="uq_ledger_entry_provider_ref"),\n', ""),
        ),
    ),
    Break(
        "wall", "The second wall between customers",
        "The rules of the database for the portal ask for the company only, not for the customer any more.",
        "test_the_portal_role_only_sees_the_rows_of_its_own_customer", "tests/test_walls.py",
        ((WALLS, " AND customer_id = current_customer())", ")"), (WALLS, " AND o.customer_id = current_customer())", ")")),
    ),
    Break(
        "price", "The check of the price on the server",
        "The step to the payment takes the amount that the browser sends.",
        "test_a_price_from_the_browser_never_counts", "tests/test_booking.py",
        (
            ("app/api/bookings.py", "def pay(code: str, browser: SavingVisitor) -> dict[str, str]:", "def pay(code: str, browser: SavingVisitor, wish: dict[str, str] | None = None) -> dict[str, str]:"),
            ("app/api/bookings.py", "start_payment(browser.company, browser.actor, code)", 'start_payment(browser.company, browser.actor, code, (wish or {}).get("amount"))'),
            ("app/services/payments.py", "def start_payment(company: CompanyFacts, actor: Actor, order_code: str) -> str:", "def start_payment(company: CompanyFacts, actor: Actor, order_code: str, sent: str | None = None) -> str:"),
            ("app/services/payments.py", "        amount, purpose = due_now(ctx, order)\n        if order.state", "        amount, purpose = due_now(ctx, order)\n        amount = Decimal(sent) if sent else amount\n        if order.state"),
        ),
    ),
    Break(
        "crew", "The unique number of a crew report",
        "A report that arrives twice is written down twice.",
        "test_a_delivery_that_is_sent_twice_counts_once", "tests/test_road.py",
        (
            ("app/services/crew.py", '.on_conflict_do_nothing(constraint="uq_crew_action_key")', ""),
            (TABLES, '        sa.UniqueConstraint("workspace_id", "key", name="uq_crew_action_key"),\n', ""),
        ),
    ),
    Break("control", "Nothing", "The same copy without any change.", "", "tests/test_stock.py tests/test_payments.py tests/test_walls.py tests/test_booking.py tests/test_road.py"),
)  # fmt: skip


@dataclass(frozen=True)
class Result:
    broken: Break
    failed: dict[str, str]
    summary: str


def run(broken: Break) -> Result:
    home = WORK / broken.name / "backend"
    shutil.copytree(ROOT / "backend", home, ignore=shutil.ignore_patterns(".venv", "__pycache__", ".*_cache", ".hypothesis"))
    for name, old, new in broken.changes:
        file = home / name
        text = file.read_text(encoding="utf-8")
        if text.count(old) != 1:
            raise SystemExit(f"{broken.name}: this text is not exactly once in {name}:\n{old}")
        file.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
    environment = {key: value for key, value in os.environ.items() if not key.startswith(("PYTEST", "FOLDWELL_TEST"))} | secrets() | {"COLUMNS": "400"}
    command = [
        sys.executable,
        "-m",
        "pytest",
        *broken.tests.split(),
        "-n",
        "3",
        "--dist",
        "worksteal",
        "--tb=line",
        "-p",
        "no:cacheprovider",
        "--color=no",
        "-rf",
    ]
    done = subprocess.run(command, cwd=home, env=environment, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    failed = dict(re.findall(r"^FAILED \S+?::(\S+)(?: - (.*))?$", done.stdout, re.MULTILINE))
    last = [line for line in done.stdout.splitlines() if re.search(r"\d+ (passed|failed)", line)]
    if not last:
        raise SystemExit(f"{broken.name}: pytest did not run.\n{done.stdout[-2000:]}\n{done.stderr[-1000:]}")
    return Result(broken, failed, last[-1].strip("= "))


def secrets() -> dict[str, str]:
    """The copies have no .env file. The addresses of the databases go through the environment and are never printed."""
    lines = (ROOT / ".env").read_text(encoding="ascii").splitlines()
    return dict(line.split("=", 1) for line in lines if line.startswith(("DATABASE_", "SECRET_KEY=")))


def page(results: list[Result]) -> str:
    parts = [
        "# Broken on purpose",
        "A test is only worth something when it fails at the right moment. So five protections were taken out, one after the other, in a copy of the "
        f"backend, and the tests ran again. Last run: {local_day(utc_now()).isoformat()}, with `python -m scripts.break_on_purpose --write`.",
    ]
    numbers = ("1", "1b", "2", "3", "4", "5")
    for number, result in zip(numbers, results[:-1], strict=True):
        broken = result.broken
        others = [name for name in result.failed if name != broken.test]
        parts += [
            f"## {number}. {broken.title}",
            broken.what,
            f"- Noticed by: `{broken.test}`\n- What it said: `{result.failed[broken.test][:260].replace('`', '')}`\n"
            + (f"- Also failed: {', '.join(f'`{name}`' for name in others)}\n" if others else "")
            + f"- `{broken.tests}`: {result.summary}",
        ]
    parts += [
        "## Only one of the two protections of the stock",
        "The lock and the check constraint belong together. With only one of them gone, nobody gets a tent that does not exist. Two tests of the normal suite "
        "take out one of them each: `test_with_only_the_lock_gone_50_customers_still_cannot_overbook` and "
        "`test_with_only_the_check_constraint_gone_50_customers_still_cannot_overbook`.",
        "## Everything in its place",
        f"The same five files of tests in a copy without any change: {results[-1].summary}.",
    ]
    return "\n\n".join(parts) + "\n"


def main() -> None:
    started = perf_counter()
    shutil.rmtree(WORK, ignore_errors=True)
    with ThreadPoolExecutor(3) as crowd:
        results = list(crowd.map(run, BREAKS))
    shutil.rmtree(WORK, ignore_errors=True)
    unnoticed = [result.broken.name for result in results[:-1] if result.broken.test not in result.failed]
    for result in results:
        print(f"{result.broken.name:8} {result.summary}")
        for name, words in result.failed.items():
            print(f"         {'NOTICED' if name == result.broken.test else 'also   '} {name}: {words[:200]}")
    if unnoticed or results[-1].failed:
        raise SystemExit(f"Not noticed: {unnoticed}. Failed without a break: {list(results[-1].failed)}")
    if "--write" in sys.argv:
        PAGE.parent.mkdir(parents=True, exist_ok=True)
        PAGE.write_text(page(results), encoding="utf-8", newline="\n")
    print(f"Every break was noticed. {perf_counter() - started:.0f} seconds.")


if __name__ == "__main__":
    main()
