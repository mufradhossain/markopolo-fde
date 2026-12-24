"""Refunds: one decision, one payment, whatever the provider or the process does."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import psycopg
import pytest

from app.core import approvals, events, payouts
from app.core.scope import Scope
from app.db import Database
from tests.support import delivery, policy_text
from tests.test_approver import E01, login, password

BRANDS = ("aurora", "bytekart", "greenleaf")
BOSS = {"approver_id": 1, "name": "Boss", "tenants": list(BRANDS)}


class FakeProvider:
    """The mock's own rules, with the dice replaced by a script."""

    def __init__(self, *script: str) -> None:
        self.script, self.paid, self.keys, self.sends = list(script), [], {}, 0
        self.lock = threading.Lock()

    def refunds_of(self, tenant, order_id):
        with self.lock:
            rows = [r for r in self.paid if (r["tenant"], r["order_id"]) == (tenant, order_id)]
        return payouts.Answer(200, {"refunds": rows})

    def refund(self, tenant, order_id, amount_bdt):
        with self.lock:
            self.sends += 1
            step = self.script.pop(0) if self.script else "ok"
            if step in ("429", "500", "400"):
                return payouts.Answer(int(step))
            if step == "lost":  # never arrived
                return payouts.Answer(None)
            row = self.keys.setdefault(
                (tenant, order_id),
                {
                    "tenant": tenant,
                    "order_id": order_id,
                    "amount_bdt": amount_bdt,
                    "refund_id": "r1",
                },
            )
            if row not in self.paid:
                self.paid.append(row)
            if step == "killed":
                raise KeyboardInterrupt
            return payouts.Answer(None if step == "late" else 200, row)


@pytest.fixture
def request_id(db: Database) -> int:
    return events.receive(db, delivery(E01)).actions[0].reference


def state(db: Database, request_id: int) -> str:
    with db.owner() as conn:
        return conn.execute(
            "SELECT state FROM refund_requests WHERE request_id = %s", (request_id,)
        ).fetchone()["state"]


def skip_waits(db: Database, seconds: int = 120) -> None:
    with db.owner() as conn:
        conn.execute(
            "UPDATE refund_requests SET next_at = next_at - make_interval(secs => %s),"
            " unknown_since = unknown_since - make_interval(secs => %s),"
            " lease_until = lease_until - make_interval(secs => %s)",
            (seconds,) * 3,
        )


def finish(db: Database, provider, rounds: int = 12) -> payouts.Payouts:
    payer = payouts.Payouts(db, provider, BRANDS)
    for _ in range(rounds):
        payer.work_one()
        skip_waits(db)
    return payer


def approve(db: Database, request_id: int) -> None:
    assert approvals.decide(db, BOSS, request_id, "approve", photo_seen=True) == "approved"


def test_nothing_is_paid_without_an_approval(db, request_id) -> None:
    provider = FakeProvider()
    assert payouts.Payouts(db, provider, BRANDS).work_one() is False
    assert provider.sends == 0


def test_the_photo_rule_holds_at_approval(db, request_id) -> None:
    with pytest.raises(approvals.CannotDecide, match="requires a photo"):
        approvals.decide(db, BOSS, request_id, "approve")
    assert state(db, request_id) == "awaiting_photo"


@pytest.mark.parametrize(
    "script",
    [("ok",), ("429", "500", "ok"), ("late",), ("500", "late"), ("lost", "ok"), ("lost", "late")],
)
def test_every_kind_of_bad_day_ends_in_one_payment(db, request_id, script) -> None:
    approve(db, request_id)
    provider = FakeProvider(*script)
    finish(db, provider)
    assert state(db, request_id) == "succeeded"
    assert len(provider.paid) == 1


def test_a_timeout_is_looked_up_and_not_sent_again(db, request_id) -> None:
    approve(db, request_id)
    provider = FakeProvider("late")
    payer = payouts.Payouts(db, provider, BRANDS)
    payer.work_one()
    assert state(db, request_id) == "unknown"
    assert payer.work_one() is False  # it waits before it looks
    skip_waits(db, 5)
    payer.work_one()
    assert state(db, request_id) == "succeeded" and provider.sends == 1


