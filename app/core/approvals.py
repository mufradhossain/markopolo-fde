"""What a person decides about a refund. One decision per request, whoever clicks first."""

from __future__ import annotations

from collections.abc import Mapping

from psycopg.errors import UniqueViolation
from psycopg.types.json import Json

from app.db import Database

OUTCOME = {"approve": "approved", "reject": "rejected", "retry": "approved"}


class CannotDecide(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status, self.detail = status, detail


def decide(
    db: Database,
    approver: Mapping,
    request_id: int,
    decision: str,
    *,
    note: str = "",
    photo_seen: bool = False,
) -> str:
    """Approve, reject, or retry one that failed. Returns the new state.

    The update names the states it may leave, so of two approvers who click together one
    changes the row and the other is told who was first. The decision and its audit record
    are one transaction.
    """
    if decision not in OUTCOME:
        raise CannotDecide(422, "The decision must be approve, reject or retry.")
    may_leave = ["failed_final"] if decision == "retry" else ["pending_approval"]
    if decision == "reject" or (decision == "approve" and photo_seen):
        may_leave.append("awaiting_photo")
    state = OUTCOME[decision]
    who = f"human:{approver['approver_id']}"
    try:
        with db.staff(approver["tenants"]) as conn:
            row = conn.execute(
                "UPDATE refund_requests SET state = %s, decided_by = %s, decided_name = %s,"
                " decided_at = now(), decision_note = %s, photo_seen = photo_seen OR %s,"
                " sends = 0, next_at = NULL, updated_at = now()"
                " WHERE request_id = %s AND state = ANY(%s) RETURNING *",
                (state, who, approver["name"], note, photo_seen, request_id, may_leave),
            ).fetchone()
            if row is None:
                raise _why_not(conn, request_id, decision)
            policy = conn.execute(
                "SELECT version, sha256 FROM policy_versions WHERE tenant = %s"
                " AND effective_on <= (now() AT TIME ZONE 'Asia/Dhaka')::date"
                " ORDER BY effective_on DESC, version DESC LIMIT 1",
                (row["tenant"],),
            ).fetchone()
            conn.execute(
                "INSERT INTO decisions (tenant, customer, actor, outcome, reason, intent,"
                " order_id, policy_version, policy_sha256, details)"
                " VALUES (%s, %s, %s, %s, %s, 'refund_request', %s, %s, %s, %s)",
                (
                    row["tenant"],
                    row["customer"],
                    who,
                    state,
                    f"refund.{decision}",
                    row["order_id"],
                    policy["version"],
                    policy["sha256"],
                    Json(
                        {
                            "request_id": request_id,
                            "amount_bdt": row["amount_bdt"],
                            "by": approver["name"],
                            "note": note,
                            "photo_seen": photo_seen,
                        }
                    ),
                ),
            )
    except UniqueViolation:
        raise CannotDecide(409, "This order has another open or completed refund.") from None
    return state


def _why_not(conn, request_id: int, decision: str) -> CannotDecide:
    now = conn.execute(
        "SELECT state, decided_name, decided_at AT TIME ZONE 'Asia/Dhaka' AS at"
        " FROM refund_requests WHERE request_id = %s",
        (request_id,),
    ).fetchone()
    if now is None:
        return CannotDecide(404, "There is no such request at your brands.")
    if now["state"] == "awaiting_photo" and decision == "approve":
        return CannotDecide(
            409, "The policy requires a photo. Confirm that you have seen it to approve."
        )
    if now["decided_name"]:
        return CannotDecide(
            409,
            f"Already decided by {now['decided_name']} at {now['at']:%d %b %H:%M}."
            f" It is now {now['state'].replace('_', ' ')}.",
        )
    return CannotDecide(409, f"This request is {now['state'].replace('_', ' ')}.")
