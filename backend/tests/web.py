"""Browsers for tests: each one has its own cookie, sends the headers of a real browser and sits in one company."""

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.security import cookie_name
from app.jobs.queue import run_all
from app.main import app
from app.models import Member, MemberRole, Plan
from app.schemas.plans import PlanDocument
from app.services.context import CompanyFacts, work_in
from app.services.orders import order_by_code
from app.services.sessions import start_session


class Someone:
    """A person in front of a browser. Without a role and a customer it is a visitor of the website."""

    def __init__(self, company: CompanyFacts | None = None, role: MemberRole | None = None, customer_id: int | None = None, member_id: int | None = None):
        self.client = TestClient(app, base_url="http://testserver", raise_server_exceptions=False, follow_redirects=False)
        self.client.headers["Origin"] = "http://testserver"
        self.company = company
        if company:
            if role and member_id is None:
                with work_in(company) as ctx:
                    member_id = ctx.db.scalars(select(Member.id).where(Member.role == role).order_by(Member.id)).first()
            browser = start_session(company, member_id=member_id, customer_id=customer_id)
            self.client.cookies.set(cookie_name(), browser.new_token)
            self.client.headers["X-CSRF-Token"] = browser.csrf_token

    def ask(self, method: str, path: str, data: Any = None, status: int | tuple[int, ...] = (200, 201, 202), **more: Any) -> Any:
        """Sends a request and checks the status. Returns the JSON of the answer."""
        response = self.client.request(method, path, json=data, **more)
        wanted = (status,) if isinstance(status, int) else status
        assert response.status_code in wanted, f"{method} {path}: {response.status_code} {response.text[:600]}"
        if response.headers.get("X-CSRF-Token"):
            self.client.headers["X-CSRF-Token"] = response.headers["X-CSRF-Token"]
        return response.json() if response.headers.get("content-type", "").startswith("application/json") else response

    def get(self, path: str, status: int | tuple[int, ...] = 200) -> Any:
        return self.ask("GET", path, status=status)

    def post(self, path: str, data: Any = None, status: int | tuple[int, ...] = (200, 201, 202), **more: Any) -> Any:
        return self.ask("POST", path, data, status, **more)

    def put(self, path: str, data: Any = None, status: int | tuple[int, ...] = 200) -> Any:
        return self.ask("PUT", path, data, status)


def customer_of(company: CompanyFacts, order_code: str) -> Someone:
    with work_in(company) as ctx:
        customer_id = order_by_code(ctx, order_code).customer_id
    return Someone(company, customer_id=customer_id)


def order_id(company: CompanyFacts, order_code: str) -> int:
    with work_in(company) as ctx:
        return order_by_code(ctx, order_code).id


def saved_plan(company: CompanyFacts, plan: PlanDocument) -> str:
    with work_in(company) as ctx:
        row = Plan(workspace_id=ctx.workspace_id, code=f"plan{ctx.now.timestamp():.6f}".replace(".", "x"), name="Test", document=plan.stored())
        ctx.db.add(row)
        ctx.db.flush()
        return row.code


def work(company: CompanyFacts) -> None:
    """Lets the background jobs of this company run now."""
    run_all(company.id)
