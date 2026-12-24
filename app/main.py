"""Application factory. The one place that assembles the service."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from anyio import to_thread
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse

from app import __version__
from app.ai.budget import budget
from app.api import approver, audit, dashboard, health, policies, staff, webhook
from app.config import get_settings
from app.core import events, monitor, payouts
from app.core.security import LoginThrottle
from app.db import Database, seed

log = logging.getLogger(__name__)
REQUEST_THREADS = 100
MAX_BODY_BYTES = 8 * 1024 * 1024  # a 5 MB photo as base64, and the message around it


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Connect, load the client's data, finish anything a previous process left open."""
    settings = get_settings()
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is not set")
    # A message waits for a model in a thread of its own. The default of 40 would make the
    # last of 50 customers who write at once wait for somebody else's answer first.
    to_thread.current_default_thread_limiter().total_tokens = REQUEST_THREADS
    db = Database(settings.database_url)
    applied = db.open()
    names = seed.load_everything(db)
    recovered = events.finish_undecided(db)
    application.state.db = db
    application.state.tenants = frozenset(names)
    application.state.brand_names = names
    application.state.login_throttle = LoginThrottle()
    with db.staff(names) as conn:
        spent = conn.execute(
            "SELECT coalesce(sum(coalesce((details->'ai'->>'cost_usd')::numeric, 0)"
            " + coalesce((details->'photo'->>'cost_usd')::numeric, 0)"
            " + coalesce((details->'voice'->>'cost_usd')::numeric, 0)), 0) AS usd FROM decisions"
            " WHERE (decided_at AT TIME ZONE 'Asia/Dhaka')::date ="
            " (now() AT TIME ZONE 'Asia/Dhaka')::date"
        ).fetchone()["usd"]
    budget.start(float(spent))
    payer = payouts.Payouts(db, payouts.Provider(settings.payments_base_url), sorted(names))
    unfinished = payer.recover()
    if unfinished:
        log.warning("%d refund(s) were being paid when the service stopped", unfinished)
    application.state.payouts = payer
    worker = payouts.Worker(payer) if settings.payout_worker else None
    if worker:
        worker.start()
    watcher = None
    if settings.monitor_seconds:
        watcher = monitor.Monitor(db, sorted(names), settings.monitor_seconds)
        watcher.start()
    log.info(
        "Service ready: %d brands, %d migration(s) applied, %d undecided message(s) finished",
        len(names),
        len(applied),
        recovered,
    )
    try:
        yield
    finally:
        if watcher:
            watcher.stop()
        if worker:
            worker.stop()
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
    application.include_router(staff.router)
    application.include_router(audit.router)
    application.include_router(policies.router)
    application.include_router(dashboard.router)

    @application.middleware("http")
    async def refuse_huge_bodies(request: Request, call_next):
        # Caddy holds the same limit for a body that does not say how long it is.
        length = request.headers.get("content-length", "0")
        if not length.isdigit() or int(length) > MAX_BODY_BYTES:
            return JSONResponse({"detail": "The message is too large."}, status_code=413)
        return await call_next(request)

    @application.exception_handler(approver.NotSignedIn)
    def to_sign_in(request: Request, error: approver.NotSignedIn) -> RedirectResponse:
        return RedirectResponse("/login", status_code=303)

    return application


app = create_app()