def test_killed_after_the_money_moved(db, request_id) -> None:
    approve(db, request_id)
    provider = FakeProvider("killed")
    with pytest.raises(KeyboardInterrupt):
        payouts.Payouts(db, provider, BRANDS).work_one()
    assert state(db, request_id) == "processing"
    reborn = payouts.Payouts(db, provider, BRANDS)
    assert reborn.recover() == 1
    assert reborn.work_one() is True
    assert state(db, request_id) == "succeeded"
    assert provider.sends == 1 and len(provider.paid) == 1


def test_killed_before_anything_was_sent_does_not_wait(db, request_id) -> None:
    approve(db, request_id)
    provider = FakeProvider()
    real, provider.refunds_of = provider.refunds_of, lambda *args: 1 / 0
    payer = payouts.Payouts(db, provider, BRANDS)
    payer._give_back = lambda *args: None  # as if the process had died there
    payer.work_one()
    assert state(db, request_id) == "processing"
    provider.refunds_of = real
    reborn = payouts.Payouts(db, provider, BRANDS)
    reborn.recover()
    assert reborn.work_one() is True  # no send was ever written down, so there is no doubt
    assert state(db, request_id) == "succeeded" and provider.sends == 1


@pytest.mark.parametrize(("breaks", "left"), [("check", "failed_retryable"), ("send", "unknown")])
def test_a_surprise_gives_the_request_back_at_once(db, request_id, breaks, left) -> None:
    approve(db, request_id)
    provider = FakeProvider()
    name = {"check": "refunds_of", "send": "refund"}[breaks]
    real = getattr(provider, name)

    def surprise(*args):
        if breaks == "send":
            real(*args)  # the money moved before things went wrong
        raise RuntimeError("surprise")

    setattr(provider, name, surprise)
    payer = payouts.Payouts(db, provider, BRANDS)
    payer.work_one()
    assert state(db, request_id) == left
    setattr(provider, name, real)
    skip_waits(db, 3)
    payer.work_one()
    assert state(db, request_id) == "succeeded" and len(provider.paid) == 1


def test_a_worker_that_lost_its_lease_records_nothing(db, request_id) -> None:
    approve(db, request_id)
    provider = FakeProvider("500")
    payer = payouts.Payouts(db, provider, BRANDS)
    real = provider.refund

    def slow(*args):
        payer.recover()  # somebody else took over meanwhile
        return real(*args)

    provider.refund = slow
    payer.work_one()
    assert state(db, request_id) == "unknown"


def test_a_refund_that_cannot_be_paid_is_reported_and_can_be_retried(db, request_id) -> None:
    approve(db, request_id)
    finish(db, FakeProvider(*["500"] * payouts.MAX_SENDS))
    assert state(db, request_id) == "failed_final"
    with db.owner() as conn:
        assert conn.execute("SELECT kind FROM alerts").fetchone()["kind"] == "refund_failed"
    assert approvals.decide(db, BOSS, request_id, "retry") == "approved"
    provider = FakeProvider()
    finish(db, provider, 2)
    assert state(db, request_id) == "succeeded" and len(provider.paid) == 1


def test_many_workers_pay_once(db, request_id) -> None:
    approve(db, request_id)
    provider = FakeProvider()
    payer = payouts.Payouts(db, provider, BRANDS)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: payer.work_one(), range(24)))
    assert provider.sends == 1 and state(db, request_id) == "succeeded"


def test_two_approvers_click_at_once(db, request_id) -> None:
    def click(name: str) -> str:
        try:
            approvals.decide(db, {**BOSS, "name": name}, request_id, "approve", photo_seen=True)
            return "won"
        except approvals.CannotDecide as error:
            return error.detail

    with ThreadPoolExecutor(8) as pool:
        said = list(pool.map(click, [f"P{n}" for n in range(8)]))
    assert said.count("won") == 1
    assert all("Already decided by P" in line for line in said if line != "won")
    with db.owner() as conn:
        rows = conn.execute(
            "SELECT actor FROM decisions WHERE reason = 'refund.approve'"
        ).fetchall()
    assert len(rows) == 1 and rows[0]["actor"] == "human:1"


