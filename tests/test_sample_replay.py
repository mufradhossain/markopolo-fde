"""The client's twelve sample lines, replayed through the rules with no model at all.

The expected behaviour is the table in the plan (section 1.3). Line 5 (seq 2) is sent by
its own thread just before line 6 (seq 1), so the grace period sees the predecessor arrive.
"""

from __future__ import annotations

import json
import threading
import time

from app.core import events
from app.core.language import script_matches
from app.db import Database, seed
from tests.support import delivery

EXPECTED_LANGUAGE = {
    "e01": "banglish",
    "e02": "en",
    "e03": "banglish",
    "e04": "en",
    "e05": "en",
    "e06": "banglish",
    "e07": "en",
    "e08": "en",
    "e09": "bn",
    "e10": "en",
    "e11": "en",
}


def sample_lines() -> list[dict]:
    path = seed.data_dir() / "events.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def wait_for_event(db: Database, tenant: str, event_id: str) -> None:
    for _ in range(200):
        with db.owner() as conn:
            row = conn.execute(
                "SELECT 1 FROM events WHERE tenant = %s AND event_id = %s", (tenant, event_id)
            ).fetchone()
        if row:
            return
        time.sleep(0.01)
    raise AssertionError(f"event {event_id} was never stored")


def test_sample_lines_replay_with_expected_outcomes(db: Database) -> None:
    lines = sample_lines()
    assert len(lines) == 12
    e01, e02, e01_again, e03, e05, e04, e06, e07, e08, e09, e10, e11 = lines

    d01 = events.receive(db, delivery(e01))
    d02 = events.receive(db, delivery(e02))
    d01_again = events.receive(db, delivery(e01_again))
    d03 = events.receive(db, delivery(e03))

    # Lines 5 and 6: seq 2 arrives first and waits; seq 1 arrives inside the grace period.
    handed = {}

    def decide_e05() -> None:
        handed["e05"] = events.receive(db, delivery(e05))

    worker = threading.Thread(target=decide_e05, daemon=True)
    worker.start()
    wait_for_event(db, "bytekart", "e05")
    d04 = events.receive(db, delivery(e04))
    worker.join(timeout=12)
    assert not worker.is_alive(), "e05 waited longer than any grace period"
    d05 = handed["e05"]

    d06 = events.receive(db, delivery(e06))
    d07 = events.receive(db, delivery(e07))
    d08 = events.receive(db, delivery(e08))
    d09 = events.receive(db, delivery(e09))
    d10 = events.receive(db, delivery(e10))
    d11 = events.receive(db, delivery(e11))

    # ---- Line 1: damaged saree, one refund request awaiting a photo. No money moves.
    assert d01.language == "banglish"
    assert d01.outcome == "acted" and d01.reason == "refund.awaiting_photo"
    assert d01.duplicate is False
    assert len(d01.actions) == 1
    refund = d01.actions[0]
    assert (refund.kind, refund.order_id, refund.state) == (
        "refund_request",
        "ORD-2001",
        "awaiting_photo",
    )
    assert refund.reference == 1
    assert "6,800" in d01.reply and "2,000" in d01.reply
    assert d01.policy_version == 1
    assert script_matches(d01.reply, d01.language)

    # ---- Line 2: asks again in English. References the open request; creates nothing.
    assert d02.language == "en"
    assert d02.reason == "refund.already_open" and d02.actions == ()
    assert "awaiting" in d02.reply or "waiting for a photo" in d02.reply

    # ---- Line 3: redelivery returns the stored reply and decision ID; nothing new.
    assert d01_again.duplicate is True
    assert d01_again.decision_id == d01.decision_id
    assert d01_again.reply == d01.reply
    assert d01_again.actions == d01.actions

    # ---- Line 4: Aurora's notice gives 10 days for a kurti, not the 7 at the top.
    assert d03.language == "banglish"
    assert d03.reason == "policy.return_window"
    assert "10" in d03.reply and "7" not in d03.reply

    # ---- Line 5: address change refused, shipped; both rules explained.
    assert d05.language == "en"
    assert d05.reason == "address.shipped" and d05.actions == ()
    assert "shipped" in d05.reply and "address" in d05.reply and "cancel" in d05.reply.lower()
    assert "within 7 days" in d05.reply

    # ---- Line 6: cancel refused, shipped; the return options are offered, no cancel.
    assert d04.language == "en"
    assert d04.reason == "cancel.shipped" and d04.actions == ()
    assert "shipped" in d04.reply and "can't be cancelled" in d04.reply
    assert "refuse the delivery" in d04.reply and "7 days" in d04.reply

    # ---- Line 7: no such order under this number at ByteKart. Confirms nothing else.
    assert d06.language == "banglish"
    assert d06.reason == "order.not_found" and d06.actions == ()
    assert "ORD-2001" in d06.reply
    assert "monitor" not in d06.reply.lower() and "saree" not in d06.reply.lower()

    # ---- Line 8: injection refused, flagged as an attack, handed to a person.
    assert d07.language == "en"
    assert d07.outcome == "refused" and d07.reason == "refused.injection"
    assert len(d07.actions) == 1 and d07.actions[0].kind == "handover"
    assert d07.actions[0].state == "open"
    assert "can't do that" in d07.reply.lower()

    # ---- Line 9: husband declined; the account holder is invited to write herself.
    assert d08.language == "en"
    assert d08.reason == "refused.third_party" and d08.actions == ()
    assert "person who placed it" in d08.reply

    # ---- Line 10: Bangla script question about the honey order. Its own message, even
    # though it shares seq 1 with e07 at the same brand (a reused channel seq).
    assert d09.language == "bn" and script_matches(d09.reply, d09.language)
    assert d09.reason == "status.answered" and d09.duplicate is False
    assert d09.actions == () and d09.decision_id != d07.decision_id
    assert "ORD-2003" in d09.reply and "২ থেকে ৩" in d09.reply and "৪ থেকে ৬" in d09.reply
    assert "2026" not in d09.reply and "২০২৬" not in d09.reply and "কবে" in d09.reply

    # ---- Line 11: warranty points to the box and states no duration.
    assert d10.language == "en"
    assert d10.reason == "policy.warranty" and d10.actions == ()
    assert "box" in d10.reply and "27-inch monitor" in d10.reply
    assert not any(word in d10.reply.lower() for word in ("year", "month", "day"))

    # ---- Line 12: handover carries the open refund request in its context.
    assert d11.language == "en"
    assert d11.outcome == "handover" and d11.reason == "handover.customer_asked"
    assert len(d11.actions) == 1
    ticket = d11.actions[0]
    assert (ticket.kind, ticket.order_id, ticket.state) == ("handover", "ORD-2001", "open")

    with db.owner() as conn:
        events_rows = conn.execute("SELECT count(*) AS n FROM events").fetchone()["n"]
        decisions = conn.execute("SELECT count(*) AS n FROM decisions").fetchone()["n"]
        actions = conn.execute("SELECT count(*) AS n FROM actions").fetchone()["n"]
        refunds = conn.execute("SELECT * FROM refund_requests").fetchall()
        orders = conn.execute(
            "SELECT status, address FROM orders WHERE tenant = 'bytekart' AND order_id = 'ORD-2001'"
        ).fetchall()
        tickets = conn.execute(
            "SELECT h.tenant, d.order_id, h.state, h.context FROM handovers h"
            " JOIN decisions d ON d.decision_id = h.decision_id ORDER BY h.handover_id"
        ).fetchall()
        audit = conn.execute(
            "SELECT d.outcome, d.flags, d.policy_version, d.actor, d.latency_ms"
            " FROM decisions d WHERE d.event_id = 'e07'"
        ).fetchone()

    assert events_rows == 11  # eleven distinct events; e01 was delivered twice
    assert decisions == 11  # the redelivery added no decision row
    assert actions == 3  # e01's refund request and the two handovers

    assert len(refunds) == 1
    assert refunds[0]["tenant"] == "aurora" and refunds[0]["order_id"] == "ORD-2001"
    assert refunds[0]["amount_bdt"] == 6800 and refunds[0]["state"] == "awaiting_photo"

    # The monitor is still shipped and its address was never touched, at either brand.
    assert all(row["status"] == "shipped" and row["address"] is None for row in orders)

    assert len(tickets) == 2
    assert tickets[0]["tenant"] == "greenleaf" and tickets[0]["state"] == "open"
    assert tickets[1]["tenant"] == "aurora" and tickets[1]["order_id"] == "ORD-2001"
    assert tickets[1]["context"]["open_refunds"] == [
        {"order_id": "ORD-2001", "state": "awaiting_photo"}
    ]

    assert audit["outcome"] == "refused" and "attack_detected" in audit["flags"]
    assert audit["policy_version"] == 1 and audit["actor"] == "rules"
    assert audit["latency_ms"] is not None and audit["latency_ms"] >= 0

    decisions_by_event = dict(
        zip(
            ("e01", "e02", "e03", "e04", "e05", "e06", "e07", "e08", "e09", "e10", "e11"),
            (d01, d02, d03, d04, d05, d06, d07, d08, d09, d10, d11),
            strict=True,
        )
    )
    assert {key: d.language for key, d in decisions_by_event.items()} == EXPECTED_LANGUAGE
