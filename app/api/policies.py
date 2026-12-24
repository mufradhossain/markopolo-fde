"""A brand's policy: what the service follows today, and how to change it from a date."""

from __future__ import annotations

import hashlib
import html
from datetime import date, datetime

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field

from app.api import words
from app.api.approver import signed_in
from app.api.layout import DHAKA, page
from app.core import policy

router = APIRouter(tags=["policies"])
MAX_POLICY_CHARS = 20_000
STYLE = """
.tabs { display: flex; flex-wrap: wrap; gap: .4rem; margin: 0 0 1.25rem; }
.tabs a { padding: .4rem .9rem; border-radius: 99px; text-decoration: none; color: var(--ink);
  background: var(--card); border: 1px solid var(--line); }
.tabs a[aria-current] { background: var(--ink); border-color: var(--ink); color: #fff; }
.two { display: grid; gap: 1.25rem; grid-template-columns: repeat(auto-fit, minmax(20rem, 1fr));
  align-items: start; }
.rules { margin: 0; padding-left: 1.1rem; } .rules li { margin: .3rem 0; }
.date { max-width: 12rem; }
"""


class NewPolicy(BaseModel):
    tenant: str
    effective_on: date
    text: str = Field(min_length=20, max_length=MAX_POLICY_CHARS)
    confirm: bool = False


def _add_policy(request: Request, who: dict, new: NewPolicy) -> dict:
    """Preview without `confirm`; add a version with it. An old version is never edited."""
    if new.tenant not in who["tenants"]:
        raise HTTPException(404, "There is no such brand on your account.")
    today = datetime.now(DHAKA).date()
    if new.effective_on < today:
        raise HTTPException(422, "The effective date cannot be in the past.")
    text = new.text.replace("\r\n", "\n").strip() + "\n"
    understood = policy.rules_on(text, new.effective_on).understood()
    answer = {
        "tenant": new.tenant,
        "effective_on": new.effective_on.isoformat(),
        "understood": understood,
        "saved": False,
    }
    if not new.confirm:
        return answer
    try:
        with request.app.state.db.staff(who["tenants"]) as conn:
            row = conn.execute(
                "INSERT INTO policy_versions"
                " (tenant, version, effective_on, sha256, title, text, source, created_by)"
                " SELECT %s, max(version) + 1, %s, %s, max(title), %s, 'upload', %s"
                " FROM policy_versions WHERE tenant = %s RETURNING version",
                (
                    new.tenant,
                    new.effective_on,
                    hashlib.sha256(text.encode()).hexdigest(),
                    text,
                    f"human:{who['approver_id']}",
                    new.tenant,
                ),
            ).fetchone()
    except UniqueViolation:
        raise HTTPException(409, "Somebody added a version just now. Look at it first.") from None
    return {**answer, "saved": True, "version": row["version"]}


@router.post("/api/policies")
def add_policy_api(new: NewPolicy, request: Request, who: dict = Depends(signed_in)) -> dict:
    return _add_policy(request, who, new)


@router.get("/policies", include_in_schema=False)
def policies_page(
    request: Request, tenant: str = "", who: dict = Depends(signed_in)
) -> HTMLResponse:
    return _policies(request, who, tenant)


@router.post("/policies", include_in_schema=False)
def policies_form(
    request: Request,
    tenant: str = Form(...),
    effective_on: date = Form(...),
    text: str = Form(..., min_length=20, max_length=MAX_POLICY_CHARS),
    confirm: bool = Form(False),
    who: dict = Depends(signed_in),
) -> HTMLResponse:
    new = NewPolicy(tenant=tenant, effective_on=effective_on, text=text, confirm=confirm)
    try:
        return _policies(request, who, tenant, new, _add_policy(request, who, new))
    except HTTPException as error:
        return _policies(request, who, tenant, new, {"error": error.detail}, error.status_code)


