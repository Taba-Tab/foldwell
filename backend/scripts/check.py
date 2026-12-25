"""Compares the numbers of the company that must say the same: stock with orders, lines with totals, and the ledger with payments. Changes nothing.

python -m scripts.check
"""

from app.services.checks import differences
from app.services.context import work_in
from app.services.workspaces import shared_company


def main() -> None:
    company = shared_company()
    if company is None:
        raise SystemExit("There is no company in this database yet.")
    with work_in(company) as ctx:
        wrong = differences(ctx)
    if wrong:
        raise SystemExit("These numbers do not say the same:\n" + "\n".join(wrong))
    print("Stock, orders, prices and payments say the same.")


if __name__ == "__main__":
    main()
