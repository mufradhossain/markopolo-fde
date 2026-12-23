"""Application factory. The one place that assembles the service."""

from fastapi import FastAPI

from app import __version__
from app.api import health
from app.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    local = settings.environment == "local"

    application = FastAPI(
        title="Markopolo FDE support service",
        version=__version__,
        # The interactive docs are a development convenience, not part of the product.
        docs_url="/docs" if local else None,
        redoc_url=None,
        openapi_url="/openapi.json" if local else None,
    )
    application.include_router(health.router)
    return application


app = create_app()
