"""Approver sign-in.

An approver signs in with an email and password. A successful sign-in sets an HttpOnly
cookie holding a random token; the database stores only the hash of that token. Every page
reads only the brands named on the approver's account, through the staff-scoped database
connection, so row-level security still decides what exists.
"""

from __future__ import annotations

import html
import logging

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.api.layout import page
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

LOGIN_STYLE = """
.login { max-width: 23rem; margin: 12vh auto 0; }
.login .mark { display: block; padding: 0 0 1rem; }
.login .card { padding: 1.6rem 1.6rem 1.75rem; }
.login button { width: 100%; margin-top: 1.25rem; padding: .6rem; }
"""


class NotSignedIn(Exception):
    """Pages send the person to the sign-in form; the API answers 401."""


def _login_page(notice: str = "", status_code: int = 200) -> HTMLResponse:
    message = f'<p class="notice" role="alert">{html.escape(notice)}</p>' if notice else ""
    return page(
        "Sign in",
        '<div class="login"><span class="mark">Support desk</span><div class="card">'
        "<h1>Sign in</h1>"
        '<p class="soft">Approve refunds and follow every conversation of your brands.</p>'
        f"{message}"
        '<form method="post" action="/login">'
        '<label for="email">Email</label>'
        '<input id="email" name="email" type="email" autocomplete="username" required autofocus>'
        '<label for="password">Password</label>'
        '<input id="password" name="password" type="password" autocomplete="current-password"'
        " required>"
        '<button class="main">Sign in</button></form></div></div>',
        style=LOGIN_STYLE,
        status=status_code,
    )


def _client_key(request: Request) -> str:
    host = request.client.host if request.client else "unknown"
    return f"ip:{host}"


def signed_in(request: Request) -> dict:
    """The approver behind a request, with what every page's menu shows."""
    who = _approver(request)
    if who is None:
        if request.url.path.startswith("/api/"):
            raise HTTPException(401, "Sign in first.")
        raise NotSignedIn()
    names = request.app.state.brand_names
    who["names"] = {tenant: names[tenant] for tenant in who["tenants"]}
    if not request.url.path.startswith("/api/"):
        with request.app.state.db.staff(who["tenants"]) as conn:
            who["waiting"] = conn.execute(
                "SELECT (SELECT count(*) FROM handovers WHERE state = 'open')"
                " + (SELECT count(*) FROM refund_requests"
                " WHERE state IN ('pending_approval', 'failed_final')) AS n"
            ).fetchone()["n"]
    return who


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
