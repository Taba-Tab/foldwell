"""Opens a real company in an empty database. DEMO_MODE has to be false.

python -m scripts.new_company "Name of the owner" owner@example.com
"""

import sys

from app.core.errors import AppError
from app.core.settings import get_settings
from app.services.new_company import open_company


def main() -> None:
    if len(sys.argv) != 3 or "@" not in sys.argv[2]:
        sys.exit('Usage: python -m scripts.new_company "Name of the owner" owner@example.com')
    try:
        _, letter = open_company(sys.argv[1], sys.argv[2])
    except AppError as problem:
        sys.exit(problem.message)
    print("The company is open. Items, towns, prices, texts and trucks hold start values that the owner can change.")
    if get_settings().email_provider == "smtp":
        print(f"The invitation goes to {sys.argv[2]} as soon as the app runs.")
    else:
        print(f"No mail server is connected, so this is the invitation:\n\n{letter}")


if __name__ == "__main__":
    main()
