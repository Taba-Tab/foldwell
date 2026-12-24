"""Creates the three database roles that serve requests, with the passwords from the settings.

python -m scripts.create_roles

The owner role must be allowed to create roles. Run it once before the first migration, on this computer and on a server.
"""

from psycopg import sql
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from app.core.database import Role, address


def main() -> None:
    owner = create_engine(address(Role.OWNER))
    with owner.begin() as connection:
        for role in (Role.APP, Role.PORTAL, Role.CLEANER):
            url = make_url(address(role))
            known = connection.exec_driver_sql("SELECT 1 FROM pg_roles WHERE rolname = %s", (url.username,)).scalar()
            command = sql.SQL("{} ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD {}").format(
                sql.SQL("ALTER" if known else "CREATE"), sql.Identifier(url.username or ""), sql.Literal(url.password)
            )
            connection.connection.cursor().execute(command)
            print(f"Role {url.username} is ready.")
    owner.dispose()


if __name__ == "__main__":
    main()
