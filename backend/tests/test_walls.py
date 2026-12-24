"""The two walls between customers and between copies, tested directly in the database without any help of the app."""

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError, ProgrammingError

from app.core.database import Role, company_session, open_session
from app.models import Base, Customer, LedgerEntry, Order, OrderVersion, Payment, Plan, StoredFile, ThreadMessage, Workspace
from app.services.context import CompanyFacts, work_in
from app.services.files import store
from app.services.orders import order_by_code
from app.services.workspaces import company_tables, delete_ended, end_copy, make_copy, shared_company
from tests.helpers import booked, get_order, pieces_only, saturday, save_plan

COMPANY_TABLES = company_tables()


def two_customers(company: CompanyFacts) -> tuple[Order, Order]:
    with work_in(company) as ctx:
        day = saturday(ctx)
    first = booked(company, pieces_only(day, {"tent-20x20": 1}), "ana@example.com")
    second = booked(company, pieces_only(day, {"tent-20x30": 1}), "ben@example.com")
    with work_in(company) as ctx:
        for code in (first, second):
            store(ctx, b"%PDF-1.7", "contract.pdf", "application/pdf", "customer", order_by_code(ctx, code).id)
            store(ctx, b"%PDF-1.7", "internal.pdf", "application/pdf", "office", order_by_code(ctx, code).id)
    return get_order(company, first), get_order(company, second)


def test_without_a_company_the_app_role_sees_no_row_of_any_table(company: CompanyFacts) -> None:
    booked(company, pieces_only(saturday_of(company), {"heater": 1}))
    with open_session(Role.APP) as db:
        for table in COMPANY_TABLES:
            assert db.execute(text(f"SELECT count(*) FROM {table}")).scalar() == 0, table


def saturday_of(company: CompanyFacts):  # type: ignore[no-untyped-def]
    with work_in(company) as ctx:
        return saturday(ctx)


def test_a_query_without_any_filter_never_returns_rows_of_another_company(company: CompanyFacts) -> None:
    """The second wall alone: these queries forget to ask for the company on purpose."""
    other = make_copy()
    for one in (company, other):
        booked(one, pieces_only(saturday_of(one), {"heater": 1}))
    with company_session(company.id) as db:
        for table in COMPANY_TABLES:
            foreign = db.execute(text(f"SELECT count(*) FROM {table} WHERE workspace_id <> :mine"), {"mine": company.id}).scalar()
            assert foreign == 0, table


def test_the_portal_role_only_sees_the_rows_of_its_own_customer(company: CompanyFacts) -> None:
    ana, ben = two_customers(company)
    with company_session(company.id, Role.PORTAL, ana.customer_id) as db:
        assert db.scalars(select(Order.id)).all() == [ana.id]
        assert db.scalars(select(Customer.id)).all() == [ana.customer_id]
        assert set(db.scalars(select(OrderVersion.order_id))) == set(db.scalars(select(LedgerEntry.order_id))) == {ana.id}
        assert set(db.scalars(select(Payment.order_id))) == {ana.id}
        # The signed contract and the file above, but neither the internal file nor anything of Ben
        assert db.scalars(select(StoredFile.name).order_by(StoredFile.name)).all() == [f"Contract F-{ana.number}, version 1.pdf", "contract.pdf"]
        assert db.get(Order, (company.id, ben.id)) is None


@pytest.mark.parametrize("table", ["member", "setting", "plan", "item", "email", "activity", "job", "login_session", "sign_in_link", "payment_message"])
def test_the_portal_role_cannot_open_tables_of_the_office(company: CompanyFacts, table: str) -> None:
    with pytest.raises(ProgrammingError, match="permission denied"), company_session(company.id, Role.PORTAL, 1) as db:
        db.execute(text(f"SELECT * FROM {table} LIMIT 1"))


