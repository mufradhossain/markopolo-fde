"""Approver sign-in and the smallest protected page.

An approver signs in with an email and password. A successful sign-in sets an HttpOnly
cookie holding a random token; the database stores only the hash of that token. The
protected page reads only the brands named on the approver's account, through the
staff-scoped database connection, so row-level security still decides what exists.
"""

from __future__ import annotations

import html
import logging

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.config import get_settings
from app.core.security import (
    SESSION_COOKIE,
    LoginThrottle,
    approver_for_session,
    close_session,
    open_session,
    verify_password,
)

log = logging.getLogger(__name__)
router = APIRouter(tags=["approver"])

STYLE = """
body { font-family: system-ui, sans-serif; max-width: 46rem; margin: 2rem auto; padding: 0 1rem;
       color: #1c1c1c; line-height: 1.45; }
h1 { font-size: 1.35rem; margin-bottom: .25rem; }
h2 { font-size: 1.05rem; margin-top: 1.75rem; }
label { display: block; margin: .75rem 0 .25rem; }
input[type=email], input[type=password] { width: 100%; padding: .5rem; font: inherit;
       border: 1px solid #999; border-radius: 4px; box-sizing: border-box; }
button { margin-top: 1rem; padding: .5rem 1rem; font: inherit; cursor: pointer; }
.notice { color: #9b1c1c; margin: .75rem 0; }
.card { border: 1px solid #ddd; border-radius: 6px; padding: .75rem 1rem; margin: .75rem 0; }
small { color: #555; }
textarea { width: 100%; font: inherit; box-sizing: border-box; }
img.photo { max-width: 100%; max-height: 24rem; border-radius: 6px; display: block;
       margin: .5rem 0; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; }
form.row button { margin-right: .5rem; }
"""


def _page(title: str, body: str, status_code: int = 200, head: str = "") -> HTMLResponse:
    document = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{html.escape(title)}</title><style>{STYLE}</style>{head}</head>"
        f"<body>{body}</body></html>"
    )
    return HTMLResponse(document, status_code=status_code)


def _login_page(notice: str = "", status_code: int = 200) -> HTMLResponse:
    message = f'<p class="notice" role="alert">{html.escape(notice)}</p>' if notice else ""
    body = (
        "<h1>Approver sign-in</h1>"
        "<p>Sign in to see open conversations for your brands.</p>"
        f"{message}"
        '<form method="post" action="/login">'
        '<label for="email">Email</label>'
        '<input id="email" name="email" type="email" autocomplete="username" required>'
        '<label for="password">Password</label>'
        '<input id="password" name="password" type="password" autocomplete="current-password"'
        " required>"
        '<button type="submit">Sign in</button>'
        "</form>"
    )
    return _page("Approver sign-in", body, status_code=status_code)


OPINIONS = {
    "damage_seen": "damage is visible",
    "no_damage_seen": "no damage is visible",
    "other_item": "this looks like a different item",
    "unclear": "the photo is too unclear to tell",
    "writing_in_photo": "careful, writing in this photo gives instructions",
}


def _voice_of(handover: dict) -> dict | None:
    number = handover["context"].get("voice_id")
    return {"attachment_id": number} if number else None


def photo_block(row: dict) -> str:
    """The photo itself first, then the model's opinion on it, marked as one."""
    if not row["photo_id"]:
        return ""
    opinion = row["photo_check"] or {}
    said = OPINIONS.get(opinion.get("verdict", ""))
    seen = ". ".join(str(opinion[key]) for key in ("item_seen", "where") if opinion.get(key))
    note = (
        f"AI opinion: {said}. {seen}" if said else "The AI did not check this photo. Look closely."
    )
    return (
        f'<img class="photo" src="/photos/{row["photo_id"]}" alt="Photo from the customer">'
        f"<div><em>{html.escape(note)}</em></div>"
    )


def voice_player(voice: dict | None) -> str:
    """The recording itself, for a person to judge with their own ears."""
    if not voice:
        return ""
    number = int(voice["attachment_id"])
    return f'<audio controls preload="none" src="/voice/{number}">Voice note</audio>'


def _decision_form(row: dict) -> str:
    """The buttons a request offers in its state; none while it is being paid."""
    state = row["state"]
    trail = f'<a href="/audit?order={html.escape(row["order_id"])}">History</a>'
    if state not in ("awaiting_photo", "pending_approval", "failed_final"):
        return f"<div>Approved by {html.escape(row['decided_name'] or '')}. {trail}</div>"
    photo = (
        '<label><input type="checkbox" name="photo_seen" value="true"> I have seen a photo of'
        " the damage</label>"
        if state == "awaiting_photo"
        else ""
    )
    buttons = (
        '<button name="decision" value="retry">Try again</button>'
        if state == "failed_final"
        else '<button name="decision" value="approve">Approve</button>'
        '<button name="decision" value="reject">Reject</button>'
    )
    number = row["request_id"]
    return (
        f'<form class="row" method="post" action="/approvals/{number}">{photo}'
        f'<label for="note{number}">Note</label>'
        f'<input id="note{number}" name="note" maxlength="500"><div>{buttons}</div></form>{trail}'
    )


def _mask_phone(value: str) -> str:
    """Phone numbers are masked on screen; they are still in the audit record."""
    digits = value.lstrip("+")
    if len(digits) <= 8:
        return "••••"
    return f"{digits[:4]}••••{digits[-3:]}"


