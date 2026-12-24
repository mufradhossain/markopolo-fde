"""Shared test setup: a real PostgreSQL database, reset before every test.

The service is built around the database's own rules (row-level security, unique
constraints, guarded updates), so tests run against the real thing rather than a stand-in.
The database comes from DATABASE_URL: Docker Compose gives tests the `postgres` service,
CI gives them a service container. Every test starts with the client's cleaned orders and
no messages, decisions or sessions.
"""

from __future__ import annotations

from collections.abc import Iterator

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import conninfo, sql

from app.config import get_settings
from app.core.security import hash_password, verify_password
from app.db import Database, seed

# Everything a test may change. Brands, policy versions and approver accounts stay: they
# are seeded once and never edited (a policy change is a new version, not an update).
MUTABLE_TABLES = (
    "actions",
    "decisions",
    "events",
    "conversations",
    "refund_requests",
    "handovers",
    "sessions",
    "orders",
    "order_loads",
)


@pytest.fixture(scope="session", autouse=True)
def test_database() -> None:
    """Create the test database, and refuse to run against any other: tests empty tables."""
    url = get_settings().database_url
    if not url:
        return
    name = conninfo.conninfo_to_dict(url).get("dbname", "")
    if "_test" not in name:
        pytest.exit(f"refusing to empty {name!r}: the name must contain '_test'", returncode=3)
    with psycopg.connect(conninfo.make_conninfo(url, dbname="postgres"), autocommit=True) as conn:
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone():
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))


@pytest.fixture
def db() -> Iterator[Database]:
    settings = get_settings()
    if not settings.database_url:
        pytest.skip("DATABASE_URL is not set; these tests need PostgreSQL")
    database = Database(settings.database_url)
    database.open()
    yield database
    database.close()


_PASSWORD_SYNCED: set[tuple[str, str]] = set()


@pytest.fixture(autouse=True)
def fresh_database(db: Database) -> Iterator[None]:
    """Empty the mutable tables and load the client's data again, before each test."""
    with db.owner() as conn:
        conn.execute("DELETE FROM policy_versions WHERE version > 1")
        conn.execute(f"TRUNCATE {', '.join(MUTABLE_TABLES)} RESTART IDENTITY CASCADE")
    # Loads the orders; also makes sure the approver accounts exist and are active.
    seed.load_everything(db)
    with db.owner() as conn:
        # Remove accounts a test may have added, so the seeded people are the only ones left.
        conn.execute(
            "DELETE FROM approvers WHERE email NOT IN ("
            "'aurora.approver@example.invalid', 'bytekart.approver@example.invalid',"
            " 'greenleaf.approver@example.invalid', 'approver@example.invalid')"
        )
        conn.execute("UPDATE approvers SET is_active = true")

    # A local database may have been seeded with another APPROVER_SEED_PASSWORD. Bring the
    # accounts in line with the test environment once per process, so login tests are exact.
    password = get_settings().approver_seed_password
    key = (get_settings().database_url, password)
    if password and key not in _PASSWORD_SYNCED:
        with db.owner() as conn:
            row = conn.execute(
                "SELECT password_hash FROM approvers WHERE email = 'approver@example.invalid'"
            ).fetchone()
            if row is None or not verify_password(password, row["password_hash"]):
                digest = hash_password(password)
                conn.execute("UPDATE approvers SET password_hash = %s", (digest,))
        _PASSWORD_SYNCED.add(key)
    yield


@pytest.fixture
def client() -> Iterator[TestClient]:
    from app.main import create_app

    with TestClient(create_app()) as test_client:
        yield test_client