def test_the_portal_role_cannot_change_anything_and_writes_only_to_its_own_thread(company: CompanyFacts) -> None:
    ana, ben = two_customers(company)
    with pytest.raises(DBAPIError, match="permission denied"), company_session(company.id, Role.PORTAL, ana.customer_id) as db:
        db.execute(text("UPDATE orders SET guests = 1"))

    def message(order: Order, author: str = "customer") -> ThreadMessage:
        return ThreadMessage(workspace_id=company.id, order_id=order.id, author=author, text="Hello", created_at=order.created_at)

    with company_session(company.id, Role.PORTAL, ana.customer_id) as db:
        db.add(message(ana))
    for bad in (message(ben), message(ana, "office")):
        with pytest.raises(ProgrammingError, match="row-level security"), company_session(company.id, Role.PORTAL, ana.customer_id) as db:
            db.add(bad)


def test_the_database_refuses_a_link_between_two_copies(company: CompanyFacts) -> None:
    other = make_copy()
    with work_in(other) as ctx:
        save_plan(ctx, pieces_only(saturday(ctx), {"heater": 1}))
        foreign_plan = ctx.db.scalars(select(Plan.id)).one()
    code = booked(company, pieces_only(saturday_of(company), {"heater": 1}))
    with pytest.raises(IntegrityError, match="foreign key"), work_in(company) as ctx:
        order_by_code(ctx, code).plan_id = foreign_plan
    with pytest.raises(ProgrammingError, match="row-level security"), work_in(company) as ctx:
        ctx.db.add(Customer(workspace_id=other.id, name="Smuggled", email="x@example.com", created_at=ctx.now))


def test_a_returned_connection_remembers_nothing(company: CompanyFacts) -> None:
    for _ in range(3):
        with work_in(company) as ctx:
            assert ctx.db.scalar(select(func.count()).select_from(Customer)) is not None
        with open_session(Role.APP) as db:
            assert db.execute(text("SELECT coalesce(current_setting('app.workspace_id', true), '')")).scalar() == ""


def test_every_table_with_a_company_has_a_wall() -> None:
    """A new table without row level security makes this test fail."""
    with open_session(Role.OWNER) as db:
        walls = {name: on for name, on in db.execute(text("SELECT relname, relrowsecurity FROM pg_class WHERE relkind = 'r'"))}
    open_on_purpose = {"login_session", "sign_in_link", "payment_message", "job", "simulator_page", "rate_hit", "error_note", "system_note", "proof_run"}
    without = {name for name in Base.metadata.tables if not walls[name]}
    assert without == open_on_purpose


def test_the_roles_that_serve_requests_own_nothing() -> None:
    with open_session(Role.OWNER) as db:
        owners = set(db.scalars(text("SELECT DISTINCT tableowner FROM pg_tables WHERE schemaname = 'public'")))
        powers = db.execute(text("SELECT rolname FROM pg_roles WHERE rolname ~ '_(owner|app|portal|cleaner)$' AND (rolsuper OR rolbypassrls)")).all()
    assert owners == {"foldwell_owner"} and powers == []


# ---------------------------------------------------------------- copies


def test_a_copy_is_complete_and_keeps_all_ids(company: CompanyFacts) -> None:
    source = shared_company()
    assert source
    with company_session(source.id) as here, company_session(company.id) as there:
        for table in COMPANY_TABLES:
            key = "item_id::text || day" if table == "stock_day" else "id"
            query = text(f"SELECT {key} FROM {table} ORDER BY 1")
            assert here.scalars(query).all() == there.scalars(query).all(), table


def test_ended_copies_disappear_completely_and_others_stay(company: CompanyFacts) -> None:
    gone = make_copy()
    booked(gone, pieces_only(saturday_of(gone), {"heater": 1}))
    end_copy(gone.id)
    assert delete_ended() >= 1
    with open_session(Role.OWNER) as db:
        assert db.get(Workspace, gone.id) is None and db.get(Workspace, company.id) is not None
    with company_session(company.id) as db:
        assert db.execute(text("SELECT count(*) FROM item")).scalar() == 46


def test_the_cleaner_can_only_delete_ended_copies(company: CompanyFacts) -> None:
    shared = shared_company()
    assert shared
    with company_session(None, Role.CLEANER) as db:
        for living in (company.id, shared.id):
            for table in ("workspace WHERE id", "item WHERE workspace_id", "ledger_entry WHERE workspace_id"):
                assert db.execute(text(f"DELETE FROM {table} = :id"), {"id": living}).rowcount == 0
