"""The audit: what was asked, what was answered, why, and every call for a refund."""

from __future__ import annotations

import html
import json
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse

from app.api import words
from app.api.approver import signed_in
from app.api.layout import mask_phone, options, page, when
from app.api.staff import photo_block, voice_player

router = APIRouter(tags=["audit"])
LIMIT = 100

# What the list can be narrowed to: its label, and the condition behind it.
SHOW = {
    "": ("Everything", "true"),
    "changes": (
        "Something was changed or decided",
        "(d.actor LIKE 'human:%%' OR EXISTS (SELECT 1 FROM actions a WHERE a.decision_id ="
        " d.decision_id AND a.kind <> 'handover'))",
    ),
    "people": ("Passed to a person", "d.outcome = 'handover'"),
    "attacks": ("Attacks", "'attack_detected' = ANY(d.flags)"),
    "stopped": ("AI replies stopped by a check", "d.details->'ai' ? 'reply_not_used'"),
}
STYLE = """
.filter { display: grid; gap: .75rem; align-items: end; margin-bottom: 1.25rem;
  grid-template-columns: repeat(auto-fit, minmax(11rem, 1fr)); }
.filter label { margin-top: 0; }
.meta { display: flex; flex-wrap: wrap; gap: .3rem .8rem; align-items: center;
  color: var(--soft); font-size: .86rem; }
.meta .right { margin-left: auto; }
.talk { display: grid; grid-template-columns: 5.5rem 1fr; gap: .45rem .9rem; margin: .8rem 0; }
.talk dt { color: var(--soft); font-size: .88rem; padding-top: .1rem; }
.talk dd { margin: 0; overflow-wrap: anywhere; }
.steps { margin: .6rem 0 0; padding-left: 1.1rem; } .steps li { margin: .25rem 0; }
@media (max-width: 34rem) { .talk { grid-template-columns: 1fr; gap: .1rem; }
  .talk dd { margin-bottom: .5rem; } }
"""


def _trail(
    request: Request,
    who: dict,
    order: str = "",
    decision_id: int | None = None,
    brand: str = "",
    show: str = "",
) -> dict:
    where, params = [SHOW.get(show, SHOW[""])[1]], []
    if decision_id:
        where, params = [*where, "d.decision_id = %s"], [*params, decision_id]
    if order:
        where, params = [*where, "d.order_id = %s"], [*params, order.strip().upper()]
    if brand:
        where, params = [*where, "d.tenant = %s"], [*params, brand]
    with request.app.state.db.staff(who["tenants"]) as conn:
        decisions = conn.execute(
            "SELECT d.*, coalesce((SELECT jsonb_agg(jsonb_build_object('kind', a.kind,"
            " 'order_id', a.order_id, 'params', a.params)) FROM actions a"
            " WHERE a.decision_id = d.decision_id), '[]') AS actions"
            f" FROM decisions d WHERE {' AND '.join(where)}"
            f" ORDER BY d.decision_id DESC LIMIT {LIMIT}",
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
        row["customer"] = mask_phone(row["customer"])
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
    brand: str = "",
    show: str = "",
    who: dict = Depends(signed_in),
) -> HTMLResponse:
    trail = _trail(request, who, order, decision, brand, show)
    names = who["names"]
    found = [_refund(row, names) for row in trail["refunds"]]
    found += [_entry(row, names) for row in trail["decisions"]]
    if len(trail["decisions"]) == LIMIT:
        found.append(f'<p class="empty">These are the latest {LIMIT}. Search for an older one.</p>')
    e = html.escape
    return page(
        "Audit",
        "<h1>Audit</h1>"
        '<p class="lead">Every message, what we answered, and why. Nothing here can be edited.</p>'
        '<form class="card filter" method="get" action="/audit">'
        f'<div><label for="order">Order ID</label><input id="order" name="order"'
        f' placeholder="ORD-2001" value="{e(order)}"></div>'
        '<div><label for="brand">Brand</label><select id="brand" name="brand">'
        f"{options({'': 'All brands', **names}, brand)}</select></div>"
        '<div><label for="show">Show</label><select id="show" name="show">'
        f"{options({key: label for key, (label, _) in SHOW.items()}, show)}</select></div>"
        '<div><button class="main">Search</button></div></form>'
        + ("".join(found) or '<div class="card empty">Nothing was found.</div>'),
        who=who,
        here="/audit",
        style=STYLE,
    )


def _tag(text: str, colour: str = "") -> str:
    return f'<span class="tag {colour}">{html.escape(text)}</span>'


