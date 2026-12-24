"""Small helpers shared by the tests."""

from __future__ import annotations

from datetime import datetime

from app.core import events
from app.core.scope import Scope


def delivery(event: dict) -> events.Inbound:
    """A line of events.jsonl as the webhook would hand it to the event module."""
    scope = Scope.of_webhook(event["tenant"], event["from"])
    sent_at = datetime.fromisoformat(event["sent_at"]) if event.get("sent_at") else None
    return events.Inbound(
        tenant=scope.tenant,
        customer=scope.customer,
        event_id=event["event_id"],
        seq=event["seq"],
        sent_at=sent_at,
        text=event["text"],
    )
