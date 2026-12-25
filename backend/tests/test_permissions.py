"""Who may use which route. The table below was written by a person, and the running app has to agree with it, route by route."""

from collections.abc import Iterable, Iterator
from typing import Any

import pytest

from app.api.deps import Access, Needs
from app.main import app
from app.models import MemberRole
from app.services.context import CompanyFacts, work_in
from tests.helpers import book, document, saturday
from tests.web import Someone, customer_of

# No person stands behind these: a health check, signed payment messages, and the answers for unknown addresses.
WITHOUT_PERSON = """
GET /api/health · POST /api/payments/messages/{provider} · GET /robots.txt · GET /{path:path}
GET /api/{path:path} · POST /api/{path:path} · PUT /api/{path:path} · PATCH /api/{path:path} · DELETE /api/{path:path}
"""
PUBLIC = """
POST /api/plans/draw · POST /api/plans/price · POST /api/plans/guests · POST /api/plans/pdf · GET /api/plans/{code} · POST /api/plans
PUT /api/plans/{code} · GET /api/catalog · GET /api/availability
POST /api/bookings · GET /api/bookings/{code} · POST /api/bookings/{code}/details · POST /api/bookings/{code}/sign
POST /api/bookings/{code}/pay · POST /api/bookings/{code}/check · POST /api/bookings/{code}/cancel
GET /api/session · POST /api/session/login · POST /api/session/logout · POST /api/session/invitation
POST /api/portal/link · POST /api/portal/link/check · POST /api/portal/session
GET /api/files/{file_id} · POST /api/inquiries · POST /api/help · GET /api/help/{code} · GET /api/proof · POST /api/proof/{scenario}
POST /api/demo/start · POST /api/demo/role · POST /api/demo/reset · POST /api/demo/clock · GET /api/demo/tour · POST /api/demo/tour
GET /api/demo/letters · GET /api/demo/letters/{letter_id}
GET / · GET /tour · GET /proof · GET /rentals · GET /rentals/{group} · GET /rentals/{group}/{slug} · GET /event-ideas · GET /event-ideas/{slug}
GET /areas · GET /areas/{slug} · GET /how-it-works · GET /prices-and-terms · GET /questions · GET /questions/{slug} · POST /questions
GET /contact · POST /contact · GET /privacy · GET /about-this-project · GET /sitemap.xml · GET /plan · GET /plan/{code}
GET /quote/{code} · GET /booking/{code} · GET /booking/{code}/thank-you · GET /mailbox · GET /test-payment/{reference} · POST /test-payment/{reference}
GET /portal · GET /portal/{path:path} · GET /office · GET /office/{path:path} · GET /crew · GET /crew/{path:path}
GET /crew-worker.js · GET /crew/kept-page
"""
CUSTOMER = """
GET /api/portal/events · GET /api/portal/events/{order_id} · GET /api/portal/events/{order_id}/documents/{name}
POST /api/portal/events/{order_id}/look · POST /api/portal/events/{order_id}/messages · POST /api/portal/events/{order_id}/changes
POST /api/portal/events/{order_id}/pay · POST /api/portal/events/{order_id}/cancel · POST /api/portal/events/{order_id}/damages/{damage_id}
GET /api/portal/files/{file_id}
"""
CREW = """
GET /api/crew/day · GET /api/crew/stops/{stop_id}/setup-plan.pdf · GET /api/crew/files/{file_id} · POST /api/crew/actions · POST /api/crew/photos
"""
OFFICE = """
GET /api/office/today · POST /api/office/points/{point_id}/solve · GET /api/office/files/{file_id}
GET /api/office/inbox · POST /api/office/inbox · GET /api/office/inbox/{inquiry_id} · POST /api/office/inbox/{inquiry_id}/read
PUT /api/office/inbox/{inquiry_id}/facts/{name} · POST /api/office/inbox/{inquiry_id}/reply · POST /api/office/inbox/{inquiry_id}/close
POST /api/office/inbox/{inquiry_id}/open
GET /api/office/orders · POST /api/office/orders · POST /api/office/orders/look · GET /api/office/orders/{order_id}
GET /api/office/orders/{order_id}/versions/{number} · GET /api/office/orders/{order_id}/documents/{name} · POST /api/office/orders/{order_id}/look
POST /api/office/orders/{order_id}/plan · POST /api/office/orders/{order_id}/changes/{change_id} · POST /api/office/orders/{order_id}/contact
POST /api/office/orders/{order_id}/hold · POST /api/office/orders/{order_id}/cancel · POST /api/office/orders/{order_id}/refund
POST /api/office/orders/{order_id}/book-again · POST /api/office/orders/{order_id}/send-back · POST /api/office/orders/{order_id}/remind
POST /api/office/orders/{order_id}/messages · POST /api/office/orders/{order_id}/seen · POST /api/office/orders/{order_id}/notes
POST /api/office/orders/{order_id}/counts · POST /api/office/orders/{order_id}/all-back · POST /api/office/orders/{order_id}/damages/{damage_id}
POST /api/office/orders/{order_id}/close · POST /api/office/returns/photos
GET /api/office/stock · GET /api/office/stock/{code}/{day} · POST /api/office/stock/{code}/owned · POST /api/office/stock/{code}/changes
POST /api/office/stock/changes/{change_id}/end
GET /api/office/trucks · POST /api/office/trucks/stops/{stop_id} · GET /api/office/trucks/stops/{stop_id}/fits · POST /api/office/trucks/trips
GET /api/office/trucks/trips/{trip_id}/load-list.pdf
GET /api/office/catalog · GET /api/office/catalog/items/{code} · GET /api/office/guide
GET /api/office/customers · GET /api/office/customers/{customer_id} · PUT /api/office/customers/{customer_id}
GET /api/office/outbox · GET /api/office/outbox/{letter_id} · POST /api/office/outbox/{letter_id}/send
"""
OWNER = """
GET /api/office/catalog/choices · PUT /api/office/catalog/groups/{code} · POST /api/office/catalog/items · PUT /api/office/catalog/items/{code}
DELETE /api/office/catalog/items/{code} · POST /api/office/catalog/items/{code}/active · POST /api/office/catalog/items/{code}/picture
GET /api/office/guide/choices · GET /api/office/guide/{article_id} · POST /api/office/guide · PUT /api/office/guide/{article_id}
DELETE /api/office/guide/{article_id} · POST /preview/article
GET /api/office/imports · POST /api/office/imports · GET /api/office/imports/{batch_id} · PUT /api/office/imports/{batch_id}/columns
POST /api/office/imports/{batch_id}/run · POST /api/office/imports/{batch_id}/undo · POST /api/office/exports/{name} · GET /api/office/reports
GET /api/office/website · GET /api/office/website/pages/{key:path} · PUT /api/office/website/pages/{key:path}
GET /api/office/website/history/{key:path} · DELETE /api/office/website/drafts/{key:path} · PUT /api/office/website/addresses/{key:path}
GET /api/office/settings · PUT /api/office/settings · POST /api/office/settings/look · POST /api/office/settings/towns
PUT /api/office/settings/towns/{town_id} · POST /api/office/settings/trucks · PUT /api/office/settings/trucks/{truck_id}
GET /api/office/team · POST /api/office/team · PUT /api/office/team/{member_id} · POST /api/office/team/{member_id}/link
GET /api/office/system · POST /api/office/system/jobs/{job_id}/again · GET /api/office/activity
GET /api/office/assistant · GET /api/office/assistant/questions · POST /api/office/assistant/questions/{question_id}/teach
POST /api/office/assistant/questions/{question_id}/put-away · POST /api/office/uploads
"""
TABLE: dict[str, Access | None] = {
    route.strip(): access
    for access, text in zip((None, *Access), (WITHOUT_PERSON, PUBLIC, CUSTOMER, CREW, OFFICE, OWNER), strict=True)
    for line in text.strip().splitlines()
    for route in line.split("·")
}  # fmt: skip

