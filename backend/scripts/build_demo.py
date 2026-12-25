"""Builds the demo company for today.

python -m scripts.build_demo
"""

from time import perf_counter

from sqlalchemy import func, select

from app.core.logs import set_up_logs
from app.core.settings import get_settings
from app.models import Order
from app.services.context import work_in
from app.services.demo import build_company


def main() -> None:
    set_up_logs()
    if not get_settings().demo_mode:
        print("DEMO_MODE is off. The real company stays as it is.")
        return
    start = perf_counter()
    company = build_company()
    with work_in(company) as ctx:
        states = ctx.db.execute(select(Order.state, func.count()).group_by(Order.state).order_by(Order.state)).all()
    print(f"The demo company {company.id} is ready after {perf_counter() - start:.0f} seconds.")
    print(", ".join(f"{count} {state}" for state, count in states))


if __name__ == "__main__":
    main()
