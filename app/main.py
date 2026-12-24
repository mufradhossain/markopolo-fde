"""Application factory. The one place that assembles the service."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import __version__
from app.api import approver, health, webhook
from app.config import get_settings
from app.core import events
from app.core.security import LoginThrottle
from app.db import Database, seed

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Connect, load the client's data, finish anything a previous process left open."""
    settings = get_settings()
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is not set")
    db = Database(settings.database_url)
    applied = db.open()
    names = seed.load_everything(db)
    recovered = events.finish_undecided(db)
    application.state.db = db
    application.state.tenants = frozenset(names)
    application.state.login_throttle = LoginThrottle()
    log.info(
        "Service ready: %d brands, %d migration(s) applied, %d undecided message(s) finished",
        len(names),
        len(applied),
        recovered,
    )
    try:
        yield
    finally:
        db.close()
        application.state.db = None


def create_app() -> FastAPI:
    settings = get_settings()
    local = settings.environment == "local"

    application = FastAPI(
        title="Markopolo FDE support service",
        version=__version__,
        lifespan=lifespan,
        # The interactive docs are a development convenience, not part of the product.
        docs_url="/docs" if local else None,
        redoc_url=None,
        openapi_url="/openapi.json" if local else None,
    )
    application.include_router(health.router)
    application.include_router(webhook.router)
    application.include_router(approver.router)
    return application


app = create_app()