# Plain HTML forms. They work without a script and so without our second secret.
FORMS = {"POST /questions", "POST /contact", "POST /preview/article", "POST /test-payment/{reference}"}
# Who gets through. Everybody else is asked to sign in, or hears that the role does not include this.
PEOPLE = ("visitor", "customer", "crew", "office", "owner")
THROUGH: dict[Access, set[str]] = {
    Access.PUBLIC: set(PEOPLE), Access.CUSTOMER: {"customer"}, Access.CREW: {"crew"}, Access.OFFICE: {"office", "owner"}, Access.OWNER: {"owner"},
}  # fmt: skip


def all_routes(routes: Iterable[Any] = tuple(app.routes)) -> Iterator[tuple[str, Any]]:
    for route in routes:
        if hasattr(route, "effective_candidates"):
            yield from all_routes(route.effective_candidates())
        elif getattr(route, "dependant", None) is not None:
            for method in route.methods:
                yield f"{method} {route.path}", route


def checks_of(dependant: Any) -> Iterator[Needs]:
    for part in dependant.dependencies:
        if isinstance(part.call, Needs):
            yield part.call
        yield from checks_of(part)


ROUTES = dict(all_routes())
WITH_PERSON = [route for route, access in TABLE.items() if access is not None]


def address(route: str) -> tuple[str, str]:
    method, path = route.split(" ", 1)
    for name, value in {"{provider}": "simulator", "{day}": "2027-06-26", "{name}": "invoice.pdf", "{number}": "1", "{scenario}": "nothing"}.items():
        path = path.replace(name, value)
    for part in path.split("/"):
        if part.startswith("{"):
            path = path.replace(part, "999999" if part.endswith("_id}") else "nothing")
    return method, path


