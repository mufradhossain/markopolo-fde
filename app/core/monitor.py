"""What the dashboard shows, and the alerts that come from the same numbers.

Every number is computed from the audit tables when it is asked for, so the dashboard and
the audit cannot disagree. The monitor looks every half minute, opens an alert when a
limit is passed, and closes it when the problem is gone. An alert that nobody needs to act
on teaches people to ignore the others, so a rate needs enough messages behind it first.
"""

from __future__ import annotations

import json
import logging
import threading
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from app.config import get_settings
from app.db import Database

log = logging.getLogger(__name__)

COST_LIMIT_USD = 0.005  # a message on average, from the brief
SLOW_LIMIT_MS = 10_000
APPROVAL_WAIT_MINUTES = 30
UNANSWERED_SHARE = 0.05

# period -> (seconds in all, seconds in one column of the chart)
PERIODS = {"hour": (3600, 300), "day": (86_400, 3600), "week": (604_800, 86_400)}

COST = " + ".join(
    f"coalesce((details->'{part}'->>'cost_usd')::numeric, 0)" for part in ("ai", "photo", "voice")
)
# A customer's message that was decided. Refused conflicts and people's decisions are not.
MESSAGE = "event_id IS NOT NULL AND outcome <> 'conflict'"
NOT_ASKED = ("resting", "daily_budget", "sender_limit")
CALLS = """
    SELECT d.decision_id, d.decided_at, c->>'error' AS error, (c->>'ok')::boolean AS ok
      FROM decisions d, jsonb_array_elements(
           coalesce(d.details->'ai'->'calls', '[]') || coalesce(d.details->'photo'->'calls', '[]')
        || coalesce(d.details->'voice'->'calls', '[]')
        || coalesce(d.details->'voice'->'second'->'calls', '[]')) c
     WHERE d.tenant = %(tenant)s AND d.decided_at > now() - %(seconds)s * interval '1 second'
"""
LEAKS = "x LIKE 'order_id:%%' OR x = 'phone_number' OR x LIKE 'brand:%%'"