def _entry(d: dict[str, Any], names: dict[str, str]) -> str:
    e = html.escape
    details = d["details"]
    tags = [_tag(*words.FLAGS[flag]) for flag in d["flags"] if flag in words.FLAGS]
    if (d["event_id"] or "").startswith("smoke-"):
        tags.append(_tag("Automatic check after a release"))
    head = (
        f'<div class="meta"><strong>{e(names[d["tenant"]])}</strong><span>{when(d["decided_at"])}'
        f"</span><span>{e(d['customer'])}</span>{''.join(tags)}"
        f'<a class="right" href="/audit?decision={d["decision_id"]}">#{d["decision_id"]}</a></div>'
    )
    raw = json.dumps(
        {
            "outcome": d["outcome"], "reason": d["reason"], "actor": d["actor"],
            "details": details, "actions": d["actions"], "flags": d["flags"],
        },
        ensure_ascii=False, indent=1, default=str,
    )  # fmt: skip
    technical = f"<details><summary>Technical details</summary><pre>{e(raw)}</pre></details>"
    if d["actor"].startswith("human:"):
        done = {"refund.approve": "approved", "refund.reject": "rejected"}
        what = done.get(d["reason"], "asked to try again")
        note = f" Note: “{details['note']}”" if details.get("note") else ""
        said = (
            f"{details['by']} {what} the refund of BDT {details['amount_bdt']:,} for order"
            f" {d['order_id']}.{note}"
        )
        return f'<article class="card">{head}<p>{e(said)}</p>{technical}</article>'

    ai = details.get("ai") or {}
    cost = sum((details.get(k) or {}).get("cost_usd") or 0 for k in ("ai", "photo", "voice"))
    facts = [words.model_name(d["actor"])] if d["reply"] else []
    if d["policy_version"]:
        facts.append(f"policy version {d['policy_version']}")
    if d["latency_ms"] is not None:
        seconds = d["latency_ms"] / 1000
        facts.append(f"answered in {seconds:.1f} s" if seconds >= 0.1 else "answered at once")
    facts.append(f"AI cost ${cost:.4f}" if cost else "no AI used")
    rows = [
        ("Customer", e(d["input_text"]) or '<span class="soft">(no words)</span>'),
        ("We replied", e(d["reply"] or "nothing")),
        ("Why", e(words.REASONS.get(d["reason"], d["reason"]))),
    ]
    if d["actions"]:
        did = [words.ACTIONS[a["kind"]].format(order=a["order_id"] or "") for a in d["actions"]]
        rows.append(("We did", e("; ".join(did)) + "."))
    if ai.get("reply_not_used"):
        rows.append(
            (
                "Stopped",
                f"The AI's own reply was not sent: {e(words.stopped(ai['reply_not_used']))}.",
            )
        )
    talk = "".join(f"<dt>{name}</dt><dd>{text}</dd>" for name, text in rows)
    return (
        f'<article class="card">{head}<dl class="talk">{talk}</dl>'
        f"{voice_player(details.get('voice'))}"
        f'<p class="soft small">{e(" · ".join(facts))}</p>{technical}</article>'
    )


def _refund(r: dict[str, Any], names: dict[str, str]) -> str:
    e = html.escape
    label, colour = words.STATES[r["state"]]
    steps = "".join(
        f"<li>{e(words.ATTEMPTS.get((c['kind'], c['result']), c['result']))}"
        f' <span class="soft small">{when(datetime.fromisoformat(c["at"]))},'
        f" HTTP {c['http_status'] or 'none'}, {c['latency_ms'] or '?'} ms</span></li>"
        for c in r["provider_calls"]
    )
    decided = (
        f"<p>Decided by {e(r['decided_name'])}, {when(r['decided_at'])}."
        f"{' Note: “' + e(r['decision_note']) + '”' if r['decision_note'] else ''}</p>"
        if r["decided_name"]
        else "<p>Nobody has decided yet.</p>"
    )
    return (
        f'<article class="card"><div class="meta"><strong>Refund for {e(r["order_id"])}</strong>'
        f"<span>{e(names[r['tenant']])}</span><span>BDT {r['amount_bdt']:,}</span>"
        f"{_tag(label, colour)}</div>{decided}{photo_block(r)}"
        + (f'<h3>Payment</h3><ol class="steps">{steps}</ol>' if steps else "")
        + (
            f'<p class="soft small">The provider\'s number: {e(r["provider_refund_id"])}</p>'
            if r["provider_refund_id"]
            else ""
        )
        + "</article>"
    )