def test_the_table_names_every_route_and_no_other() -> None:
    assert set(TABLE) == set(ROUTES)


def test_every_route_asks_for_what_the_table_says() -> None:
    for name, route in ROUTES.items():
        assert {check.access for check in checks_of(route.dependant)} == ({TABLE[name]} if TABLE[name] else set()), name


@pytest.mark.parametrize("person", PEOPLE)
def test_every_route_with_every_role(company: CompanyFacts, person: str) -> None:
    """Real requests with ids that do not exist and an empty body. The right people get "not found" or a hint, never a broken page."""
    customer_id = None
    if person == "customer":
        with work_in(company) as ctx:
            plan = document(saturday(ctx))
        customer_id = customer_of(company, book(company, plan)).get("/api/session")["customer_id"]
    wrong = []
    for route in WITH_PERSON:
        if route in ("POST /api/session/logout", "POST /api/demo/reset", "POST /api/demo/role", "POST /api/demo/start"):
            continue  # they change who sits here, and have tests of their own
        browser = Someone(company, MemberRole(person) if person in set(MemberRole) else None, customer_id)
        method, path = address(route)
        got = browser.client.request(method, path, json=None if method == "GET" else {}).status_code
        access = TABLE[route]
        assert access
        if person in THROUGH[access]:
            is_fine = got < 500 and got not in (401, 403)
        else:
            is_fine = got == (401 if person in ("visitor", "customer") or access == Access.CUSTOMER else 403)
        if not is_fine:
            wrong.append(f"{person}: {route} answers {got}")
    assert wrong == []


def test_no_change_without_our_second_secret_or_from_another_website(company: CompanyFacts) -> None:
    for route in WITH_PERSON:
        method, path = address(route)
        if method == "GET":
            continue
        browser = Someone(company, MemberRole.OWNER)
        browser.client.headers["Origin"] = "https://elsewhere.example"
        assert browser.client.request(method, path, json={}).json()["error"]["code"] == "wrong_origin", route
        browser.client.headers["Origin"] = "http://testserver"
        del browser.client.headers["X-CSRF-Token"]
        if route not in FORMS:
            answer = browser.client.request(method, path, json={})
            assert (answer.status_code, answer.json()["error"]["code"]) == (403, "csrf"), route


def test_an_unknown_address_is_not_found(company: CompanyFacts) -> None:
    owner = Someone(company, MemberRole.OWNER)
    assert owner.get("/api/nothing", 404)["error"]["code"] == "not_found"
    owner.ask("DELETE", "/api/office/orders/1", status=(404, 405))
