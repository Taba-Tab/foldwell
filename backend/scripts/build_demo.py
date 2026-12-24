"""Builds the demo company for today.

python -m scripts.build_demo
"""

from app.core.logs import set_up_logs
from app.services.demo import build_company


def main() -> None:
    set_up_logs()
    company = build_company()
    print(f"The demo company {company.id} is ready.")


if __name__ == "__main__":
    main()