def test_a_customers_scope_can_neither_approve_nor_change_a_policy(db, request_id) -> None:
    with db.customer(Scope("aurora", "+8801711000001")) as conn:
        changed = conn.execute("UPDATE refund_requests SET state = 'approved'").rowcount
    assert changed == 0 and state(db, request_id) == "awaiting_photo"
    with (
        pytest.raises(psycopg.errors.InsufficientPrivilege),
        db.customer(Scope("aurora", "+8801711000001")) as conn,
    ):
        conn.execute(
            "INSERT INTO policy_versions (tenant, version, effective_on, sha256, title, text,"
            " source) VALUES ('aurora', 9, '2026-01-01', 'x', 'x', 'x', 'x')"
        )


def test_the_page_and_api_stay_inside_the_approvers_brands(client, db, request_id) -> None:
    assert (
        client.post(f"/api/approvals/{request_id}", json={"decision": "reject"}).status_code == 401
    )
    assert client.get("/audit", follow_redirects=False).headers["location"] == "/login"
    login(client, "greenleaf.approver@example.invalid", password())
    refused = client.post(f"/api/approvals/{request_id}", json={"decision": "reject"})
    assert refused.status_code == 404
    assert client.get("/api/audit?order=ORD-2001").json() == {"decisions": [], "refunds": []}

    login(client, "aurora.approver@example.invalid", password())
    done = client.post(
        f"/approvals/{request_id}",
        data={"decision": "approve", "photo_seen": "true", "note": "<b>ok"},
        follow_redirects=False,
    )
    assert done.status_code == 303 and state(db, request_id) == "approved"
    finish(db, FakeProvider("late"), 3)
    trail = client.get("/api/audit?order=ORD-2001").json()
    assert trail["refunds"][0]["state"] == "succeeded"
    assert [c["kind"] for c in trail["refunds"][0]["provider_calls"]] == ["check", "send", "check"]
    page = client.get("/audit?order=ORD-2001").text
    assert "human:" in page and "&lt;b&gt;ok" in page and "8801711000001" not in page
    again = client.post("/webhook", json={**E01, "event_id": "z", "seq": 2})
    assert "already been" in again.json()["reply"] or "agei" in again.json()["reply"]


def ask_window(client, number: int) -> dict:
    body = {**E01, "event_id": f"w{number}", "seq": number}
    return client.post(
        "/webhook", json={**body, "text": "ORD-2002 return korbo, koto din er moddhe korte hobe?"}
    ).json()


NOTICE = "\n## Notice (2026-12-01)\n- Returns: within 14 days of delivery.\n"


def test_a_policy_changes_answers_from_its_date_without_a_redeploy(client, db) -> None:
    login(client, "aurora.approver@example.invalid", password())
    with db.owner() as conn:
        today = conn.execute("SELECT (now() AT TIME ZONE 'Asia/Dhaka')::date AS d").fetchone()["d"]
    before = ask_window(client, 1)
    assert before["policy_version"] == 1

    text = policy_text("aurora") + NOTICE
    new = {"tenant": "aurora", "effective_on": str(today + timedelta(days=1)), "text": text}
    preview = client.post("/api/policies", json=new).json()
    assert preview["saved"] is False and preview["understood"]["return_days"] == 14
    assert client.post("/api/policies", json={**new, "confirm": True}).json()["version"] == 2
    assert ask_window(client, 2)["policy_version"] == 1  # tomorrow's version waits

    now = {**new, "effective_on": str(today), "confirm": True}
    assert client.post("/api/policies", json=now).json()["version"] == 3
    after = ask_window(client, 3)
    assert after["policy_version"] == 3 and "14" in after["reply"]

    assert (
        client.post("/api/policies", json={**now, "effective_on": "2026-01-01"}).status_code == 422
    )
    assert client.post("/api/policies", json={**now, "tenant": "bytekart"}).status_code == 404
    page = client.get("/policies").text
    assert "Version 3" in page and "in effect" in page


def test_an_unclear_policy_is_left_to_a_person() -> None:
    from app.core.policy import rules_on

    odd = rules_on(
        "# B\n- Returns: ask us nicely.\n- Cancellation: no longer allowed until shipped.",
        date.today(),
    )
    assert odd.return_days is None and odd.cancel_before == ""
