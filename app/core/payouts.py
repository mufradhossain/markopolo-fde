"""Send approved refunds through a provider that times out, fails and rate-limits.

No order is ever paid twice. Four things hold that, and each would do it alone in most
failures:

1. The database allows one open request and one success per order.
2. A request is worked on by whoever holds its lease, and only the holder may record.
3. The provider's own list is read before every send. If the order is there, it was paid.
4. Every send for an order carries the same idempotency key, for ever.

A 429 or a 500 means nothing was refunded, so it is tried again later. A timeout means
nobody knows: the money may have moved. It is never treated as a failure; the provider's
list is read until it settles the question. A process that is killed leaves a request in
`processing`. Every send is written down before it goes out, so whoever picks the request
up knows which it is: a send without an answer is looked up like a timeout, and with no
such send there is no doubt and no reason to wait.

What this cannot cover: the client's mock keeps its records in memory. If it is restarted
between paying and being asked, nothing on earth can tell that it paid.
"""

from __future__ import annotations

import http.client
import json
import logging
import random
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from app.db import Database

log = logging.getLogger(__name__)

CHECK_TIMEOUT_S = 5.0
SEND_TIMEOUT_S = 10.0
LEASE_S = 60  # longer than one check and one send
MAX_SENDS = 8  # with 25% certain failures, all eight fail once in 65,000 refunds
UNKNOWN_SETTLES_S = 60  # not on the provider's list for this long: it never arrived
UNKNOWN_CHECK_S = (3, 5, 10, 15, 30)


# True when a payment call for request `r` went out and nobody knows how it ended.
IN_DOUBT = (
    "EXISTS (SELECT 1 FROM refund_attempts a WHERE a.request_id = r.request_id"
    " AND a.kind = 'send' AND a.result IN ('started', 'no_answer'))"
)


@dataclass(frozen=True)
class Answer:
    status: int | None  # None: no answer was seen
    body: Any = None


class Provider:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")

    def _call(self, request: urllib.request.Request, timeout: float) -> Answer:
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return Answer(response.status, json.loads(response.read()))
        except urllib.error.HTTPError as error:
            return Answer(error.code)
        # Timeouts and dropped connections are OSErrors. Half an answer is no answer.
        except (OSError, ValueError, http.client.HTTPException):
            return Answer(None)

    def refunds_of(self, tenant: str, order_id: str) -> Answer:
        query = urllib.parse.urlencode({"tenant": tenant, "order_id": order_id})
        return self._call(
            urllib.request.Request(f"{self.base_url}/refunds?{query}"), CHECK_TIMEOUT_S
        )

    def refund(self, tenant: str, order_id: str, amount_bdt: int) -> Answer:
        body = {"tenant": tenant, "order_id": order_id, "amount_bdt": amount_bdt}
        return self._call(
            urllib.request.Request(
                f"{self.base_url}/refund",
                data=json.dumps(body).encode(),
                headers={
                    "Content-Type": "application/json",
                    "Idempotency-Key": f"refund/{tenant}/{order_id}",
                },
                method="POST",
            ),
            SEND_TIMEOUT_S,
        )


