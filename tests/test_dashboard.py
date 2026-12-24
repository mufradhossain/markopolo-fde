"""The dashboard says what the audit says, and an alert opens and closes by itself."""

from __future__ import annotations

import pytest
from psycopg.types.json import Json

from app.core import monitor
from tests.test_approver import E01, login, password

BRANDS = ("aurora", "bytekart", "greenleaf")


def decided(db, tenant="aurora", n=1, latency=1000, cost=0.004, ago="1 minute", **ai) -> None:
    details = {"ai": {"cost_usd": cost, "calls": [{"ok": True, "error": ""}], **ai}}
    with db.owner() as conn:
        for _ in range(n):
            conn.execute(
                "INSERT INTO decisions (tenant, customer, event_id, actor, outcome, reason,"
                " latency_ms, details, decided_at) VALUES (%s, 'c', gen_random_uuid()::text,"
                " 'rules', 'answered', 't', %s, %s, now() - %s::interval)",
                (tenant, latency, Json(details), ago),
            )


def pending(db, ago: str) -> int:
    with db.owner() as conn:
        decision = conn.execute(
            "INSERT INTO decisions (tenant, customer, actor, outcome, reason)"
            " VALUES ('aurora', 'c', 't', 't', 't') RETURNING decision_id"
        ).fetchone()["decision_id"]
        return conn.execute(
            "INSERT INTO refund_requests (tenant, customer, order_id, amount_bdt, state, reason,"
            " decision_id, updated_at) VALUES ('aurora', 'c', 'ORD-2001', 6800,"
            " 'pending_approval', 't', %s, now() - %s::interval) RETURNING request_id",
            (decision, ago),
        ).fetchone()["request_id"]


def open_alerts(db) -> dict[str, str]:
    with db.owner() as conn:
        rows = conn.execute("SELECT kind, message FROM alerts WHERE resolved_at IS NULL")
        return {row["kind"]: row["message"] for row in rows}


def test_the_numbers_are_the_audits(client, db) -> None:
    decided(db, n=18, latency=1000, cost=0.004)
    decided(db, n=2, latency=20_000, cost=0.009, calls=[{"ok": False, "error": "timeout"}])
    decided(db, n=1, cost=0.5, ago="25 hours")  # outside the day
    decided(db, "bytekart", n=3)
    pending(db, "10 minutes")
    login(client, "aurora.approver@example.invalid", password())
    data = client.get("/api/dashboard").json()
    assert [brand["tenant"] for brand in data["brands"]] == ["aurora"]
    aurora = data["brands"][0]
    assert aurora["messages"] == 20 and sum(aurora["columns"]) == 20
    assert aurora["cost_per_message_usd"] == pytest.approx((18 * 0.004 + 2 * 0.009) / 20)
    assert aurora["median_ms"] == 1000 and aurora["p95_ms"] > 1000
    assert aurora["failures"]["AI call timed out"] == 2
    assert aurora["pending_approvals"] == 1 and 590 <= aurora["oldest_pending_s"] <= 620
    assert client.get("/api/dashboard?period=week").json()["brands"][0]["messages"] == 21


@pytest.mark.parametrize("period", ["hour", "day", "week"])
def test_the_page_works_with_and_without_messages(client, db, period) -> None:
    login(client, "approver@example.invalid", password())
    empty = client.get(f"/dashboard?period={period}")
    assert empty.status_code == 200 and "No alerts" in empty.text
    decided(db, n=30, latency=11_000, cost=0.02)
    monitor.look(db, BRANDS)
    page = client.get(f"/dashboard?period={period}").text
    assert page.count('class="brand"') == 3
    assert "over the limit $0.005" in page and "Aurora Fashion" in page
    assert "<script" not in page
    assert client.get("/dashboard?period=century").status_code == 422


def test_a_visitor_sees_no_dashboard(client) -> None:
    assert client.get("/dashboard", follow_redirects=False).status_code == 303
    assert client.get("/api/dashboard").status_code == 401


def test_alerts_open_once_and_close_when_the_problem_is_gone(db) -> None:
    decided(db, n=30, latency=12_000, cost=0.006)
    first = monitor.look(db, BRANDS)
    assert {problem.kind for _, problem in first} == {"cost_high", "replies_slow"}
    assert monitor.look(db, BRANDS) == []  # the same problems are not news
    assert set(open_alerts(db)) == {"cost_high", "replies_slow"}
    with db.owner() as conn:
        conn.execute("DELETE FROM decisions")
    monitor.look(db, BRANDS)
    assert open_alerts(db) == {}


def test_a_few_bad_messages_wake_nobody(db) -> None:
    decided(db, n=4, latency=60_000, cost=1.0, calls=[{"ok": False, "error": "timeout"}])
    assert monitor.look(db, BRANDS) == []


@pytest.mark.parametrize(
    ("ai", "kind"),
    [
        ({"calls": [{"ok": False, "error": "timeout"}, {"ok": False, "error": "x"}]}, "ai_down"),
        ({"calls": [{"ok": False, "error": "daily_budget"}]}, "ai_budget"),
        ({"reply_not_used": ["order_id:ORD-1003"]}, "leak_stopped"),
    ],
)
def test_each_kind_of_ai_trouble_is_reported(db, ai, kind) -> None:
    decided(db, n=6, **ai)
    monitor.look(db, BRANDS)
    assert set(open_alerts(db)) == {kind}


def test_a_refund_nobody_decides_on(db) -> None:
    request_id = pending(db, "29 minutes")
    assert monitor.look(db, BRANDS) == []
    with db.owner() as conn:
        conn.execute("UPDATE refund_requests SET updated_at = now() - interval '95 minutes'")
    monitor.look(db, BRANDS)
    assert "1 h 35 min" in open_alerts(db)["approval_waiting"]
    with db.owner() as conn:
        conn.execute(
            "UPDATE refund_requests SET state = 'rejected' WHERE request_id = %s", (request_id,)
        )
    monitor.look(db, BRANDS)
    assert open_alerts(db) == {}


def test_a_mismatch_waits_for_a_person_of_that_brand(client, db) -> None:
    request_id = pending(db, "1 minute")
    with db.owner() as conn:
        alert = conn.execute(
            "INSERT INTO alerts (tenant, kind, message, request_id) VALUES"
            " ('aurora', 'refund_mismatch', 'Two <b>refunds</b>', %s) RETURNING alert_id",
            (request_id,),
        ).fetchone()["alert_id"]
    monitor.look(db, BRANDS)
    login(client, "greenleaf.approver@example.invalid", password())
    client.post(f"/alerts/{alert}/resolve")
    assert "refund_mismatch" in open_alerts(db)
    login(client, "aurora.approver@example.invalid", password())
    page = client.get("/dashboard").text
    assert "Mark as handled" in page and "Two &lt;b&gt;" in page
    client.post(f"/alerts/{alert}/resolve")
    assert open_alerts(db) == {}


def test_real_messages_reach_the_dashboard(client) -> None:
    client.post("/webhook", json=E01)
    login(client, "aurora.approver@example.invalid", password())
    aurora = client.get("/api/dashboard?period=hour").json()["brands"][0]
    assert aurora["messages"] == 1 and aurora["columns"][-1] == 1
    assert aurora["refunds"] == [{"state": "awaiting_photo", "n": 1, "amount_bdt": 6800}]
