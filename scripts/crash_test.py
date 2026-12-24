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

import http.cookiejar
import json
import os
import random
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORT = os.environ.get("CRASH_PORT", "8799")
URL = f"http://127.0.0.1:{PORT}"
PASSWORD = secrets.token_hex(12)
PER_ROUND = 3
ENV = {
    **os.environ,
    "APP_PORT": PORT,
    "POSTGRES_PASSWORD": secrets.token_hex(12),
    "APPROVER_SEED_PASSWORD": PASSWORD,
    "GEMINI_API_KEY": "",  # the rules open the requests; no paid model is called
    "OPENROUTER_API_KEY": "",
}
browser = urllib.request.build_opener(
    urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
)


def compose(*args: str) -> str:
    done = subprocess.run(
        ["docker", "compose", "-p", "fde-crash", *args],
        cwd=ROOT, env=ENV, capture_output=True, text=True, encoding="utf-8",
    )  # fmt: skip
    if done.returncode:
        raise SystemExit(f"docker compose {args[0]} failed:\n{done.stderr[-2000:]}")
    return done.stdout


def sql(query: str) -> list[dict]:
    out = compose(
        "exec", "-T", "postgres", "psql", "-U", "fde", "-d", "fde", "-tAc",
        f"SELECT coalesce(json_agg(q), '[]') FROM ({query}) q",
    )  # fmt: skip
    return json.loads(out)


def post(path: str, body: dict, form: bool = False) -> dict:
    data = urllib.parse.urlencode(body) if form else json.dumps(body)
    kind = "application/x-www-form-urlencoded" if form else "application/json"
    request = urllib.request.Request(URL + path, data.encode(), {"Content-Type": kind})
    with browser.open(request, timeout=40) as response:
        raw = response.read()
    return {} if form else json.loads(raw)


def wait_until_up() -> None:
    for _ in range(120):
        try:
            with urllib.request.urlopen(URL + "/health", timeout=2):
                return
        except (OSError, urllib.error.URLError):
            time.sleep(0.25)
    raise SystemExit("the service did not come back")


def main() -> int:
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    random.seed()
    began = time.monotonic()
    try:
        compose("up", "--detach", "--build", "--wait", "postgres", "payments", "app")
        wait_until_up()
        post("/login", {"email": "approver@example.invalid", "password": PASSWORD}, form=True)
        orders = sql(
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
                opened = post(
                    "/webhook",
                    {"tenant": order["tenant"], "event_id": f"crash-{order['order_id']}",
                     "from": order["customer"], "seq": order["seq"], "text": text},
                )  # fmt: skip
                references.append(opened["actions"][0]["reference"])
            for reference in references:
                post(f"/api/approvals/{reference}", {"decision": "approve", "photo_seen": True})
            time.sleep(random.uniform(0.0, 2.0))
            compose("kill", "--signal", "SIGKILL", "app")
            states = sql("SELECT state, count(*) AS n FROM refund_requests GROUP BY state")
            during = {row["state"]: row["n"] for row in states}
            print(f"round {number}: killed with {during}", flush=True)
            compose("start", "app")
            wait_until_up()

        for _ in range(100):
            open_now = sql(
                "SELECT request_id FROM refund_requests"
                " WHERE state NOT IN ('succeeded', 'failed_final')"
            )
            if not open_now:
                break
            time.sleep(3)

        listed = compose(
            "exec", "-T", "app", "python", "-c",
            "import urllib.request as u;"
            "print(u.urlopen('http://payments:9000/refunds').read().decode())",
        )  # fmt: skip
        paid = Counter(f"{r['tenant']}/{r['order_id']}" for r in json.loads(listed)["refunds"])
        requests = sql(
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
        compose("down", "--volumes", "--remove-orphans")


if __name__ == "__main__":
    raise SystemExit(main())
