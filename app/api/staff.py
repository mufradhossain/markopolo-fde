"""What approvers do and look up: decisions on refunds, the audit, and policy versions.

Every route needs a signed-in approver and reads through the staff scope of that person's
brands, so another brand's request is "not found" and never "not allowed". The session
cookie is SameSite=Lax: a form on another site cannot post with it.
"""

from __future__ import annotations

import hashlib
import html
import json
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field

from app.api.approver import _approver, _mask_phone, _page, photo_block, voice_player
from app.core import approvals, policy

router = APIRouter(tags=["staff"])
DHAKA = timezone(timedelta(hours=6))
MAX_POLICY_CHARS = 20_000


class NotSignedIn(Exception):
    """Pages send the person to the sign-in form; the API answers 401."""


def signed_in(request: Request) -> dict:
    who = _approver(request)
    if who is None:
        if request.url.path.startswith("/api/"):
            raise HTTPException(401, "Sign in first.")
        raise NotSignedIn()
    return who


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
    return [{**row, "customer": _mask_phone(row["customer"])} for row in rows]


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
        return _page(
            "Not changed",
            f'<h1>Nothing was changed</h1><p class="notice" role="alert">'
            f'{html.escape(error.detail)}</p><p><a href="/approvals">Back</a></p>',
            error.status,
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


# ------------------------------------------------------------------------ audit


def _trail(request: Request, who: dict, order: str, decision_id: int | None) -> dict:
    where, params = ("d.decision_id = %s", [decision_id]) if decision_id else ("true", [])
    if order:
        where, params = "d.order_id = %s", [order.strip().upper()]
    with request.app.state.db.staff(who["tenants"]) as conn:
        decisions = conn.execute(
            "SELECT d.*, coalesce((SELECT jsonb_agg(jsonb_build_object('kind', a.kind,"
            " 'order_id', a.order_id, 'params', a.params)) FROM actions a"
            " WHERE a.decision_id = d.decision_id), '[]') AS actions"
            f" FROM decisions d WHERE {where} ORDER BY d.decision_id DESC LIMIT 100",
            params,
        ).fetchall()
        refunds = []
        if order:
            refunds = conn.execute(
                "SELECT r.*, coalesce((SELECT jsonb_agg(jsonb_build_object('at', t.at, 'kind',"
                " t.kind, 'result', t.result, 'http_status', t.http_status, 'latency_ms',"
                " t.latency_ms) ORDER BY t.attempt_id) FROM refund_attempts t"
                " WHERE t.request_id = r.request_id), '[]') AS provider_calls"
                " FROM refund_requests r WHERE r.order_id = %s ORDER BY r.request_id",
                (order.strip().upper(),),
            ).fetchall()
    for row in [*decisions, *refunds]:
        row["customer"] = _mask_phone(row["customer"])
        row.pop("lease_token", None)
    return {"decisions": decisions, "refunds": refunds}


@router.get("/api/audit")
def audit_api(
    request: Request,
    order: str = "",
    decision: int | None = None,
    who: dict = Depends(signed_in),
) -> dict:
    return _trail(request, who, order, decision)


@router.get("/audit", include_in_schema=False)
def audit_page(
    request: Request,
    order: str = "",
    decision: int | None = None,
    who: dict = Depends(signed_in),
) -> HTMLResponse:
    trail = _trail(request, who, order, decision)
    e = html.escape
    blocks = [
        '<h1>Audit</h1><p><a href="/approvals">Approvals</a></p>'
        '<form method="get" action="/audit"><label for="order">Order ID</label>'
        f'<input id="order" name="order" value="{e(order)}"> <button>Find</button></form>'
    ]
    for r in trail["refunds"]:
        calls = "".join(
            f"<li>{e(str(c['at'])[:19])} · {e(c['kind'])}: {e(c['result'])}"
            f" (HTTP {c['http_status'] or 'none'}, {c['latency_ms'] or '?'} ms)</li>"
            for c in r["provider_calls"]
        )
        blocks.append(
            f'<div class="card"><strong>Refund #{r["request_id"]} · {e(r["tenant"])} · '
            f"{e(r['order_id'])} · BDT {r['amount_bdt']:,} · {e(r['state'])}</strong>"
            f"<div>Decided by {e(r['decided_name'] or 'nobody yet')}"
            f" {e(_time(r['decided_at']))} {e(r['decision_note'])}</div>"
            f"<div>Provider refund: {e(r['provider_refund_id'] or 'none')}</div>"
            f"{photo_block(r)}<ul>{calls}</ul></div>"
        )
    for d in trail["decisions"]:
        detail = json.dumps(
            {"details": d["details"], "actions": d["actions"], "flags": d["flags"]},
            ensure_ascii=False,
            indent=1,
            default=str,
        )
        blocks.append(
            f'<div class="card"><strong>#{d["decision_id"]} · {e(d["tenant"])} · '
            f"{e(d['outcome'])} · {e(d['reason'])}</strong> <small>{e(_time(d['decided_at']))} · "
            f"{e(d['customer'])} · by {e(d['actor'])} · policy v{d['policy_version']}</small>"
            f"<div>Message: {e(d['input_text'] or '-')}</div>"
            f"{voice_player(d['details'].get('voice'))}"
            f"<div>Reply: {e(d['reply'] or '-')}</div>"
            f"<details><summary>Inputs and checks</summary><pre>{e(detail)}</pre></details></div>"
        )
    return _page("Audit", "".join(blocks))


def _time(value: datetime | None) -> str:
    return value.astimezone(DHAKA).strftime("%d %b %Y %H:%M:%S") if value else ""


# --------------------------------------------------------------------- policies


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
            "SELECT version, effective_on, text, created_by FROM policy_versions"
            " WHERE tenant = %s ORDER BY effective_on DESC, version DESC",
            (tenant,),
        ).fetchall()
    today = datetime.now(DHAKA).date()
    current = next(v for v in versions if v["effective_on"] <= today)
    result = result or {}
    message = ""
    if "error" in result:
        message = f'<p class="notice" role="alert">{e(result["error"])}</p>'
    elif result:
        rules = "".join(
            f"<li>{e(name.replace('_', ' '))}: {e(str(value))}</li>"
            for name, value in result["understood"].items()
        )
        head = (
            f"Saved as version {result['version']}, from {result['effective_on']}."
            if result["saved"]
            else "Nothing is saved yet. This is what the service understood:"
        )
        message = (
            f'<div class="card" role="status"><strong>{e(head)}</strong><ul>{rules}</ul>'
            "Anything missing from this list will be decided by a person.</div>"
        )
    draft = new.text if new and not result.get("saved") else current["text"]
    preview = bool(result) and "error" not in result and not result["saved"]
    tabs = " · ".join(f'<a href="/policies?tenant={e(t)}">{e(t)}</a>' for t in who["tenants"])
    listed = "".join(
        f"<details><summary>Version {v['version']}, from {v['effective_on']}"
        f"{' (in effect)' if v is current else ''} <small>{e(v['created_by'])}</small></summary>"
        f"<pre>{e(v['text'])}</pre></details>"
        for v in versions
    )
    day = new.effective_on if new else today
    return _page(
        "Policies",
        f'<h1>Policies: {e(tenant)}</h1><p><a href="/approvals">Approvals</a> · {tabs}</p>{message}'
        '<form method="post" action="/policies">'
        f'<input type="hidden" name="tenant" value="{e(tenant)}">'
        '<label for="effective_on">In effect from</label>'
        f'<input id="effective_on" name="effective_on" type="date" value="{day}" min="{today}">'
        '<label for="text">Policy text</label>'
        f'<textarea id="text" name="text" rows="14">{e(draft)}</textarea>'
        '<button type="submit">Check it</button> '
        + (
            '<button type="submit" name="confirm" value="true">Save this version</button>'
            if preview
            else ""
        )
        + f"</form><h2>Versions</h2>{listed}",
        status,
    )
