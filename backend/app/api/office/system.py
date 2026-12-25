"""Is everything running? For the owner and for whoever looks after the server."""

from typing import Any

from fastapi import APIRouter, Request

from app.api.deps import OwnerRead, OwnerWrite
from app.services import system

router = APIRouter(prefix="/system")


def _worker(request: Request) -> bool | None:
    worker = getattr(request.app.state, "worker", None)
    return worker.is_alive if worker else None


@router.get("")
def read_system(ctx: OwnerRead, request: Request) -> dict[str, Any]:
    return system.overview(ctx, _worker(request))


@router.post("/jobs/{job_id}/again")
def run_again(job_id: int, ctx: OwnerWrite, request: Request) -> dict[str, Any]:
    system.run_again(ctx, job_id)
    return system.overview(ctx, _worker(request))