class Payouts:
    """Works through approved requests, for the brands it is given."""

    def __init__(self, db: Database, provider: Provider, tenants: Sequence[str]) -> None:
        self.db, self.provider, self.tenants = db, provider, tuple(tenants)

    def recover(self) -> int:
        """At start-up: whatever a dead process was paying, nobody knows how it ended.

        If another instance is alive and holds the lease, it loses it here and records
        nothing; the provider's list and the idempotency key keep the payment single.
        """
        with self.db.staff(self.tenants) as conn:
            return conn.execute(
                "UPDATE refund_requests r SET lease_token = NULL, lease_until = NULL,"
                " next_at = now(), updated_at = now(),"
                f" state = CASE WHEN {IN_DOUBT} THEN 'unknown' ELSE 'failed_retryable' END,"
                f" unknown_since = CASE WHEN {IN_DOUBT} THEN coalesce(unknown_since, now()) END"
                " WHERE state = 'processing'"
            ).rowcount

    def work_one(self) -> bool:
        """Take one due request one step further. False when nothing is due."""
        lease = str(uuid.uuid4())
        with self.db.staff(self.tenants) as conn:
            row = conn.execute(
                "UPDATE refund_requests r SET state = 'processing', lease_token = %s,"
                " lease_until = now() + make_interval(secs => %s), updated_at = now(),"
                # An expired lease is a worker that vanished, perhaps in the middle of a send.
                f" unknown_since = CASE WHEN r.state = 'processing' AND {IN_DOUBT}"
                "   THEN coalesce(r.unknown_since, now()) ELSE r.unknown_since END"
                " WHERE request_id = (SELECT request_id FROM refund_requests"
                "   WHERE (state = 'approved')"
                "      OR (state IN ('failed_retryable', 'unknown') AND next_at <= now())"
                "      OR (state = 'processing' AND lease_until < now())"
                "   ORDER BY coalesce(next_at, decided_at) FOR UPDATE SKIP LOCKED LIMIT 1)"
                " RETURNING r.*, extract(epoch FROM now() - r.unknown_since) AS unknown_for",
                (lease, LEASE_S),
            ).fetchone()
        if row is None:
            return False
        try:
            self._pay(row, lease)
        except Exception:
            # Nothing above expects to fail, so this is a surprise. Give the request back at
            # once instead of leaving it to its lease; if the database is away, the lease it is.
            log.exception("payouts: request %s was interrupted", row["request_id"])
            self._give_back(row, lease)
        return True

    def _give_back(self, row: dict, lease: str) -> None:
        with self.db.staff(self.tenants) as conn:
            conn.execute(
                "UPDATE refund_requests r SET lease_token = NULL, lease_until = NULL,"
                " next_at = now() + interval '2 seconds', updated_at = now(),"
                f" state = CASE WHEN {IN_DOUBT} THEN 'unknown' ELSE 'failed_retryable' END,"
                f" unknown_since = CASE WHEN {IN_DOUBT} THEN coalesce(unknown_since, now()) END"
                " WHERE request_id = %s AND lease_token = %s",
                (row["request_id"], lease),
            )

    def _pay(self, row: dict, lease: str) -> None:
        tenant, order_id, amount = row["tenant"], row["order_id"], row["amount_bdt"]
        check = self._attempt(row, "check", lambda: self.provider.refunds_of(tenant, order_id))
        if check.status != 200:
            # Nothing is sent while the provider cannot say what it already did.
            state = "unknown" if row["unknown_since"] else "failed_retryable"
            return self._later(row, lease, state, random.uniform(3, 6))
        done = check.body.get("refunds") or []
        if done:
            return self._succeeded(row, lease, done)

        if row["unknown_since"] and row["unknown_for"] < UNKNOWN_SETTLES_S:
            wait = next((s for s in UNKNOWN_CHECK_S if s > row["unknown_for"]), 10)
            return self._later(row, lease, "unknown", wait)

        sent = self._attempt(row, "send", lambda: self.provider.refund(tenant, order_id, amount))
        if sent.status == 200:
            return self._succeeded(row, lease, [sent.body])
        if sent.status is None:
            return self._later(row, lease, "unknown", UNKNOWN_CHECK_S[0], unknown=True)
        if sent.status == 429 or sent.status >= 500:
            if row["sends"] + 1 >= MAX_SENDS:
                return self._failed(row, lease, f"{MAX_SENDS} attempts failed")
            wait = min(60, 2 ** row["sends"]) * random.uniform(0.7, 1.3)
            return self._later(row, lease, "failed_retryable", wait, failed=True)
        return self._failed(row, lease, f"the provider refused it (HTTP {sent.status})")

    def _attempt(self, row: dict, kind: str, call) -> Answer:
        with self.db.staff(self.tenants) as conn:
            attempt = conn.execute(
                "INSERT INTO refund_attempts (request_id, tenant, kind) VALUES (%s, %s, %s)"
                " RETURNING attempt_id",
                (row["request_id"], row["tenant"], kind),
            ).fetchone()["attempt_id"]
        started = time.monotonic()
        answer: Answer = call()
        if answer.status is None:
            result = "no_answer"
        elif answer.status != 200:
            result = "failed"
        elif kind == "check":
            result = "found" if answer.body.get("refunds") else "not_found"
        else:
            result = "refunded"
        with self.db.staff(self.tenants) as conn:
            conn.execute(
                "UPDATE refund_attempts SET result = %s, http_status = %s, latency_ms = %s"
                " WHERE attempt_id = %s",
                (result, answer.status, round((time.monotonic() - started) * 1000), attempt),
            )
        return answer

    # Each of these records only while the lease is still ours. When it is not, another
    # worker has the request and will find out for itself what happened.

    def _later(
        self, row: dict, lease: str, state: str, wait: float, *, failed=False, unknown=False
    ) -> None:
        # A certain failure settles an earlier doubt: nothing was refunded.
        since = "now()" if unknown else ("NULL" if failed else "unknown_since")
        with self.db.staff(self.tenants) as conn:
            conn.execute(
                f"UPDATE refund_requests SET state = %s, sends = sends + %s,"
                f" next_at = now() + make_interval(secs => %s), unknown_since = {since},"
                " lease_token = NULL, lease_until = NULL, updated_at = now()"
                " WHERE request_id = %s AND lease_token = %s",
                (state, int(failed), wait, row["request_id"], lease),
            )

    def _succeeded(self, row: dict, lease: str, refunds: list[dict]) -> None:
        with self.db.staff(self.tenants) as conn:
            recorded = conn.execute(
                "UPDATE refund_requests SET state = 'succeeded', provider_refund_id = %s,"
                " next_at = NULL, unknown_since = NULL, lease_token = NULL, lease_until = NULL,"
                " updated_at = now() WHERE request_id = %s AND lease_token = %s",
                (refunds[0].get("refund_id"), row["request_id"], lease),
            ).rowcount
            paid = sum(int(refund.get("amount_bdt", 0)) for refund in refunds)
            if recorded and (len(refunds) > 1 or paid != row["amount_bdt"]):
                _alert(
                    conn,
                    row,
                    "refund_mismatch",
                    f"{row['order_id']}: the provider lists {len(refunds)} refund(s), BDT {paid:,}"
                    f" in total. BDT {row['amount_bdt']:,} was approved.",
                )

    def _failed(self, row: dict, lease: str, why: str) -> None:
        with self.db.staff(self.tenants) as conn:
            recorded = conn.execute(
                "UPDATE refund_requests SET state = 'failed_final', next_at = NULL,"
                " lease_token = NULL, lease_until = NULL, updated_at = now()"
                " WHERE request_id = %s AND lease_token = %s",
                (row["request_id"], lease),
            ).rowcount
            if recorded:
                _alert(conn, row, "refund_failed", f"{row['order_id']} was not refunded: {why}.")


