"""The application: public website, API and the built browser parts, all from one address."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request, Response
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool

from app.api import bookings, crew, demo, errors, files, help, inquiries, office, payments, plans, portal, proof, session
from app.core.database import Role, open_session
from app.core.errors import not_found
from app.core.gate import Gate
from app.core.logs import set_up_logs
from app.core.settings import get_settings
from app.jobs.worker import Worker
from app.website import home, offer, pages, service, shells
from app.website.files import deliver


@asynccontextmanager
async def life(app: FastAPI) -> AsyncIterator[None]:
    set_up_logs()
    app.state.worker = None
    if get_settings().worker:
        app.state.worker = Worker()
        app.state.worker.start()
    yield
    if app.state.worker:
        await run_in_threadpool(app.state.worker.stop)


app = FastAPI(
    title="Foldwell API",
    version="1.0.0",
    description="Plans, bookings, payments and work of a fictional event rental company. Concept project by TabaTab.",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
    lifespan=life,
)
errors.install(app)
app.add_middleware(Gate)


@app.get("/api/health", tags=["System"])
def health(request: Request) -> dict[str, Any]:
    """For the hosting company: does the app run, and does it reach its database?"""
    with open_session(Role.APP) as db:
        db.execute(text("SELECT 1"))
    worker = request.app.state.worker
    return {"ok": True, "worker": worker.is_alive if worker else None}


ROUTERS = (
    plans.router, plans.items, bookings.router, session.router, portal.router, crew.router, files.router, office.router, payments.router, demo.router,
    inquiries.router, help.router, proof.router,
)  # fmt: skip
for module in ROUTERS:
    app.include_router(module, prefix="/api")


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
def unknown_route(path: str) -> None:
    raise not_found("address")


app.include_router(home.router)
app.include_router(pages.router)
app.include_router(offer.router)
app.include_router(service.router)
app.include_router(shells.router)


@app.get("/{path:path}", include_in_schema=False)
def built_file(path: str, request: Request) -> Response:
    """Scripts, styles and pictures. This route is the last one, so pages always win."""
    found = deliver(request, path)
    if found is None:
        raise not_found("page")
    return found