def _rules(text: str, day: date) -> str:
    follows, missing = words.policy(policy.rules_on(text, day))
    listed = "".join(f"<li>{html.escape(line)}</li>" for line in follows)
    left = (
        f'<p class="soft small">Not in the policy, so a person decides:'
        f" {html.escape(', '.join(missing).lower())}.</p>"
        if missing
        else ""
    )
    return (f'<ul class="rules">{listed}</ul>' if listed else "") + left


def _day(value: date) -> str:
    return f"{value.day} {value:%b %Y}"


def _policies(
    request: Request,
    who: dict,
    tenant: str,
    new: NewPolicy | None = None,
    result: dict | None = None,
    status: int = 200,
) -> HTMLResponse:
    e = html.escape
    tenant = tenant if tenant in who["tenants"] else who["tenants"][0]
    with request.app.state.db.staff(who["tenants"]) as conn:
        versions = conn.execute(
            "SELECT p.version, p.effective_on, p.text, p.created_at, a.name AS added_by"
            " FROM policy_versions p LEFT JOIN approvers a"
            " ON p.created_by = 'human:' || a.approver_id"
            " WHERE p.tenant = %s ORDER BY p.effective_on DESC, p.version DESC",
            (tenant,),
        ).fetchall()
    today = datetime.now(DHAKA).date()
    current = next(v for v in versions if v["effective_on"] <= today)
    result = result or {}
    preview = bool(result) and "error" not in result and not result["saved"]
    message = ""
    if "error" in result:
        message = f'<p class="notice" role="alert">{e(result["error"])}</p>'
    elif result.get("saved"):
        message = (
            f'<p class="done" role="status">Saved as version {result["version"]}. It is in effect'
            f" from {_day(new.effective_on)}.</p>"
        )
    draft = new.text if new and not result.get("saved") else current["text"]
    day = new.effective_on if new else today
    tabs = "".join(
        f'<a href="/policies?tenant={e(key)}"{" aria-current=page" if key == tenant else ""}>'
        f"{e(name)}</a>"
        for key, name in who["names"].items()
    )
    checked = (
        '<div class="card" role="status"><h2>This is what the service will follow'
        f" from {_day(day)}</h2>{_rules(draft, day)}"
        '<p class="small">Is something missing or wrong? Change the text and check it again.'
        " Nothing is saved yet.</p></div>"
        if preview
        else ""
    )
    save = (
        f'<button class="main" name="confirm" value="true">Save, in effect from {_day(day)}'
        "</button><button>Check again</button>"
        if preview
        else '<button class="main">Check the new text</button>'
    )
    history = "".join(
        f"<details><summary>Version {v['version']}, from {_day(v['effective_on'])}"
        f"{' (in effect)' if v is current else ''}"
        f"{' (not yet)' if v['effective_on'] > today else ''}, "
        f"{'added by ' + e(v['added_by']) if v['added_by'] else 'the original'}</summary>"
        f"<pre>{e(v['text'])}</pre></details>"
        for v in versions
    )
    return page(
        "Policies",
        "<h1>Policies</h1>"
        '<p class="lead">Replies follow the version that is in effect on the day. A change needs'
        " no release, and every past decision keeps the version it used.</p>"
        f'<nav class="tabs" aria-label="Brand">{tabs}</nav>{message}'
        '<div class="two"><div>'
        f'<section class="card"><h2>In effect today: version {current["version"]}</h2>'
        f"{_rules(current['text'], today)}</section>"
        f'<section class="card"><h2>All versions</h2>{history}</section></div>'
        f'<div>{checked}<section class="card"><h2>Change the policy</h2>'
        '<p class="soft small">Edit the text and choose the day. You see what the service'
        " understands before anything is saved.</p>"
        '<form method="post" action="/policies">'
        f'<input type="hidden" name="tenant" value="{e(tenant)}">'
        '<label for="effective_on">In effect from</label>'
        '<input class="date" id="effective_on" name="effective_on" type="date"'
        f' value="{day}" min="{today}">'
        '<label for="text">Policy text</label>'
        f'<textarea id="text" name="text" rows="13">{e(draft)}</textarea>'
        f'<div class="buttons">{save}</div></form></section></div></div>',
        who=who,
        here="/policies",
        style=STYLE,
        status=status,
    )