def _alert(conn: Any, row: dict, kind: str, message: str) -> None:
    log.error("alert %s: request %s", kind, row["request_id"])
    conn.execute(
        "INSERT INTO alerts (tenant, kind, message, request_id) VALUES (%s, %s, %s, %s)"
        " ON CONFLICT DO NOTHING",
        (row["tenant"], kind, message, row["request_id"]),
    )


class Worker:
    """Background threads, so one refund that waits 10 seconds does not hold up the rest."""

    def __init__(self, payouts: Payouts, threads: int = 3, idle_s: float = 1.0) -> None:
        self.payouts, self.idle_s = payouts, idle_s
        self._stop = threading.Event()
        self._threads = [
            threading.Thread(target=self._loop, name=f"payouts-{n}", daemon=True)
            for n in range(threads)
        ]

    def start(self) -> None:
        for thread in self._threads:
            thread.start()

    def stop(self) -> None:
        self._stop.set()
        for thread in self._threads:
            thread.join(timeout=SEND_TIMEOUT_S + CHECK_TIMEOUT_S + 2)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                busy = self.payouts.work_one()
            except Exception:  # the database is away; the lease runs out and it is retried
                log.exception("payouts: a step failed")
                busy = False
            if not busy:
                self._stop.wait(self.idle_s)
