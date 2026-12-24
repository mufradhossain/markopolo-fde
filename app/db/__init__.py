"""The database: who connects as what, how the schema is applied, and the scope of a query.

Three kinds of transaction, and nothing else reaches the database:

- `owner()`: the account that owns the schema. Migrations and seeds use it at start-up,
  and the tests use it to look at everything. No request handler may call it.
- `customer(scope)`: one customer at one brand. The transaction states the scope, and
  the row-level security policies in schema/001_init.sql refuse every row outside it.
  The webhook uses only this.
- `staff(tenants)`: an approver, who may see whole brands, but only their own.

Every request connection gives up the owner's rights when it is created (`_demote`), so a
handler that forgot to set a scope would see nothing, not everything.

The model is never called inside any of these transactions: each one is a few short
statements. See app/core/events.py for where the waiting happens.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.core.scope import Scope

log = logging.getLogger(__name__)

SCHEMA_DIR = Path(__file__).resolve().parent / "schema"
# Any constant will do. It only has to be one that nothing else takes an advisory lock on.
SCHEMA_LOCK = 8_421_330_771
# The role request connections run as. It owns nothing; see schema/001_init.sql.
APP_ROLE = "svc"
POOL_TIMEOUT_S = 10.0
CONNECT_TIMEOUT_S = 5.0


def _demote(connection: psycopg.Connection) -> None:
    """Run as `svc` for as long as this connection lives."""
    connection.execute(f"SET ROLE {APP_ROLE}")
    connection.commit()


class Database:
    def __init__(self, url: str) -> None:
        self.url = url
        self._owner: ConnectionPool | None = None
        self._app: ConnectionPool | None = None

    def open(self) -> list[str]:
        """Connect and apply whatever migration is not applied yet. Returns their names."""
        applied = self.migrate()
        connect = {"connect_timeout": CONNECT_TIMEOUT_S, "row_factory": dict_row}
        self._owner = ConnectionPool(self.url, min_size=1, max_size=2, open=False, kwargs=connect)
        self._app = ConnectionPool(
            self.url,
            min_size=1,
            max_size=10,
            open=False,
            timeout=POOL_TIMEOUT_S,
            kwargs=connect,
            configure=_demote,
        )
        self._owner.open()
        self._app.open()
        return applied

    def close(self) -> None:
        if self._owner is not None:
            self._owner.close()
        if self._app is not None:
            self._app.close()
        self._owner = self._app = None

    def migrate(self) -> list[str]:
        """Apply each schema file that is not recorded yet, once, in name order.

        The advisory lock is held for the whole run, so two instances that start together
        cannot both apply the same file. Each file runs in its own transaction together
        with the row that records it: a file that fails half-way leaves nothing behind.
        """
        applied: list[str] = []
        with psycopg.connect(self.url, autocommit=True, connect_timeout=CONNECT_TIMEOUT_S) as conn:
            conn.execute("SELECT pg_advisory_lock(%s)", (SCHEMA_LOCK,))
            try:
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS schema_migrations ("
                    "name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
                )
                done = {name for (name,) in conn.execute("SELECT name FROM schema_migrations")}
                for path in sorted(SCHEMA_DIR.glob("*.sql")):
                    if path.name in done:
                        continue
                    with conn.transaction():
                        conn.execute(path.read_text(encoding="utf-8"))
                        conn.execute(
                            "INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,)
                        )
                    applied.append(path.name)
            finally:
                conn.execute("SELECT pg_advisory_unlock(%s)", (SCHEMA_LOCK,))
        return applied

    # ------------------------------------------------------------------ scopes

    @contextmanager
    def owner(self) -> Iterator[psycopg.Connection]:
        """A transaction with the owner's rights: start-up and tests only."""
        with self._owner.connection() as conn, conn.transaction():
            yield conn

    @contextmanager
    def customer(self, scope: Scope) -> Iterator[psycopg.Connection]:
        """A transaction that can see one customer's rows at one brand, and no others."""
        with self._scoped((scope.tenant,), scope.customer, staff=False) as conn:
            yield conn

    @contextmanager
    def staff(self, tenants: Sequence[str]) -> Iterator[psycopg.Connection]:
        """A transaction that can see whole brands: the approver pages."""
        with self._scoped(tenants, "", staff=True) as conn:
            yield conn

    @contextmanager
    def unscoped(self) -> Iterator[psycopg.Connection]:
        """For the tables that hold no customer data: approver accounts and sessions."""
        with self._app.connection() as conn, conn.transaction():
            yield conn

    @contextmanager
    def _scoped(
        self, tenants: Sequence[str], customer: str, *, staff: bool
    ) -> Iterator[psycopg.Connection]:
        with self._app.connection() as conn, conn.transaction():
            # `set_config(..., true)` is SET LOCAL: the scope ends with the transaction.
            conn.execute(
                "SELECT set_config('app.tenants', %s, true),"
                " set_config('app.customer', %s, true),"
                " set_config('app.staff', %s, true)",
                (",".join(sorted(set(tenants))), customer, "on" if staff else "off"),
            )
            yield conn
