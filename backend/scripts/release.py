"""Gets the database ready before the application starts on a server. Running it again changes nothing.

python -m scripts.release
"""

from pathlib import Path

from alembic.config import Config
from sqlalchemy import select

from alembic import command
from app.core.database import Role, forget_engines, open_session
from app.core.settings import get_settings
from app.models import Workspace
from scripts import build_demo, create_roles


def main() -> None:
    create_roles.main()
    config = Config(Path(__file__).resolve().parents[1] / "alembic.ini")
    command.upgrade(config, "head")
    print("The tables are up to date.")
    if not get_settings().demo_mode:
        print("DEMO_MODE is off. Create the company once with scripts.new_company.")
        return
    with open_session(Role.APP) as db:
        found = db.scalar(select(Workspace.id).where(Workspace.is_current))
    if found:
        print("The demo company is there.")
    else:
        build_demo.main()
    forget_engines()


if __name__ == "__main__":
    main()
