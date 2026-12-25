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
            rights = connection.exec_driver_sql(
                "SELECT rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb FROM pg_roles WHERE rolname = %s", (url.username,)
            ).scalar()
            if rights:
                raise SystemExit(f"The role {url.username} has more rights than it needs. Take them away, or drop it and run this again.")
            # A new role has no special rights. Only a superuser may write NOSUPERUSER into ALTER, and a host does not give us one.
            command = sql.SQL("{} ROLE {} LOGIN PASSWORD {}").format(
                sql.SQL("CREATE" if rights is None else "ALTER"), sql.Identifier(url.username or ""), sql.Literal(url.password)
            )
            connection.connection.cursor().execute(command)
            print(f"Role {url.username} is ready.")
    owner.dispose()


if __name__ == "__main__":
    main()
