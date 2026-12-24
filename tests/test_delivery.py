"""Delivery under failure: duplicates in parallel, a gap, a stale message, a crash."""

from __future__ import annotations

import threading
import time

from app.core import events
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


def test_fifty_concurrent_copies_of_one_event_decide_once(db: Database) -> None:
    inbound = delivery(E01)
    results: list[events.Decision] = []
    errors: list[BaseException] = []
    copies = 50
    barrier = threading.Barrier(copies)

    def send() -> None:
        try:
            barrier.wait(timeout=10)
            results.append(events.receive(db, inbound))
        except BaseException as error:  # noqa: BLE001 - reported below
            errors.append(error)

    workers = [threading.Thread(target=send) for _ in range(copies)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(timeout=30)
        assert not worker.is_alive()

    assert not errors
    assert len(results) == copies
    assert {result.decision_id for result in results} == {results[0].decision_id}
    assert {result.reply for result in results} == {results[0].reply}
    assert sum(not result.duplicate for result in results) == 1

    with db.owner() as conn:
        assert conn.execute("SELECT count(*) AS n FROM events").fetchone()["n"] == 1
        assert conn.execute("SELECT count(*) AS n FROM decisions").fetchone()["n"] == 1
        assert conn.execute("SELECT count(*) AS n FROM actions").fetchone()["n"] == 1
        assert conn.execute("SELECT count(*) AS n FROM refund_requests").fetchone()["n"] == 1


def test_out_of_order_cancel_that_would_be_allowed_waits_its_turn(
    db: Database, monkeypatch
) -> None:
    """Seq 2 (a cancel that would succeed) arrives before seq 1; nothing moves until order."""
    monkeypatch.setattr(events, "timings", lambda: events.Timings(1.0, 3.0, 0.02))
    with db.owner() as conn:
        order = conn.execute(
            "SELECT customer, order_id FROM orders"
            " WHERE tenant = 'bytekart' AND status = 'placed'"
            " AND NOT ('status_unknown' = ANY(flags)) ORDER BY order_id LIMIT 1"
        ).fetchone()
    customer, order_id = order["customer"], order["order_id"]

    handed: dict[str, events.Decision] = {}

    def send_seq2() -> None:
        handed["seq2"] = events.receive(
            db,
            events.Inbound(
                tenant="bytekart",
                customer=customer,
                event_id="cancel-2",
                seq=2,
                sent_at=None,
                text=f"cancel my order {order_id}",
            ),
        )

    worker = threading.Thread(target=send_seq2, daemon=True)
    worker.start()
    for _ in range(200):
        with db.owner() as conn:
            found = conn.execute(
                "SELECT 1 FROM events WHERE tenant = 'bytekart' AND event_id = 'cancel-2'"
            ).fetchone()
        if found:
            break
        time.sleep(0.01)
    else:
        raise AssertionError("seq 2 was never stored")

    # Seq 1 arrives inside the grace period and is answered first, in send order.
    with db.owner() as conn:
        still_placed = conn.execute(
            "SELECT status FROM orders WHERE tenant = 'bytekart' AND order_id = %s", (order_id,)
        ).fetchone()["status"]
    assert still_placed == "placed", "seq 2 took its action before the grace period passed"

    first = events.receive(
        db,
        events.Inbound(
            tenant="bytekart",
            customer=customer,
            event_id="status-1",
            seq=1,
            sent_at=None,
            text=f"{order_id} status please",
        ),
    )
    worker.join(timeout=10)
    assert not worker.is_alive()
    second = handed["seq2"]
    assert first.reason == "status.answered"
    assert second.outcome == "acted" and second.reason == "cancel.done"
    assert "gap_before" not in _flags(db, second.decision_id)
    assert _flags(db, first.decision_id) == []
    with db.owner() as conn:
        status = conn.execute(
            "SELECT status FROM orders WHERE tenant = 'bytekart' AND order_id = %s", (order_id,)
        ).fetchone()["status"]
        cancels = conn.execute(
            "SELECT count(*) AS n FROM actions WHERE order_id = %s AND kind = 'cancel'", (order_id,)
        ).fetchone()["n"]
    assert status == "cancelled" and cancels == 1


def _flags(db: Database, decision_id: int) -> list[str]:
    with db.owner() as conn:
        return conn.execute(
            "SELECT flags FROM decisions WHERE decision_id = %s", (decision_id,)
        ).fetchone()["flags"]


def test_gap_before_then_stale_then_next_message(db: Database, monkeypatch) -> None:
    monkeypatch.setattr(events, "timings", lambda: events.Timings(0.2, 3.0, 0.02))
    with db.owner() as conn:
        order = conn.execute(
            "SELECT customer, order_id, status FROM orders"
            " WHERE tenant = 'bytekart' AND status IN ('placed', 'packed')"
            " AND NOT ('status_unknown' = ANY(flags)) ORDER BY order_id LIMIT 1"
        ).fetchone()
        status_before = order["status"]

    customer = order["customer"]
    order_id = order["order_id"]

    # seq 2 arrives alone: it waits for its predecessor for the grace period, then decides.
    seq2 = events.Inbound(
        tenant="bytekart",
        customer=customer,
        event_id="gap-2",
        seq=2,
        sent_at=None,
        text=f"{order_id} status please",
    )
    started = time.monotonic()
    second = events.receive(db, seq2)
    waited = time.monotonic() - started
    assert waited >= 0.18, "seq 2 did not wait for its missing predecessor"
    assert second.outcome == "answered" and second.reason == "status.answered"
    with db.owner() as conn:
        row = conn.execute(
            "SELECT flags, details FROM decisions WHERE decision_id = %s", (second.decision_id,)
        ).fetchone()
    assert "gap_before" in row["flags"]
    assert row["details"]["status"] == status_before

    # seq 1 arrives after seq 2 was decided: stale, acknowledged, and no action is taken.
    first = events.Inbound(
        tenant="bytekart",
        customer=customer,
        event_id="late-1",
        seq=1,
        sent_at=None,
        text=f"cancel my order {order_id}",
    )
    stale = events.receive(db, first)
    assert stale.outcome == "stale" and stale.reason == "event.stale"
    assert stale.actions == ()
    assert "newer message" in stale.reply
    with db.owner() as conn:
        row = conn.execute(
            "SELECT outcome, flags, details, reply FROM decisions WHERE decision_id = %s",
            (stale.decision_id,),
        ).fetchone()
        still = conn.execute(
            "SELECT status FROM orders WHERE tenant = 'bytekart' AND order_id = %s", (order_id,)
        ).fetchone()
        action_count = conn.execute(
            "SELECT count(*) AS n FROM actions WHERE decision_id = %s", (stale.decision_id,)
        ).fetchone()["n"]
    assert row["outcome"] == "stale" and row["details"]["last_seq"] == 2
    assert "gap_before" not in row["flags"] and row["reply"] == stale.reply
    assert still["status"] == status_before
    assert action_count == 0

    # seq 3 is in order again and is allowed to cancel the order.
    third = events.Inbound(
        tenant="bytekart",
        customer=customer,
        event_id="next-3",
        seq=3,
        sent_at=None,
        text=f"cancel my order {order_id}",
    )
    done = events.receive(db, third)
    assert done.outcome == "acted" and done.reason == "cancel.done"
    assert len(done.actions) == 1
    assert done.actions[0].kind == "cancel" and done.actions[0].order_id == order_id
    assert done.actions[0].state == "cancelled"
    with db.owner() as conn:
        after = conn.execute(
            "SELECT status FROM orders WHERE tenant = 'bytekart' AND order_id = %s", (order_id,)
        ).fetchone()
        flags = conn.execute(
            "SELECT flags FROM decisions WHERE decision_id = %s", (done.decision_id,)
        ).fetchone()["flags"]
    assert after["status"] == "cancelled"
    assert "gap_before" not in flags


def test_finish_undecided_clears_a_dead_lease_and_decides_once(db: Database) -> None:
    inbound = delivery(E01)
    with db.customer(inbound.scope) as conn:
        conn.execute(
            "INSERT INTO events (tenant, event_id, customer, seq, sent_at, text, content_sha256)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (
                inbound.tenant,
                inbound.event_id,
                inbound.customer,
                inbound.seq,
                inbound.sent_at,
                inbound.text,
                inbound.content_sha256(),
            ),
        )
        conn.execute(
            "INSERT INTO conversations (tenant, customer, lease_token, lease_until, last_seq)"
            " VALUES (%s, %s, '11111111-1111-1111-1111-111111111111',"
            " now() + interval '20 seconds', 1)",
            (inbound.tenant, inbound.customer),
        )

    recovered = events.finish_undecided(db)
    assert recovered == 1

    with db.owner() as conn:
        event = conn.execute(
            "SELECT state, decision_id FROM events WHERE tenant = 'aurora' AND event_id = 'e01'"
        ).fetchone()
        conversation = conn.execute(
            "SELECT lease_token, lease_until FROM conversations WHERE customer = %s",
            (inbound.customer,),
        ).fetchone()
        decisions = conn.execute("SELECT count(*) AS n FROM decisions").fetchone()["n"]
        refunds = conn.execute(
            "SELECT state, amount_bdt FROM refund_requests WHERE order_id = 'ORD-2001'"
        ).fetchone()
    assert event["state"] == "decided" and event["decision_id"] is not None
    assert conversation["lease_token"] is None and conversation["lease_until"] is None
    assert decisions == 1
    assert refunds["state"] == "awaiting_photo" and refunds["amount_bdt"] == 6800

    # A second start finds nothing left to do, and a later redelivery returns the record.
    assert events.finish_undecided(db) == 0
    again = events.receive(db, inbound)
    assert again.duplicate is True
    with db.owner() as conn:
        assert conn.execute("SELECT count(*) AS n FROM decisions").fetchone()["n"] == 1


def test_quoted_other_brand_names_the_right_brand(db: Database) -> None:
    """A reply may repeat a brand the customer named; our internal names are public."""
    inbound = events.Inbound(
        tenant="aurora",
        customer="+8801711000001",
        event_id="other-brand",
        seq=1,
        sent_at=None,
        text="Can you check my ByteKart order ORD-2001?",
    )
    decision = events.receive(db, inbound)
    assert decision.language == "en"
    assert decision.reason == "order.other_brand"
    assert "ByteKart" in decision.reply and "Aurora" in decision.reply
    assert decision.actions == ()
