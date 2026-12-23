"""Health endpoints."""

from fastapi import APIRouter
from pydantic import BaseModel

from app import __version__

router = APIRouter(tags=["health"])


class Health(BaseModel):
    status: str
    version: str


@router.get("/health", summary="Is the process running?")
async def health() -> Health:
    """Liveness only.

    This must not depend on the database or on any other service. A slow dependency
    must never make a healthy process look dead to the thing that restarts it.
    """
    return Health(status="ok", version=__version__)
