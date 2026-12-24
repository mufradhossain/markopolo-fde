"""Inbound messages: stored once, kept in order, decided once, and a record of why.

What each step protects against:

1. Store, keyed by brand and event ID (one short transaction). A redelivery is known
   here, before any work is done, and gets back the reply stored the first time. The same
   event ID with different content is a conflict: it is recorded and not processed.
2. Take a turn. Messages of one conversation are decided in the order of `seq`. A message
   whose predecessor has not arrived waits for it, for a grace period and no longer, and
   is then decided with `gap_before` on its record. One message per conversation is
   decided at a time, under a lease with a time on it, so a process that dies cannot
   hold one. A message that arrives after a later one was already decided is stale: it
   gets a short acknowledgement and can cause no action.
3. Decide. The rules look only at this customer's orders at this brand (app/core/rules.py).
   Nothing is held open while this happens: no lock, no transaction.
4. Commit, in one transaction: the record, the action under a key the event reproduces
   exactly, the reply, and the conversation's new position. The first statement checks
   the lease, so a decision made under a lease that was taken away is written nowhere.
   The reply is checked before anything is written, and a reply that fails a check is
   replaced by a handover; then no action is taken either.

Waiting is polling, outside any transaction, which is what makes the lease safe to hold
across a slow decision.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

from psycopg.types.json import Json

from app.ai import assist, client, hearing, vision
from app.config import get_settings
from app.core import intents, reply_check, rules, templates
from app.core.language import detect, letters_of, script_matches
from app.core.media import Attachment, audio_seconds
from app.core.scope import Scope
from app.db import Database

log = logging.getLogger(__name__)

OPEN_REFUND_STATES = (
    "awaiting_photo",
    "pending_approval",
    "approved",
    "processing",
    "failed_retryable",
    "unknown",
)
CLOSED_REFUND_STATES = ("succeeded", "rejected", "withdrawn", "failed_final")
GAP_BEFORE = "gap_before"


@dataclass(frozen=True)
class Inbound:
    """One validated webhook payload."""

    tenant: str
    event_id: str
    customer: str  # normalised phone number
    seq: int
    sent_at: datetime | None
    text: str
    attachment: Attachment | None = None

    @property
    def scope(self) -> Scope:
        return Scope(self.tenant, self.customer)

    def content_sha256(self) -> str:
        """What makes a delivery the same event: sender, seq, time, text and attachment."""
        sent = self.sent_at.astimezone(UTC).isoformat() if self.sent_at else None
        parts = [self.customer, self.seq, sent, self.text]
        if self.attachment:
            parts.append(self.attachment.sha256)
        content = json.dumps(parts, ensure_ascii=False)
        return hashlib.sha256(content.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ActionTaken:
    kind: str
    order_id: str
    state: str
    reference: int


@dataclass(frozen=True)
class Decision:
    """What the channel gets back."""

    decision_id: int
    reply: str
    language: str
    outcome: str
    reason: str
    actions: tuple[ActionTaken, ...]
    policy_version: int
    duplicate: bool


class WebhookError(Exception):
    def __init__(self, status: int, detail: str, headers: dict[str, str] | None = None) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail
        self.headers = headers or {}


class LeaseLost(Exception):
    """The lease was taken away while this process was deciding. Somebody finished it."""


class PreconditionsChanged(Exception):
    """The order is no longer in the state the decision assumed. Decide again."""


@dataclass(frozen=True)
class Timings:
    """Seconds. A message waits `grace` for a missing predecessor. A lease lasts `lease`.

    The lease outlives a decision path, including the model calls of phase 3 (at most
    three calls of 8 seconds each). If a process dies the lease expires by time and a
    redelivery takes over. If a lease is taken away while its holder is deciding, that
    holder's commit changes no rows and the winner's decision is returned: the row is
    written once, under one lease token.
    """

    grace: float
    lease: float
    poll: float = 0.05

    @property
    def longest_wait(self) -> float:
        """After this a request gives up and asks for a redelivery."""
        return self.grace + self.lease + 5.0


def timings() -> Timings:
    settings = get_settings()
    return Timings(settings.order_grace_seconds, settings.processing_lease_seconds)


@dataclass(frozen=True)
class Turn:
    decision: Decision | None = None
    lease: str | None = None
    gap_before: bool = False


# ----------------------------------------------------------------------- receive


def receive(db: Database, inbound: Inbound) -> Decision:
    """The whole path of one delivered message, from its key to its reply."""
    started = time.monotonic()
    scope = inbound.scope
    conflict = False
    with db.customer(scope) as conn:
        event = conn.execute(
            "INSERT INTO events (tenant, event_id, customer, seq, sent_at, text, content_sha256)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (tenant, event_id) DO NOTHING"
            " RETURNING *",
            (
                scope.tenant,
                inbound.event_id,
                scope.customer,
                inbound.seq,
                inbound.sent_at,
                inbound.text,
                inbound.content_sha256(),
            ),
        ).fetchone()
        duplicate = event is None
        if not duplicate and inbound.attachment:
            conn.execute(
                "INSERT INTO attachments (tenant, event_id, customer, kind, mime, sha256, bytes)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (
                    scope.tenant,
                    inbound.event_id,
                    scope.customer,
                    inbound.attachment.kind,
                    inbound.attachment.mime,
                    inbound.attachment.sha256,
                    inbound.attachment.data,
                ),
            )
        if duplicate:
            event = conn.execute(
                "SELECT * FROM events WHERE tenant = %s AND event_id = %s",
                (scope.tenant, inbound.event_id),
            ).fetchone()
            if event is None:
                # The ID exists, but under another customer's scope, which hid it. Nothing
                # may be said about that event, not even that it exists.
                raise WebhookError(409, "This event_id is already in use.")
            if event["content_sha256"] != inbound.content_sha256():
                # Recorded in its own transaction (the block below ends before the error
                # is raised), and never processed: the text is not the stored message.
                _insert_decision(
                    conn,
                    event,
                    outcome="conflict",
                    reason="event.conflict",
                    input_text=inbound.text,
                    flags=("content_differs",),
                )
                conflict = True
            else:
                conn.execute(
                    "UPDATE events SET redeliveries = redeliveries + 1"
                    " WHERE tenant = %s AND event_id = %s",
                    (scope.tenant, inbound.event_id),
                )
    if conflict:
        raise WebhookError(409, "This event_id was already used for a different message.")
    return ensure_decided(db, event, duplicate=duplicate, started=started)


def ensure_decided(
    db: Database, event: Mapping[str, Any], *, duplicate: bool, started: float | None = None
) -> Decision:
    """Take turns until this event has a decision, deciding it ourselves when it is our turn."""
    clock = timings()
    started = time.monotonic() if started is None else started
    while True:
        turn = _take_a_turn(db, event)
        if turn.decision is not None:
            return replace(turn.decision, duplicate=duplicate or turn.decision.duplicate)
        if turn.lease is not None:
            decided = _decide_and_commit(
                db, event, turn.lease, started=started, gap_before=turn.gap_before
            )
            if decided is not None:
                return replace(decided, duplicate=duplicate or decided.duplicate)
            # The lease was lost while deciding (another worker finished it). Go round
            # again: the next turn sees the stored decision, or waits for it to appear.
        if time.monotonic() - started > clock.longest_wait:
            raise WebhookError(
                503,
                "The message is stored but not answered yet. Please deliver it again.",
                {"Retry-After": "5"},
            )
        time.sleep(clock.poll)


def _take_a_turn(db: Database, event: Mapping[str, Any]) -> Turn:
    """One short transaction: finish a simple case, take the lease, or wait.

    The conversation row is locked first and read again after the lock is granted, so
    the event's state and the conversation's position always come from the same
    committed moment.
    """
    clock = timings()
    tenant, customer = event["tenant"], event["customer"]
    event_id = event["event_id"]
    with db.customer(Scope(tenant, customer)) as conn:
        conn.execute(
            "INSERT INTO conversations (tenant, customer) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (tenant, customer),
        )
        conv = conn.execute(
            "SELECT last_seq, lease_until, now() AS db_now FROM conversations"
            " WHERE tenant = %s AND customer = %s FOR UPDATE",
            (tenant, customer),
        ).fetchone()
        ev = conn.execute(
            "SELECT seq, text, decision_id,"
            " received_at + make_interval(secs => %s) AS grace_over_at,"
            " received_at + make_interval(secs => %s) AS give_up_at"
            " FROM events WHERE tenant = %s AND customer = %s AND event_id = %s",
            (clock.grace, clock.longest_wait, tenant, customer, event_id),
        ).fetchone()
        if ev is None:
            raise RuntimeError(f"event {event_id} is not in this customer's scope")
        if ev["decision_id"] is not None:
            return Turn(decision=_load_decision(conn, tenant, customer, ev["decision_id"]))
        # The stored row plus its key: the record functions need the key.
        stored = {"tenant": tenant, "customer": customer, "event_id": event_id, **dict(ev)}

        seq, text = ev["seq"], ev["text"]
        last_seq, db_now = conv["last_seq"], conv["db_now"]
        language = detect(text)

        if last_seq > seq:
            # A later message was already decided. This one can cause nothing.
            decision_id = _insert_decision(
                conn,
                stored,
                outcome="stale",
                reason="event.stale",
                reply=templates.render("stale_ack", language),
                language=language,
                details={"last_seq": last_seq},
            )
            _set_event_state(conn, stored, "decided", decision_id)
            return Turn(decision=_load_decision(conn, tenant, customer, decision_id))

        # A strictly lower seq arrived after a later message was decided: stale. An equal
        # seq with a different event ID is a new message whose channel seq was reused (the
        # sample has two such messages at one brand); it is decided on its own.
        in_order = seq <= last_seq + 1
        if not in_order:
            if db_now < ev["grace_over_at"]:
                return Turn()  # the predecessor may still arrive
            pending = conn.execute(
                "SELECT EXISTS ("
                " SELECT 1 FROM events"
                " WHERE tenant = %s AND customer = %s AND seq > %s AND seq < %s"
                "   AND decision_id IS NULL) AS pending",
                (tenant, customer, last_seq, seq),
            ).fetchone()["pending"]
            if pending and db_now < ev["give_up_at"]:
                return Turn()  # it has arrived and is waiting for its own turn
        if conv["lease_until"] is not None and conv["lease_until"] > db_now:
            return Turn()  # another message of this conversation is being decided

        lease = str(uuid.uuid4())
        conn.execute(
            "UPDATE conversations"
            " SET lease_token = %s, lease_until = now() + make_interval(secs => %s),"
            " updated_at = now()"
            " WHERE tenant = %s AND customer = %s",
            (lease, clock.lease, tenant, customer),
        )
        _set_event_state(conn, stored, "processing", None)
        return Turn(lease=lease, gap_before=not in_order)


# ------------------------------------------------------------------------ decide


def _decide_and_commit(
    db: Database,
    event: Mapping[str, Any],
    lease: str,
    *,
    started: float,
    gap_before: bool,
) -> Decision | None:
    """Decide outside any transaction, then commit once. None means the lease was lost."""
    scope = Scope(event["tenant"], event["customer"])
    answers: list = []  # the model is asked once, however often the order moves under us

    def ask(system: str, user: str):
        if not answers:
            answers.append(client.ask(system, user, sender))
        return answers[0]

    opinions: dict[int, dict] = {}  # and each photo is looked at once

    def with_opinion(facts: rules.Facts) -> rules.Facts:
        order = rules.photo_subject(facts) if facts.photo else None
        if order is None:
            return facts
        photo_id = facts.photo.attachment_id
        if photo_id not in opinions:
            with db.customer(scope) as conn:
                photo = conn.execute(
                    "SELECT mime, bytes FROM attachments WHERE attachment_id = %s", (photo_id,)
                ).fetchone()
            opinions[photo_id] = vision.look(photo["bytes"], photo["mime"], order.item, sender)
        opinion = opinions[photo_id]
        good = opinion["verdict"] in vision.FOR_A_PERSON
        return replace(facts, photo=rules.Photo(photo_id, opinion, good))

    second_hearing: list[str | None] = []

    def confirmed_by_ear(proposal: rules.Proposal, facts: rules.Facts) -> rules.Proposal:
        """A change asked for by voice needs a second model to hear the same thing."""
        kind = proposal.action.kind if proposal.action else ""
        if not heard or kind not in ("cancel", "address_change"):
            return proposal
        if not second_hearing:
            others = [p for p in hearing.PROVIDERS if p.model != heard["model"]]
            again = hearing.listen(heard["data"], heard["mime"], sender, others)
            second_hearing.append(again["text"])
            heard["second"] = {k: again[k] for k in ("text", "model", "calls", "cost_usd")}
            heard["cost_usd"] = round(heard["cost_usd"] + again["cost_usd"], 8)
        ids = [order.order_id for order in facts.orders]
        if hearing.heard_the_same(kind, facts.text, second_hearing[0], ids):
            return proposal
        return assist.asked_back(proposal, "heard_once")

    sender = f"{scope.tenant}/{scope.customer}"
    heard = _listen(db, event)
    for attempt in range(1, 4):
        actor = "rules"
        with db.customer(scope) as conn:
            facts, policy_text = _load_facts(conn, event, gap_before=gap_before, heard=heard)
        if attempt == 3:
            # The order moved twice under the decision already. It will not stand still
            # for a third try, so a person takes it.
            proposal = rules.hand_over(
                facts, ticket="cannot_decide", reason="action.changed_under_decision"
            )
        else:
            facts = with_opinion(facts)
            assisted = assist.assist(facts, policy_text, ask)
            facts, actor = assisted.facts, assisted.actor
            proposal = _checked(confirmed_by_ear(assisted.proposal, facts), facts)
            if not proposal.text:
                actor = "rules"
        try:
            with db.customer(scope) as conn:
                return _commit(conn, event, lease, proposal, facts, started, actor, heard)
        except PreconditionsChanged:
            continue
        except LeaseLost:
            return None
    raise AssertionError("unreachable: the third attempt hands over and cannot change under us")


def _listen(db: Database, event: Mapping[str, Any]) -> dict[str, Any]:
    """The words of this event's voice note, or {} when it has none.

    What was heard is saved at once, so a crash or a retry does not pay to listen again.
    """
    scope = Scope(event["tenant"], event["customer"])
    with db.customer(scope) as conn:
        note = conn.execute(
            "SELECT attachment_id, mime, bytes, heard FROM attachments"
            " WHERE tenant = %s AND event_id = %s AND kind = 'audio'",
            (scope.tenant, event["event_id"]),
        ).fetchone()
    if note is None:
        return {}
    data, mime = bytes(note["bytes"]), note["mime"]
    heard = note["heard"]
    if heard is None:
        seconds = audio_seconds(data, mime)
        if hearing.too_long(seconds, len(data)):
            heard = {"text": "", "problem": "too_long", "model": "", "calls": [], "cost_usd": 0}
        else:
            heard = hearing.listen(data, mime, f"{scope.tenant}/{scope.customer}")
            heard["problem"] = {None: "not_heard", "": "silent"}.get(heard["text"], "")
        heard["seconds"] = None if seconds is None else round(seconds, 1)
        with db.customer(scope) as conn:
            conn.execute(
                "UPDATE attachments SET heard = %s WHERE attachment_id = %s",
                (Json(heard), note["attachment_id"]),
            )
    return {**heard, "attachment_id": note["attachment_id"], "data": data, "mime": mime}


def _checked(proposal: rules.Proposal, facts: rules.Facts) -> rules.Proposal:
    """Check the reply before anything is written. A reply that fails becomes a handover.

    The reference number is the only thing added after this check. It is a plain number,
    and no check has a rule against one. A template that cannot be filled is a failure
    like any other: nothing with a hole in it reaches a customer.
    """
    try:
        reply = proposal.render(facts.language)
    except (KeyError, IndexError, ValueError):
        problems = ["template_error"]
    else:
        problems = reply_check.check(
            reply,
            tenant=facts.tenant,
            customer=facts.customer,
            own_order_ids=[order.order_id for order in facts.orders],
            allowed_brands=[facts.tenant, *intents.brands_named(facts.text)],
            named_order_ids=intents.order_ids(facts.text),
        )
        if not script_matches(reply, facts.language, [order.item for order in facts.orders]):
            problems.append("wrong_script")
        if set(proposal.templates) & reply_check.NO_DURATION and reply_check.states_a_duration(
            reply
        ):
            problems.append("states_a_duration")
    return rules.safe_handover(proposal, problems) if problems else proposal


def _commit(
    conn: Any,
    event: Mapping[str, Any],
    lease: str,
    proposal: rules.Proposal,
    facts: rules.Facts,
    started: float,
    actor: str = "rules",
    heard: Mapping[str, Any] | None = None,
) -> Decision:
    """Write the record, the action and the reply, or none of them."""
    tenant, customer = event["tenant"], event["customer"]
    # The guard comes first: a decision made under a lease that was taken away stops here.
    held = conn.execute(
        "UPDATE conversations"
        " SET last_seq = GREATEST(last_seq, %s), lease_token = NULL, lease_until = NULL,"
        " updated_at = now()"
        " WHERE tenant = %s AND customer = %s AND lease_token = %s",
        (event["seq"], tenant, customer, lease),
    ).rowcount
    if held != 1:
        raise LeaseLost()

    decision_id = _insert_decision(
        conn,
        event,
        actor=actor,
        outcome=proposal.outcome,
        reason=proposal.reason,
        intent=proposal.intent,
        order_id=proposal.order_id,
        flags=proposal.flags | facts.delivery_flags | ({"voice"} if heard else set()),
        policy=facts.policy,
        details=proposal.details
        | ({"photo": dict(facts.photo.opinion)} if facts.photo else {})
        | ({"voice": {k: v for k, v in heard.items() if k != "data"}} if heard else {}),
        input_text=" ".join(filter(None, (event["text"], heard["text"]))) if heard else None,
        latency_ms=round((time.monotonic() - started) * 1000),
    )
    taken = _apply(conn, event, decision_id, proposal.action, facts.photo)
    reply = proposal.render(facts.language, reference=decision_id)
    conn.execute(
        "UPDATE decisions SET reply = %s, language = %s WHERE decision_id = %s",
        (reply, facts.language, decision_id),
    )
    _set_event_state(conn, event, "decided", decision_id)
    return Decision(
        decision_id,
        reply,
        facts.language,
        proposal.outcome,
        proposal.reason,
        tuple(taken),
        facts.policy.version,
        False,
    )


def _apply(
    conn: Any,
    event: Mapping[str, Any],
    decision_id: int,
    action: rules.Action | None,
    photo: rules.Photo | None = None,
) -> list[ActionTaken]:
    """Do the one thing decided, under a key the event reproduces exactly.

    Every change to an order is a guarded update: it names the state the rules required,
    and affects no row if the order has since moved on.
    """
    if action is None:
        return []
    tenant, customer = event["tenant"], event["customer"]
    conn.execute(
        "INSERT INTO actions (action_key, decision_id, tenant, customer, order_id, kind, params)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (
            f"{tenant}/{event['event_id']}/{action.kind}",
            decision_id,
            tenant,
            customer,
            action.order_id,
            action.kind,
            Json(
                {
                    "amount_bdt": action.amount_bdt,
                    "address": action.address,
                    "guard": {name: list(values) for name, values in action.guard.items()},
                }
            ),
        ),
    )
    if action.kind == "cancel":
        sql = (
            "UPDATE orders SET status = 'cancelled', updated_at = now()"
            " WHERE tenant = %s AND order_id = %s AND status = ANY(%s)"
        )
        params: list[Any] = [tenant, action.order_id, list(action.guard["status"])]
        if "payment" in action.guard:
            sql += " AND payment = ANY(%s)"
            params.append(list(action.guard["payment"]))
        if conn.execute(sql, params).rowcount != 1:
            raise PreconditionsChanged()
        return [ActionTaken("cancel", action.order_id, "cancelled", decision_id)]

    if action.kind == "address_change":
        changed = conn.execute(
            "UPDATE orders SET address = %s, updated_at = now()"
            " WHERE tenant = %s AND order_id = %s AND status = ANY(%s)",
            (action.address, tenant, action.order_id, list(action.guard["status"])),
        ).rowcount
        if changed != 1:
            raise PreconditionsChanged()
        return [ActionTaken("address_change", action.order_id, "saved", decision_id)]

    if action.kind == "refund_request":
        state = str(action.context.get("state", "awaiting_photo"))
        created = conn.execute(
            "INSERT INTO refund_requests"
            " (tenant, customer, order_id, amount_bdt, state, reason, decision_id, photo_id,"
            " photo_check, photo_tries)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
            " ON CONFLICT (tenant, order_id) WHERE state NOT IN"
            " ('succeeded', 'rejected', 'withdrawn', 'failed_final') DO NOTHING"
            " RETURNING request_id",
            (
                tenant,
                customer,
                action.order_id,
                action.amount_bdt,
                state,
                str(action.context.get("reason", "photo_required")),
                decision_id,
                photo.attachment_id if photo else None,
                Json(dict(photo.opinion)) if photo else None,
                int(photo is not None),
            ),
        ).fetchone()
        if created is None:
            raise PreconditionsChanged()  # a request is already open for this order
        _note(conn, decision_id, action.kind, {"state": state, **created})
        return [ActionTaken("refund_request", action.order_id, state, created["request_id"])]

    if action.kind == "photo":
        request_id = action.context["request_id"]
        state = conn.execute(
            "SELECT photo_received(%s::bigint, %s::bigint, %s::jsonb, %s) AS state",
            (request_id, photo.attachment_id, Json(dict(photo.opinion)), action.context["enough"]),
        ).fetchone()["state"]
        if state is None:
            raise PreconditionsChanged()  # it was decided while we looked at the photo
        _note(conn, decision_id, action.kind, {"state": state, "request_id": request_id})
        return [ActionTaken("photo", action.order_id, state, request_id)]

    if action.kind == "handover":
        ticket = conn.execute(
            "SELECT handover_id, context FROM handovers"
            " WHERE tenant = %s AND customer = %s AND state = 'open' FOR UPDATE",
            (tenant, customer),
        ).fetchone()
        context = {**(ticket["context"] if ticket else {}), **action.context}
        if ticket:
            handover_id = ticket["handover_id"]
            conn.execute(
                "UPDATE handovers SET context = %s, reason = %s WHERE handover_id = %s",
                (Json(context), str(action.context.get("reason", "cannot_decide")), handover_id),
            )
        else:
            handover_id = conn.execute(
                "INSERT INTO handovers (tenant, customer, reason, context, decision_id)"
                " VALUES (%s, %s, %s, %s, %s) RETURNING handover_id",
                (
                    tenant,
                    customer,
                    str(action.context.get("reason", "cannot_decide")),
                    Json(context),
                    decision_id,
                ),
            ).fetchone()["handover_id"]
        _note(conn, decision_id, action.kind, {"handover_id": handover_id})
        return [ActionTaken("handover", action.order_id, "open", handover_id)]

    raise ValueError(f"unknown action kind {action.kind!r}")


def _note(conn: Any, decision_id: int, kind: str, extra: Mapping[str, object]) -> None:
    """Add what an action led to (a request ID, a ticket ID) to its row."""
    conn.execute(
        "UPDATE actions SET params = params || %s::jsonb WHERE decision_id = %s AND kind = %s",
        (Json(dict(extra)), decision_id, kind),
    )


# ------------------------------------------------------------------------ record


def _insert_decision(
    conn: Any,
    event: Mapping[str, Any],
    *,
    outcome: str,
    reason: str,
    actor: str = "rules",
    reply: str | None = None,
    language: str | None = None,
    intent: str | None = None,
    order_id: str | None = None,
    flags: Iterable[str] = (),
    policy: rules.Policy | None = None,
    details: Mapping[str, object] | None = None,
    input_text: str | None = None,
    latency_ms: int | None = None,
) -> int:
    """One row in the audit. Nothing takes an action without one."""
    row = conn.execute(
        "INSERT INTO decisions"
        " (tenant, customer, event_id, seq, actor, outcome, reason, intent, order_id,"
        " policy_version, policy_sha256, flags, input_text, reply, language, details, latency_ms)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
        " RETURNING decision_id",
        (
            event["tenant"],
            event["customer"],
            event["event_id"],
            event["seq"],
            actor,
            outcome,
            reason,
            intent,
            order_id,
            policy.version if policy else None,
            policy.sha256 if policy else None,
            sorted(set(flags)),
            event["text"] if input_text is None else input_text,
            reply,
            language,
            Json(dict(details or {})),
            latency_ms,
        ),
    ).fetchone()
    return row["decision_id"]


def _set_event_state(
    conn: Any, event: Mapping[str, Any], state: str, decision_id: int | None
) -> None:
    changed = conn.execute(
        "UPDATE events SET state = %s, decision_id = %s,"
        " decided_at = CASE WHEN %s = 'decided' THEN now() ELSE decided_at END"
        " WHERE tenant = %s AND event_id = %s AND decision_id IS NULL",
        (state, decision_id, state, event["tenant"], event["event_id"]),
    ).rowcount
    if changed != 1:
        raise RuntimeError("the event changed under this decision; nothing was written")


def _load_facts(
    conn: Any, event: Mapping[str, Any], *, gap_before: bool, heard: Mapping[str, Any]
) -> tuple[rules.Facts, str]:
    """Everything a decision may look at: one customer, one brand, and its policy text."""
    tenant, customer = event["tenant"], event["customer"]
    policy = conn.execute(
        "SELECT version, sha256, text FROM policy_versions"
        " WHERE tenant = %s AND effective_on <= (now() AT TIME ZONE 'Asia/Dhaka')::date"
        " ORDER BY effective_on DESC, version DESC LIMIT 1",
        (tenant,),
    ).fetchone()
    if policy is None:
        raise RuntimeError(f"no policy is in effect for {tenant}; refusing to decide")

    orders = tuple(
        rules.Order(
            row["order_id"],
            row["item"],
            row["qty"],
            row["total_bdt"],
            row["status"],
            row["payment"],
            frozenset(row["flags"]),
        )
        for row in conn.execute(
            "SELECT order_id, item, qty, total_bdt, status, payment, flags FROM orders"
            " WHERE tenant = %s AND customer = %s ORDER BY order_id",
            (tenant, customer),
        )
    )
    requests = {
        row["order_id"]: rules.OpenRequest(row["request_id"], row["state"], row["photo_tries"])
        for row in conn.execute(
            "SELECT order_id, request_id, state, photo_tries FROM refund_requests"
            " WHERE tenant = %s AND customer = %s AND state = ANY(%s)",
            (tenant, customer, list(OPEN_REFUND_STATES)),
        )
    }
    refunded = {
        row["order_id"]
        for row in conn.execute(
            "SELECT order_id FROM refund_requests"
            " WHERE tenant = %s AND customer = %s AND state = 'succeeded'",
            (tenant, customer),
        )
    }
    # Every brand's display name (they are public). The database holds the same names;
    # this is not customer data, so no query needs to cross the row-level scope for it.
    brand_names = dict(intents.BRAND_NAMES)
    now = conn.execute("SELECT now() AS now").fetchone()["now"]
    photo = conn.execute(
        "SELECT attachment_id FROM attachments"
        " WHERE tenant = %s AND event_id = %s AND kind = 'image'",
        (tenant, event["event_id"]),
    ).fetchone()
    spoken = heard.get("text") or ""
    text = " ".join(filter(None, (event["text"], spoken)))
    text = hearing.spell_order_ids(text, [order.order_id for order in orders])
    language = ""
    if not letters_of(text):
        # Without words, the reply is in the language of the conversation so far.
        last = conn.execute(
            "SELECT language FROM decisions WHERE tenant = %s AND customer = %s"
            " AND language IS NOT NULL ORDER BY decision_id DESC LIMIT 1",
            (tenant, customer),
        ).fetchone()
        language = last["language"] if last else ("bn" if heard else "")
    facts = rules.Facts(
        tenant=tenant,
        customer=customer,
        brand_names=brand_names,
        now=now,
        text=text,
        orders=orders,
        policy=rules.Policy(policy["version"], policy["sha256"], policy["text"]),
        open_refunds={order_id: request.state for order_id, request in requests.items()},
        requests=requests,
        photo=rules.Photo(photo["attachment_id"]) if photo else None,
        voice=rules.Voice(heard["attachment_id"], heard["problem"]) if heard else None,
        read_language=language,
        refunded=frozenset(refunded),
        delivery_flags=frozenset({GAP_BEFORE} if gap_before else ()),
    )
    return facts, policy["text"]


def _load_decision(conn: Any, tenant: str, customer: str, decision_id: int) -> Decision:
    rows = conn.execute(
        "SELECT d.decision_id, d.reply, d.language, d.outcome, d.reason, d.policy_version,"
        " d.input_text, a.kind, a.order_id AS action_order_id, a.params"
        " FROM decisions d LEFT JOIN actions a ON a.decision_id = d.decision_id"
        " WHERE d.decision_id = %s AND d.tenant = %s AND d.customer = %s",
        (decision_id, tenant, customer),
    ).fetchall()
    if not rows:
        raise RuntimeError(f"decision {decision_id} is not in this customer's scope")
    first = rows[0]
    taken = tuple(
        ActionTaken(
            row["kind"],
            row["action_order_id"] or "",
            str(row["params"].get("state", _STATE_OF.get(row["kind"], "done"))),
            int(row["params"].get(_REFERENCE_OF.get(row["kind"], ""), decision_id)),
        )
        for row in rows
        if row["kind"]
    )
    return Decision(
        first["decision_id"],
        first["reply"] or "",
        first["language"] or detect(first["input_text"]),
        first["outcome"],
        first["reason"],
        taken,
        first["policy_version"] or 0,
        False,
    )


_STATE_OF = {"cancel": "cancelled", "address_change": "saved", "handover": "open"}
_REFERENCE_OF = {"refund_request": "request_id", "photo": "request_id", "handover": "handover_id"}


# ----------------------------------------------------------------------- restart


def finish_undecided(db: Database) -> int:
    """At start-up: decide every message that was received but never decided.

    A process that dies between storing a message and deciding it leaves the message in
    the database with no decision. Any lease left behind belonged to the dead process,
    so it is cleared first; if another instance is in fact running, its commit still
    checks its own lease token, writes nothing, and this instance's answer stands once.
    The list is read with the owner's rights, and each message is then decided exactly
    as a delivery would decide it. One message that cannot be decided is logged and left
    for a redelivery: it must not keep the service from starting for everybody else.
    """
    with db.owner() as conn:
        conn.execute(
            "UPDATE conversations SET lease_token = NULL, lease_until = NULL, updated_at = now()"
            " WHERE lease_token IS NOT NULL OR lease_until IS NOT NULL"
        )
        waiting = conn.execute(
            "SELECT tenant, customer, event_id, seq, text FROM events"
            " WHERE decision_id IS NULL ORDER BY tenant, customer, seq"
        ).fetchall()
    finished = 0
    for row in waiting:
        try:
            ensure_decided(db, row, duplicate=False)
            finished += 1
        except Exception:
            log.exception("start-up: %s/%s is still undecided", row["tenant"], row["event_id"])
    return finished
