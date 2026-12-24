"""What waits for a person: refunds to decide on, and conversations to take over.

Every route needs a signed-in approver and reads through the staff scope of that person's
brands, so another brand's request is "not found" and never "not allowed". The session
cookie is SameSite=Lax: a form on another site cannot post with it.
"""

from __future__ import annotations

import html
from typing import Any

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import BaseModel, Field

from app.api import words
from app.api.approver import signed_in
from app.api.layout import ago, mask_phone, page
from app.core import approvals

router = APIRouter(tags=["staff"])


STYLE = """
.split { display: grid; gap: 1.75rem; grid-template-columns: 3fr 2fr; align-items: start; }
@media (max-width: 56rem) { .split { grid-template-columns: 1fr; } }
.refund { display: grid; gap: 1.1rem; grid-template-columns: 10.5rem 1fr; }
.refund.plain { grid-template-columns: 1fr; }
@media (max-width: 34rem) { .refund { grid-template-columns: 1fr; } }
.amount { font-size: 1.45rem; font-weight: 700; letter-spacing: -.01em; line-height: 1.2; }
.head { display: flex; flex-wrap: wrap; gap: .4rem .8rem; align-items: center; }
.head .tag { margin-left: auto; }
.doubt { background: #fdf0d5; color: var(--warn); border-radius: 8px; padding: .5rem .75rem; }
"""
PHOTO_STYLE = "max-width:100%;max-height:22rem;border-radius:8px;display:block"
OPINIONS = {
    "damage_seen": "damage is visible",
    "no_damage_seen": "no damage is visible",
    "other_item": "this looks like a different item",
    "unclear": "the photo is too unclear to tell",
    "writing_in_photo": "careful, writing in this photo gives instructions",
}


def photo_opinion(row: dict) -> str:
    """The model's opinion on a photo, marked as one."""
    opinion = row["photo_check"] or {}
    said = OPINIONS.get(opinion.get("verdict", ""))
    if not said:
        return "The AI did not check this photo. Look closely."
    seen = ". ".join(
        text[0].upper() + text[1:]
        for text in (str(opinion.get(key) or "") for key in ("item_seen", "where"))
        if text
    )
    return f"AI opinion: {said}. {seen}"


def photo_image(row: dict) -> str:
    number = int(row["photo_id"])
    return (
        f'<a href="/photos/{number}"><img src="/photos/{number}" style="{PHOTO_STYLE}"'
        ' alt="Photo from the customer"></a>'
    )


def photo_block(row: dict) -> str:
    if not row["photo_id"]:
        return ""
    return f"{photo_image(row)}<p class=soft>{html.escape(photo_opinion(row))}</p>"


def voice_player(voice: dict | None) -> str:
    """The recording itself, for a person to judge with their own ears."""
    if not voice:
        return ""
    number = int(voice["attachment_id"])
    return f'<audio controls preload="none" src="/voice/{number}">Voice note</audio>'


@router.get("/approvals", include_in_schema=False)
def approvals_page(request: Request, who: dict = Depends(signed_in)) -> HTMLResponse:
    with request.app.state.db.staff(who["tenants"]) as conn:
        refunds = conn.execute(
            "SELECT r.*, o.item, d.input_text FROM refund_requests r"
            " LEFT JOIN orders o ON o.tenant = r.tenant AND o.order_id = r.order_id"
            " LEFT JOIN decisions d ON d.decision_id = r.decision_id"
            " WHERE r.state NOT IN ('succeeded', 'rejected', 'withdrawn')"
            " ORDER BY r.state NOT IN ('pending_approval', 'failed_final'),"
            " r.state <> 'awaiting_photo', r.created_at"
        ).fetchall()
        handovers = conn.execute(
            "SELECT h.*, d.input_text FROM handovers h"
            " LEFT JOIN decisions d ON d.decision_id = h.decision_id"
            " WHERE h.state = 'open' ORDER BY h.created_at"
        ).fetchall()
        alerts = conn.execute(
            "SELECT count(*) AS n FROM alerts WHERE resolved_at IS NULL"
        ).fetchone()["n"]
    warning = (
        f'<p class="notice" role="alert">{alerts} alert{"" if alerts == 1 else "s"} open.'
        ' <a href="/dashboard">See the dashboard</a></p>'
        if alerts
        else ""
    )
    nothing = '<div class="card empty">Nothing is waiting here.</div>'
    return page(
        "Approvals",
        "<h1>Approvals</h1>"
        '<p class="lead">No refund is paid until a person approves it here.</p>'
        f'{warning}<div class="split"><section><h2>Refunds ({len(refunds)})</h2>'
        + ("".join(_refund(row, who["names"]) for row in refunds) or nothing)
        + f"</section><section><h2>Conversations for a person ({len(handovers)})</h2>"
        + ("".join(_handover(row, who["names"]) for row in handovers) or nothing)
        + "</section></div>",
        who=who,
        here="/approvals",
        style=STYLE,
    )


def _refund(r: dict[str, Any], names: dict[str, str]) -> str:
    e = html.escape
    label, colour = words.STATES[r["state"]]
    said = f"<blockquote>{e(r['input_text'])}</blockquote>" if r["input_text"] else ""
    opinion = ""
    if r["photo_id"]:
        clear = (r["photo_check"] or {}).get("verdict") == "damage_seen"
        opinion = f'<p class="small{"" if clear else " doubt"}">{e(photo_opinion(r))}</p>'
    item = f" · {e(r['item'])}" if r["item"] else ""
    text = (
        f'<div class="head"><span class="amount">BDT {r["amount_bdt"]:,}</span>'
        f'<span class="tag {colour}">{e(label)}</span></div>'
        f"<div>{e(r['order_id'])}{item} · {e(names[r['tenant']])}</div>"
        f'<div class="soft small">{e(mask_phone(r["customer"]))} · {ago(r["created_at"])}</div>'
        f"{said}{opinion}{_decision_form(r)}"
    )
    if r["photo_id"]:
        return (
            f'<article class="card refund"><div>{photo_image(r)}</div><div>{text}</div></article>'
        )
    return f'<article class="card refund plain"><div>{text}</div></article>'


