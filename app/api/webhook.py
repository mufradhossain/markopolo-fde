"""Inbound messages from the channel.

Validation runs before any work is done: a payload with an unknown brand, an unreadable
phone number, a seq below 1, or empty or oversized text is refused and costs nothing.
The response is the same shape for a new message, a redelivery and a decision taken for
a message that another request had already stored.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
from datetime import datetime, timedelta, timezone
from typing import Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from psycopg_pool import PoolTimeout
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.config import get_settings
from app.core import events, intents
from app.core.media import MAX_BASE64_CHARS, Attachment, BadAttachment, read_attachment
from app.core.scope import Scope, UnknownSender

log = logging.getLogger(__name__)
router = APIRouter(tags=["webhook"])

DHAKA = timezone(timedelta(hours=6))
MAX_TEXT_CHARS = 2000
MAX_SEQ = 2**31 - 1  # the column is a 4-byte integer


class AttachmentIn(BaseModel):
    """The file itself, as base64. A link is not fetched: it could point anywhere."""

    model_config = ConfigDict(extra="ignore")

    type: Literal["image", "audio"]
    data: str = Field(min_length=1, max_length=MAX_BASE64_CHARS)

    def read(self) -> Attachment:
        return read_attachment(self.type, self.data)


class WebhookPayload(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    tenant: str = Field(min_length=1, max_length=64)
    event_id: str = Field(min_length=1, max_length=128)
    from_: str = Field(alias="from", min_length=1, max_length=64)
    seq: int = Field(ge=1, le=MAX_SEQ)
    sent_at: datetime | None = None
    text: str = Field(default="", max_length=MAX_TEXT_CHARS)
    # One file in a message, as chat apps send them.
    attachments: list[AttachmentIn] = Field(default_factory=list, max_length=1)

    @field_validator("text", "event_id")
    @classmethod
    def no_null_character(cls, value: str) -> str:
        # PostgreSQL cannot store it, so it is refused here and not as a server error.
        if "\x00" in value:
            raise ValueError("must not contain a null character")
        return value

    @model_validator(mode="after")
    def says_something(self) -> WebhookPayload:
        if not self.text.strip() and not self.attachments:
            raise ValueError("text must not be blank without an attachment")
        return self

    @field_validator("sent_at")
    @classmethod
    def sent_at_has_a_timezone(cls, value: datetime | None) -> datetime | None:
        # A naive timestamp from the channel is taken as Dhaka time, the local working day.
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=DHAKA)
        return value


class ActionOut(BaseModel):
    type: str
    order: str
    state: str
    reference: int


class WebhookResponse(BaseModel):
    reply: str
    language: str
    actions: list[ActionOut]
    decision_id: int
    policy_version: int
    duplicate: bool


def _known_tenants(request: Request) -> frozenset[str]:
    tenants = getattr(request.app.state, "tenants", None)
    return frozenset(tenants) if tenants else frozenset(intents.BRAND_NAMES)


async def signed_by_the_channel(request: Request) -> None:
    """With WEBHOOK_SECRET set, only the channel can say who a message is from.

    The channel sends `X-Webhook-Signature: sha256=<hex>`, the HMAC-SHA256 of the raw body
    under the shared secret. A copied message is no use to anybody: its event_id has been
    seen, so it returns the stored reply and does nothing.
    """
    secret = get_settings().webhook_secret
    if not secret:
        return
    expected = hmac.new(secret.encode(), await request.body(), hashlib.sha256).hexdigest()
    given = request.headers.get("x-webhook-signature", "")
    if not hmac.compare_digest(given.encode(), f"sha256={expected}".encode()):
        raise HTTPException(401, "The message is not signed by the channel.")


@router.post(
    "/webhook",
    response_model=WebhookResponse,
    summary="Receive one customer message",
    dependencies=[Depends(signed_by_the_channel)],
)
def webhook(payload: WebhookPayload, request: Request) -> WebhookResponse | JSONResponse:
    if payload.tenant not in _known_tenants(request):
        return JSONResponse({"detail": "unknown brand"}, status_code=400)
    try:
        scope = Scope.of_webhook(payload.tenant, payload.from_)
    except UnknownSender:
        return JSONResponse({"detail": "invalid sender phone number"}, status_code=400)

    try:
        attachment = payload.attachments[0].read() if payload.attachments else None
    except BadAttachment as error:
        return JSONResponse({"detail": str(error)}, status_code=422)

    inbound = events.Inbound(
        tenant=scope.tenant,
        event_id=payload.event_id,
        customer=scope.customer,
        seq=payload.seq,
        sent_at=payload.sent_at,
        text=payload.text,
        attachment=attachment,
    )
    db = request.app.state.db
    try:
        decision = events.receive(db, inbound)
    except events.WebhookError as error:
        return JSONResponse(
            {"detail": error.detail}, status_code=error.status, headers=error.headers
        )
    except PoolTimeout:
        log.warning("webhook: database pool timed out")
        return _unavailable()
    except psycopg.OperationalError:
        log.warning("webhook: database is unreachable")
        return _unavailable()

    return WebhookResponse(
        reply=decision.reply,
        language=decision.language,
        actions=[
            ActionOut(
                type=action.kind,
                order=action.order_id,
                state=action.state,
                reference=action.reference,
            )
            for action in decision.actions
        ],
        decision_id=decision.decision_id,
        policy_version=decision.policy_version,
        duplicate=decision.duplicate,
    )


def _unavailable() -> JSONResponse:
    return JSONResponse(
        {"detail": "The service is temporarily unavailable. Please deliver the message again."},
        status_code=503,
        headers={"Retry-After": "5"},
    )