def _client_key(request: Request) -> str:
    host = request.client.host if request.client else "unknown"
    return f"ip:{host}"


def _approver(request: Request) -> dict | None:
    token = request.cookies.get(SESSION_COOKIE)
    db = request.app.state.db
    with db.unscoped() as conn:
        return approver_for_session(conn, token)


@router.get("/", include_in_schema=False, response_model=None)
def root() -> RedirectResponse:
    return RedirectResponse("/approvals", status_code=303)


@router.get("/login", include_in_schema=False, response_model=None)
def login_page(request: Request) -> HTMLResponse | RedirectResponse:
    if _approver(request) is not None:
        return RedirectResponse("/approvals", status_code=303)
    return _login_page()


@router.post("/login", include_in_schema=False, response_model=None)
def login(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
) -> HTMLResponse | RedirectResponse:
    settings = get_settings()
    throttle: LoginThrottle = request.app.state.login_throttle
    email_normalised = email.strip().lower()
    keys = (_client_key(request), f"email:{email_normalised}")

    if not all(throttle.allowed(key) for key in keys):
        return _login_page(
            "Too many attempts. Please wait a minute and try again.", status_code=429
        )

    db = request.app.state.db
    with db.unscoped() as conn:
        row = conn.execute(
            "SELECT approver_id, password_hash, is_active FROM approvers WHERE email = %s",
            (email_normalised,),
        ).fetchone()

    stored_hash = row["password_hash"] if row is not None and row["is_active"] else None
    if row is None or not verify_password(password, stored_hash):
        for key in keys:
            throttle.failed(key)
        log.info("approver sign-in refused")
        return _login_page("Email or password is not correct.", status_code=401)

    with db.unscoped() as conn:
        token = open_session(conn, row["approver_id"], settings.session_hours)

    response = RedirectResponse("/approvals", status_code=303)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_hours * 3600,
        httponly=True,
        samesite="lax",
        secure=settings.environment != "local",
        path="/",
    )
    return response


@router.post("/logout", include_in_schema=False, response_model=None)
def logout(request: Request) -> RedirectResponse:
    token = request.cookies.get(SESSION_COOKIE)
    db = request.app.state.db
    with db.unscoped() as conn:
        close_session(conn, token)
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


@router.get("/approvals", include_in_schema=False, response_model=None)
def approvals(request: Request) -> HTMLResponse | RedirectResponse:
    approver = _approver(request)
    if approver is None:
        return RedirectResponse("/login", status_code=303)

    db = request.app.state.db
    with db.staff(approver["tenants"]) as conn:
        handovers = conn.execute(
            "SELECT handover_id, tenant, customer, reason, context, created_at"
            " FROM handovers WHERE state = 'open' ORDER BY created_at"
        ).fetchall()
        refunds = conn.execute(
            "SELECT request_id, tenant, customer, order_id, amount_bdt, state, reason,"
            " decided_name, created_at, photo_id, photo_check"
            " FROM refund_requests"
            " WHERE state NOT IN ('succeeded', 'rejected', 'withdrawn')"
            " ORDER BY created_at"
        ).fetchall()
        alerts = conn.execute(
            "SELECT message FROM alerts WHERE resolved_at IS NULL ORDER BY alert_id DESC LIMIT 20"
        ).fetchall()

    brands = ", ".join(html.escape(name) for name in approver["tenants"])
    blocks = [
        "<h1>Open conversations</h1>",
        f"<p>Signed in as <strong>{html.escape(approver['name'])}</strong>"
        f" <small>({html.escape(brands)})</small></p>",
        '<form method="post" action="/logout"><button type="submit">Sign out</button></form>',
        '<p><a href="/dashboard">Dashboard</a> · <a href="/audit">Audit</a> ·'
        ' <a href="/policies">Policies</a></p>',
        *(f'<p class="notice" role="alert">{html.escape(a["message"])}</p>' for a in alerts),
        f"<h2>Handovers ({len(handovers)})</h2>",
    ]
    if handovers:
        for row in handovers:
            reason = html.escape(str(row["context"].get("why", row["reason"])))
            blocks.append(
                '<div class="card">'
                f"<strong>#{row['handover_id']} · {html.escape(row['tenant'])}</strong> "
                f"<small>{html.escape(_mask_phone(row['customer']))} · "
                f"{html.escape(row['created_at'].isoformat(timespec='seconds'))}</small>"
                f"<div>{reason}</div>"
                f"{voice_player(_voice_of(row))}"
                f'<form method="post" action="/handovers/{row["handover_id"]}/resolve">'
                '<button type="submit">Mark as handled</button></form>'
                "</div>"
            )
    else:
        blocks.append("<p>No open handovers.</p>")

    blocks.append(f"<h2>Open refund requests ({len(refunds)})</h2>")
    if refunds:
        for row in refunds:
            blocks.append(
                '<div class="card">'
                f"<strong>#{row['request_id']} · {html.escape(row['tenant'])}</strong> "
                f"<small>{html.escape(_mask_phone(row['customer']))}</small>"
                f"<div>Order {html.escape(row['order_id'])} · "
                f"BDT {row['amount_bdt']:,} · {html.escape(row['state'])}</div>"
                f"{photo_block(row)}{_decision_form(row)}"
                "</div>"
            )
    else:
        blocks.append("<p>No open refund requests.</p>")

    return _page("Approvals", "".join(blocks))
