from fastapi.testclient import TestClient

from app import __version__
from app.config import get_settings
from app.main import app, create_app


def test_health_reports_ok():
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_interactive_docs_are_off_unless_the_environment_is_local(monkeypatch):
    """The docs are a development convenience. On the server they must not exist."""
    monkeypatch.setenv("ENVIRONMENT", "production")
    get_settings.cache_clear()

    try:
        production_app = create_app()
    finally:
        monkeypatch.delenv("ENVIRONMENT")
        get_settings.cache_clear()

    assert production_app.docs_url is None
    assert production_app.openapi_url is None
