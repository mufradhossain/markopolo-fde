#!/usr/bin/env python3
"""Kill the service while it pays refunds, start it again, and count the payments.

    python scripts/crash_test.py [rounds]

It builds a separate copy of the stack (Compose project fde-crash, its own database and
its own copy of the client's payment mock) and removes it at the end. Each round approves
three refunds, waits a random moment and kills the service with SIGKILL, which gives it no
chance to clean up. At the end every order must have one payment at most, and every request
must be finished or reported. Needs Docker and Python only.
"""

from __future__ import annotations

import random
import sys
import time
from collections import Counter
from datetime import datetime

from stack import ROOT, Stack

PER_ROUND = 3


def main() -> int:
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    stack = Stack("fde-crash", 8799)
    began = time.monotonic()
    try:
        stack.up("postgres", "payments", "app")
        boss = stack.session("approver@example.invalid")
        orders = stack.rows(
            "SELECT tenant, order_id, customer, row_number() OVER"
            " (PARTITION BY tenant, customer ORDER BY order_id)"
            " AS seq FROM orders WHERE status = 'delivered' AND payment <> 'COD' AND flags = '{}'"
            " AND customer <> ''"
            f" ORDER BY seq, tenant, order_id LIMIT {rounds * PER_ROUND}"
        )
        if len(orders) < rounds * 2:
            raise SystemExit(f"only {len(orders)} suitable orders")
        batches = [orders[n::rounds] for n in range(rounds)]
        for number, batch in enumerate(batches, 1):
            references = []
            for order in batch:
                text = f"{order['order_id']} arrived torn, refund please"
                _, opened = boss.call(
                    "/webhook",
                    {"tenant": order["tenant"], "event_id": f"crash-{order['order_id']}",
                     "from": order["customer"], "seq": order["seq"], "text": text},
                )  # fmt: skip
                references.append(opened["actions"][0]["reference"])
            for reference in references:
                boss.call(
                    f"/api/approvals/{reference}", {"decision": "approve", "photo_seen": True}
                )
            time.sleep(random.uniform(0.0, 2.0))
            stack.compose("kill", "--signal", "SIGKILL", "app")
            states = stack.rows("SELECT state, count(*) AS n FROM refund_requests GROUP BY state")
            during = {row["state"]: row["n"] for row in states}
            print(f"round {number}: killed with {during}", flush=True)
            stack.compose("start", "app")
            stack.wait_until_up()

        for _ in range(100):
            open_now = stack.rows(
                "SELECT request_id FROM refund_requests"
                " WHERE state NOT IN ('succeeded', 'failed_final')"
            )
            if not open_now:
                break
            time.sleep(3)

        paid = Counter(f"{r['tenant']}/{r['order_id']}" for r in stack.provider_refunds())
        requests = stack.rows(
            "SELECT r.tenant || '/' || r.order_id AS order_id, r.state,"
            " (SELECT count(*) FROM refund_attempts a WHERE"
            " a.request_id = r.request_id AND a.kind = 'send') AS sends,"
            " (SELECT count(*) FROM refund_attempts a WHERE a.request_id = r.request_id"
            " AND a.result = 'started') AS cut_off,"
            " (SELECT count(*) FROM alerts a WHERE a.request_id = r.request_id) AS alerts"
            " FROM refund_requests r"
        )
        if not any(row["cut_off"] for row in requests):
            print("note: no kill landed inside a provider call this time; run it again")
        problems = [f"{o}: paid {n} times" for o, n in paid.items() if n > 1]
        for row in requests:
            order, state = row["order_id"], row["state"]
            if state == "succeeded" and paid[order] != 1:
                problems.append(f"{order}: recorded as paid, the provider has {paid[order]}")
            elif state == "failed_final" and not row["alerts"]:
                problems.append(f"{order}: failed and nobody was told")
            elif state not in ("succeeded", "failed_final"):
                problems.append(f"{order}: still {state}")
        final = Counter(row["state"] for row in requests)
        lines = [
            "# Crash test",
            "",
            f"Run {datetime.now():%Y-%m-%d %H:%M} with `python scripts/crash_test.py {rounds}`,"
            f" {round(time.monotonic() - began)} seconds.",
            "",
            "The service was killed with SIGKILL at a random moment while it was paying refunds"
            " through the client's unchanged `mock_payments.py`, then started again.",
            "",
            "| | |",
            "|---|---|",
            f"| Kills | {rounds} |",
            f"| Refunds approved | {len(requests)} |",
            f"| Provider calls cut off by a kill | {sum(r['cut_off'] for r in requests)} |",
            f"| Payment calls sent in total | {sum(r['sends'] for r in requests)} |",
            f"| Finished as paid | {final['succeeded']} |",
            f"| Reported as failed, with an alert | {final['failed_final']} |",
            f"| Orders paid more than once | {sum(n > 1 for n in paid.values())} |",
            f"| **Result** | **{'FAIL' if problems else 'PASS'}** |",
            "",
            *[f"- {problem}" for problem in problems],
        ]
        report = ROOT / "reports" / "crash-test.md"
        report.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
        print("\n".join(lines))
        return 1 if problems else 0
    finally:
        stack.down()


if __name__ == "__main__":
    raise SystemExit(main())