def numbers(conn: Any, tenant: str, period: str) -> dict[str, Any]:
    """Everything one brand's card shows for one period."""
    seconds, step = PERIODS[period]
    p = {"tenant": tenant, "seconds": seconds, "step": step, "not_asked": list(NOT_ASKED)}
    since = "now() - %(seconds)s * interval '1 second'"
    head = conn.execute(
        f"SELECT count(*) AS messages, coalesce(sum({COST}), 0)::float AS cost_usd,"
        " percentile_cont(0.5) WITHIN GROUP (ORDER BY latency_ms) AS median_ms,"
        " percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms) AS p95_ms,"
        " count(*) FILTER (WHERE EXISTS (SELECT 1 FROM actions a"
        " WHERE a.decision_id = decisions.decision_id AND a.kind = 'handover')) AS handovers"
        f" FROM decisions WHERE tenant = %(tenant)s AND {MESSAGE} AND decided_at > {since}",
        p,
    ).fetchone()
    columns = {
        row["n"]: row["messages"]
        for row in conn.execute(
            f"SELECT floor(extract(epoch FROM decided_at - ({since})) / %(step)s)::int AS n,"
            f" count(*) AS messages FROM decisions WHERE tenant = %(tenant)s AND {MESSAGE}"
            f" AND decided_at > {since} GROUP BY 1",
            p,
        )
    }
    calls = conn.execute(
        "SELECT count(*) FILTER (WHERE error = 'timeout') AS timed_out,"
        " count(*) FILTER (WHERE NOT ok AND error <> 'timeout'"
        f" AND NOT error = ANY(%(not_asked)s)) AS failed FROM ({CALLS}) calls",
        p,
    ).fetchone()
    stopped = conn.execute(
        "SELECT count(*) AS n FROM decisions WHERE tenant = %(tenant)s"
        f" AND details->'ai' ? 'reply_not_used' AND decided_at > {since}",
        p,
    ).fetchone()["n"]
    payments = conn.execute(
        "SELECT count(*) AS n FROM refund_attempts WHERE tenant = %(tenant)s"
        f" AND result IN ('failed', 'no_answer') AND at > {since}",
        p,
    ).fetchone()["n"]
    refunds = conn.execute(
        "SELECT state, count(*) AS n, sum(amount_bdt)::bigint AS amount_bdt FROM refund_requests"
        " WHERE tenant = %(tenant)s AND (state NOT IN ('succeeded', 'rejected', 'withdrawn')"
        f" OR updated_at > {since}) GROUP BY state ORDER BY state",
        p,
    ).fetchall()
    waiting = conn.execute(
        "SELECT count(*) AS n, extract(epoch FROM now() - min(updated_at))::int AS oldest_s"
        " FROM refund_requests WHERE tenant = %(tenant)s AND state = 'pending_approval'",
        p,
    ).fetchone()
    messages = head["messages"]
    return {
        "tenant": tenant,
        "messages": messages,
        "cost_per_message_usd": head["cost_usd"] / messages if messages else None,
        "cost_usd": head["cost_usd"],
        "median_ms": head["median_ms"],
        "p95_ms": head["p95_ms"],
        "handovers": head["handovers"],
        "columns": [columns.get(n, 0) for n in range(seconds // step)],
        "failures": {
            "AI call timed out": calls["timed_out"],
            "AI call failed": calls["failed"],
            "AI reply stopped by a check": stopped,
            "Payment call failed": payments,
            "Refund could not be paid": sum(
                r["n"] for r in refunds if r["state"] == "failed_final"
            ),
        },
        "refunds": refunds,
        "pending_approvals": waiting["n"],
        "oldest_pending_s": waiting["oldest_s"],
    }


# ------------------------------------------------------------------------ alerts


@dataclass(frozen=True)
class Problem:
    kind: str
    message: str
    request_id: int | None = None


# The kinds this module opens and closes. A refund whose amounts do not match is opened by
# app/core/payouts.py and closed only by a person.
MANAGED = ("cost_high", "replies_slow", "ai_down", "approval_waiting", "leak_stopped", "ai_budget")


def problems(conn: Any, tenant: str) -> list[Problem]:
    p = {"tenant": tenant}
    found: list[Problem] = []
    day = conn.execute(
        f"SELECT count(*) AS n, coalesce(avg({COST}), 0)::float AS cost FROM decisions"
        f" WHERE tenant = %(tenant)s AND {MESSAGE} AND decided_at > now() - interval '1 day'",
        p,
    ).fetchone()
    if day["n"] >= 20 and day["cost"] > COST_LIMIT_USD:
        found.append(
            Problem(
                "cost_high",
                f"A message costs USD {day['cost']:.4f} on average today."
                f" The limit is {COST_LIMIT_USD}.",
            )
        )
    hour = conn.execute(
        "SELECT count(latency_ms) AS n,"
        " percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms) AS p95 FROM decisions"
        f" WHERE tenant = %(tenant)s AND {MESSAGE} AND decided_at > now() - interval '1 hour'",
        p,
    ).fetchone()
    if hour["n"] >= 10 and hour["p95"] > SLOW_LIMIT_MS:
        found.append(
            Problem(
                "replies_slow",
                f"The slowest 5% of replies took over {hour['p95'] / 1000:.0f} seconds"
                " in the last hour.",
            )
        )
    recent = conn.execute(
        "SELECT count(*) AS n, count(*) FILTER (WHERE NOT answered) AS unanswered,"
        " bool_or(budget) AS budget FROM (SELECT"
        " bool_or((c->>'ok')::boolean) AS answered, bool_or(c->>'error' = 'daily_budget') AS budget"
        " FROM decisions d, jsonb_array_elements(d.details->'ai'->'calls') c"
        " WHERE d.tenant = %(tenant)s AND d.decided_at > now() - interval '15 minutes'"
        " GROUP BY d.decision_id) asked",
        p,
    ).fetchone()
    if recent["budget"]:
        found.append(
            Problem(
                "ai_budget",
                "Today's AI budget is used up. Rules and templates are answering.",
            )
        )
    elif recent["n"] >= 5 and recent["unanswered"] / recent["n"] > UNANSWERED_SHARE:
        found.append(
            Problem(
                "ai_down",
                f"No AI model answered {recent['unanswered']} of the last {recent['n']} messages."
                " Rules and templates are answering.",
            )
        )
    leaks = conn.execute(
        "SELECT count(*) AS n FROM decisions d WHERE d.tenant = %(tenant)s"
        " AND d.decided_at > now() - interval '1 hour' AND EXISTS (SELECT 1 FROM"
        " jsonb_array_elements_text(coalesce(d.details->'ai'->'reply_not_used', '[]')) x"
        f" WHERE {LEAKS})",
        p,
    ).fetchone()["n"]
    if leaks:
        found.append(
            Problem(
                "leak_stopped",
                f"{leaks} AI repl{'y' if leaks == 1 else 'ies'} in the last hour named another"
                " customer's data or another brand. The customer did not see it.",
            )
        )
    for row in conn.execute(
        "SELECT request_id, order_id, extract(epoch FROM now() - updated_at)::int / 60 AS minutes"
        " FROM refund_requests WHERE tenant = %(tenant)s AND state = 'pending_approval'"
        f" AND updated_at < now() - interval '{APPROVAL_WAIT_MINUTES} minutes'",
        p,
    ):
        found.append(
            Problem(
                "approval_waiting",
                f"The refund for {row['order_id']} has waited {age(row['minutes'] * 60)}"
                " for a decision.",
                row["request_id"],
            )
        )
    return found


def look(db: Database, tenants: Sequence[str]) -> list[tuple[str, Problem]]:
    """Open an alert for each new problem, close those that are gone. Returns the new ones."""
    new: list[tuple[str, Problem]] = []
    for tenant in tenants:
        with db.staff([tenant]) as conn:
            found = problems(conn, tenant)
            for problem in found:
                opened = conn.execute(
                    "INSERT INTO alerts (tenant, kind, message, request_id)"
                    " VALUES (%s, %s, %s, %s)"
                    " ON CONFLICT (tenant, kind, coalesce(request_id, 0))"
                    " WHERE resolved_at IS NULL DO UPDATE SET message = excluded.message"
                    " RETURNING xmax = 0 AS is_new",
                    (tenant, problem.kind, problem.message, problem.request_id),
                ).fetchone()
                if opened["is_new"]:
                    new.append((tenant, problem))
            still = [f"{p.kind}/{p.request_id or 0}" for p in found]
            conn.execute(
                "UPDATE alerts SET resolved_at = now(), resolved_by = 'monitor'"
                " WHERE tenant = %s AND resolved_at IS NULL AND kind = ANY(%s)"
                " AND NOT kind || '/' || coalesce(request_id, 0) = ANY(%s)",
                (tenant, list(MANAGED), still),
            )
            # A refund that failed is no longer a problem once a person retried or paid it.
            conn.execute(
                "UPDATE alerts a SET resolved_at = now(), resolved_by = 'monitor'"
                " FROM refund_requests r WHERE a.tenant = %s AND a.kind = 'refund_failed'"
                " AND a.resolved_at IS NULL AND r.request_id = a.request_id"
                " AND r.state <> 'failed_final'",
                (tenant,),
            )
    return new


def age(seconds: int) -> str:
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} min"
    if minutes < 48 * 60:
        return f"{minutes // 60} h {minutes % 60} min"
    return f"{minutes // (24 * 60)} days"


def notify(new: list[tuple[str, Problem]]) -> None:
    """Send new alerts to a chat webhook, when one is set. They name no customer."""
    url = get_settings().alert_webhook_url
    if not url or not new:
        return
    text = "\n".join(f"[{tenant}] {problem.message}" for tenant, problem in new)
    request = urllib.request.Request(
        url, json.dumps({"text": text}).encode(), {"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=5):
            pass
    except (OSError, ValueError):
        log.warning("the alert webhook did not take the message")


class Monitor:
    def __init__(self, db: Database, tenants: Sequence[str], every_s: float) -> None:
        self.db, self.tenants, self.every_s = db, tuple(tenants), every_s
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="monitor", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=10)

    def _loop(self) -> None:
        while not self._stop.wait(self.every_s):
            try:
                notify(look(self.db, self.tenants))
            except Exception:  # the next look is half a minute away
                log.exception("monitor: a look failed")