def _decision_form(row: dict) -> str:
    """The buttons a request offers in its state; none while it is being paid."""
    state, number = row["state"], row["request_id"]
    history = f'<a href="/audit?order={html.escape(row["order_id"])}">History</a>'
    if state not in ("awaiting_photo", "pending_approval", "failed_final"):
        by = html.escape(row["decided_name"] or "")
        return f'<p class="small">Approved by {by}. {history}</p>'
    photo = (
        '<label class="check"><input type="checkbox" name="photo_seen" value="true">'
        " I have seen a photo of the damage myself</label>"
        if state == "awaiting_photo"
        else ""
    )
    buttons = (
        '<button class="main" name="decision" value="retry">Try to pay again</button>'
        if state == "failed_final"
        else '<button class="main" name="decision" value="approve">Approve</button>'
        '<button class="stop" name="decision" value="reject">Reject</button>'
    )
    return (
        f'<form method="post" action="/approvals/{number}">{photo}'
        f'<label for="note{number}">Note for the record (optional)</label>'
        f'<input id="note{number}" name="note" maxlength="500">'
        f'<div class="buttons">{buttons}{history}</div></form>'
    )


def _handover(h: dict[str, Any], names: dict[str, str]) -> str:
    e = html.escape
    why = str(h["context"].get("why", h["reason"]))
    voice = h["context"].get("voice_id")
    said = f"<blockquote>{e(h['input_text'])}</blockquote>" if h["input_text"] else ""
    return (
        f'<article class="card"><strong>{e(words.REASONS.get(why, why))}</strong>{said}'
        f"{voice_player({'attachment_id': voice} if voice else None)}"
        f'<div class="soft small">{e(names[h["tenant"]])} · {e(mask_phone(h["customer"]))}'
        f" · {ago(h['created_at'])}</div>"
        f'<form class="buttons" method="post" action="/handovers/{h["handover_id"]}/resolve">'
        "<button>Mark as handled</button>"
        f'<a href="/audit?decision={h["decision_id"]}">Details</a></form></article>'
    )


# ---------------------------------------------------------------------- refunds


class RefundDecision(BaseModel):
    decision: str
    note: str = Field(default="", max_length=500)
    photo_seen: bool = False


@router.get("/api/approvals")
def list_refunds(request: Request, who: dict = Depends(signed_in)) -> list[dict]:
    with request.app.state.db.staff(who["tenants"]) as conn:
        rows = conn.execute(
            "SELECT request_id, tenant, customer, order_id, amount_bdt, state, reason,"
            " decided_name, decided_at, provider_refund_id, created_at, photo_id, photo_check"
            " FROM refund_requests"
            " ORDER BY request_id DESC LIMIT 200"
        ).fetchall()
    return [{**row, "customer": mask_phone(row["customer"])} for row in rows]


@router.post("/api/approvals/{request_id}")
def decide_api(
    request_id: int, body: RefundDecision, request: Request, who: dict = Depends(signed_in)
) -> dict:
    try:
        state = approvals.decide(
            request.app.state.db,
            who,
            request_id,
            body.decision,
            note=body.note,
            photo_seen=body.photo_seen,
        )
    except approvals.CannotDecide as error:
        raise HTTPException(error.status, error.detail) from None
    return {"request_id": request_id, "state": state}


@router.post("/approvals/{request_id}", include_in_schema=False, response_model=None)
def decide_form(
    request_id: int,
    request: Request,
    decision: str = Form(...),
    note: str = Form("", max_length=500),
    photo_seen: bool = Form(False),
    who: dict = Depends(signed_in),
) -> HTMLResponse | RedirectResponse:
    try:
        approvals.decide(
            request.app.state.db, who, request_id, decision, note=note, photo_seen=photo_seen
        )
    except approvals.CannotDecide as error:
        return page(
            "Not changed",
            f'<h1>Nothing was changed</h1><p class="notice" role="alert">'
            f'{html.escape(error.detail)}</p><p><a href="/approvals">Back to approvals</a></p>',
            who=who,
            here="/approvals",
            status=error.status,
        )
    return RedirectResponse("/approvals", status_code=303)


@router.post("/handovers/{handover_id}/resolve", include_in_schema=False)
def resolve(handover_id: int, request: Request, who: dict = Depends(signed_in)) -> RedirectResponse:
    with request.app.state.db.staff(who["tenants"]) as conn:
        conn.execute(
            "UPDATE handovers SET state = 'resolved', resolved_at = now(),"
            " context = context || jsonb_build_object('resolved_by', %s::text)"
            " WHERE handover_id = %s AND state = 'open'",
            (who["name"], handover_id),
        )
    return RedirectResponse("/approvals", status_code=303)


@router.get("/photos/{attachment_id}", include_in_schema=False)
@router.get("/voice/{attachment_id}", include_in_schema=False)
def attachment(attachment_id: int, request: Request, who: dict = Depends(signed_in)) -> Response:
    with request.app.state.db.staff(who["tenants"]) as conn:
        row = conn.execute(
            "SELECT mime, bytes FROM attachments WHERE attachment_id = %s",
            (attachment_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(404, "There is no such file at your brands.")
    return Response(
        bytes(row["bytes"]),
        media_type=row["mime"],
        headers={
            "Cache-Control": "private, no-store",
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "X-Content-Type-Options": "nosniff",
        },
    )
