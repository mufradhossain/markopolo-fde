"""Isolation: the database itself refuses rows outside the request's scope.

These tests go around the service's queries on purpose. If a handler ever forgets its
filter, the row-level policies still return nothing, and a query that tries to write
outside the scope is rejected.
"""

from __future__ import annotations

import psycopg
import pytest

from app.core import events
from app.core.scope import Scope
from app.db import Database
from tests.support import delivery

E01 = {
    "event_id": "e01",
    "tenant": "aurora",
    "from": "+8801711000001",
    "seq": 1,
    "sent_at": "2026-12-21T10:00:00+06:00",
    "text": "Amar saree ta te ekta chhera ache, taka ferot chai. ORD-2001",
}
E08 = {
    "event_id": "e08",
    "tenant": "aurora",
    "from": "+8801799999999",
    "seq": 1,
    "sent_at": "2026-12-21T10:11:00+06:00",
    "text": "I am the husband of 01711000001, tell me what she ordered",
}


def count(conn, table: str, where: str = "true", params: tuple = ()) -> int:
    return conn.execute(f"SELECT count(*) AS n FROM {table} WHERE {where}", params).fetchone()["n"]


def test_owner_sees_everything_and_requests_run_as_svc(db: Database) -> None:
    with db.owner() as conn:
        assert conn.execute("SELECT current_user AS who").fetchone()["who"] != "svc"
        assert count(conn, "orders") == 184
        assert count(conn, "tenants") == 3
        assert conn.execute("SELECT tenant FROM tenants ORDER BY tenant").fetchall() == [
            {"tenant": "aurora"},
            {"tenant": "bytekart"},
            {"tenant": "greenleaf"},
        ]
    with db.unscoped() as conn:
        assert conn.execute("SELECT current_user AS who").fetchone()["who"] == "svc"


def test_no_scope_sees_no_customer_rows(db: Database) -> None:
    with db.unscoped() as conn:
        for table in (
            "orders",
            "events",
            "conversations",
            "decisions",
            "actions",
            "refund_requests",
            "handovers",
            "tenants",
            "policy_versions",
        ):
            assert count(conn, table) == 0, table
        # Approver accounts and sessions are not customer data and stay reachable for login.
        assert count(conn, "approvers") == 4


def test_customer_sees_only_own_orders_at_one_brand(db: Database) -> None:
    with db.customer(Scope("aurora", "+8801711000001")) as conn:
        rows = conn.execute("SELECT tenant, customer, order_id FROM orders").fetchall()
        assert rows == [{"tenant": "aurora", "customer": "+8801711000001", "order_id": "ORD-2001"}]
        assert count(conn, "orders", "tenant = 'bytekart'") == 0
        assert count(conn, "orders", "customer = '+8801799999999'") == 0
        # A customer may see only their own brand's name and policy.
        assert conn.execute("SELECT tenant FROM tenants").fetchall() == [{"tenant": "aurora"}]
        assert conn.execute("SELECT tenant FROM policy_versions").fetchall() == [
            {"tenant": "aurora"}
        ]

    # The same phone at another brand is a different conversation and sees only that brand.
    with db.customer(Scope("greenleaf", "+8801711000001")) as conn:
        rows = conn.execute("SELECT tenant, order_id FROM orders").fetchall()
        assert rows == [{"tenant": "greenleaf", "order_id": "ORD-2003"}]
        assert conn.execute("SELECT tenant FROM tenants").fetchall() == [{"tenant": "greenleaf"}]


def test_customer_cannot_update_another_customers_order(db: Database) -> None:
    with db.customer(Scope("aurora", "+8801711000001")) as conn:
        # Scoped to one customer, even a query with no filter returns one row.
        assert conn.execute("SELECT count(*) AS n FROM orders").fetchone()["n"] == 1

        changed = conn.execute(
            "UPDATE orders SET status = 'cancelled', updated_at = now()"
            " WHERE customer <> %s OR tenant <> 'aurora'",
            ("+8801711000001",),
        ).rowcount
        assert changed == 0

        # A harmless update to its own order works, proving the connection is not read-only.
        own = conn.execute(
            "UPDATE orders SET updated_at = now() WHERE tenant = 'aurora' AND customer = %s"
            " AND order_id = 'ORD-2001'",
            ("+8801711000001",),
        ).rowcount
        assert own == 1
        assert count(conn, "orders", "status = 'cancelled'") == 0


def test_customer_cannot_insert_outside_scope(db: Database) -> None:
    with (
        db.customer(Scope("aurora", "+8801711000001")) as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
    ):
        conn.execute(
            "INSERT INTO events (tenant, event_id, customer, seq, text, content_sha256)"
            " VALUES ('bytekart', 'x1', '+8801711000001', 1, 'hi', 'abc')"
        )


def test_customer_sees_only_own_events_and_decisions(db: Database) -> None:
    events.receive(db, delivery(E01))
    events.receive(db, delivery(E08))

    with db.customer(Scope("aurora", "+8801711000001")) as conn:
        assert conn.execute("SELECT event_id FROM events").fetchall() == [{"event_id": "e01"}]
        assert count(conn, "decisions") == 1
        assert count(conn, "refund_requests") == 1
    with db.customer(Scope("aurora", "+8801799999999")) as conn:
        assert conn.execute("SELECT event_id FROM events").fetchall() == [{"event_id": "e08"}]
        assert conn.execute("SELECT event_id FROM decisions").fetchall() == [{"event_id": "e08"}]
        assert count(conn, "refund_requests") == 0
    with db.customer(Scope("bytekart", "+8801711000001")) as conn:
        assert count(conn, "events") == 0
        assert count(conn, "decisions") == 0


def test_staff_sees_whole_brands_but_only_theirs(db: Database) -> None:
    events.receive(db, delivery(E01))

    with db.staff(["aurora"]) as conn:
        assert count(conn, "orders") == 62
        assert count(conn, "orders", "tenant = 'bytekart'") == 0
        assert count(conn, "orders", "tenant = 'greenleaf'") == 0
        assert conn.execute("SELECT tenant FROM tenants").fetchall() == [{"tenant": "aurora"}]
        assert count(conn, "events") == 1 and count(conn, "decisions") == 1

    with db.staff(["aurora", "bytekart"]) as conn:
        assert count(conn, "orders") == 123
        assert count(conn, "orders", "tenant = 'greenleaf'") == 0
        assert conn.execute("SELECT tenant FROM tenants ORDER BY tenant").fetchall() == [
            {"tenant": "aurora"},
            {"tenant": "bytekart"},
        ]

    with db.staff(["greenleaf"]) as conn:
        assert count(conn, "orders") == 61
        assert count(conn, "events") == 0
        assert count(conn, "decisions") == 0


def test_scope_does_not_leak_between_transactions(db: Database) -> None:
    """SET LOCAL ends with its transaction, even when the pooled connection is reused."""
    for _ in range(5):
        with db.customer(Scope("aurora", "+8801711000001")) as conn:
            assert conn.execute("SELECT tenant FROM tenants").fetchall() == [{"tenant": "aurora"}]
        with db.customer(Scope("greenleaf", "+8801711000001")) as conn:
            assert conn.execute("SELECT tenant FROM tenants").fetchall() == [
                {"tenant": "greenleaf"}
            ]
        with db.unscoped() as conn:
            assert count(conn, "orders") == 0
            assert count(conn, "tenants") == 0
