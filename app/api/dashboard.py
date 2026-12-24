"""The dashboard: cost, speed, failures and pending approvals per brand, with alerts.

Plain HTML and inline SVG without any script. A signed-in approver sees only their own
brands, through the same staff scope as every other page.
"""

from __future__ import annotations

import html
from typing import Any, Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.api.approver import _page
from app.api.staff import signed_in
from app.core import monitor

router = APIRouter(tags=["dashboard"])
Period = Literal["hour", "day", "week"]
NAMES = {"hour": "Last hour", "day": "Last 24 hours", "week": "Last 7 days"}
STATES = {
    "awaiting_photo": "Waiting for a photo",
    "pending_approval": "Waiting for approval",
    "approved": "Approved, being paid",
    "processing": "Being paid",
    "failed_retryable": "Being paid again",
    "unknown": "Checking with the provider",
    "failed_final": "Could not be paid",
    "succeeded": "Paid",
    "rejected": "Rejected",
}
COLUMN_NAMES = {"hour": "5 minutes", "day": "hour", "week": "day"}

# Ink and surface, one accent for data, and two status colours that never appear without
# their word beside them.
STYLE = """
<style>
body { max-width: 72rem; background: #f9f9f9; color: #191919; }
nav.period { display: flex; gap: .25rem; flex-wrap: wrap; margin: 1rem 0; }
nav.period a { padding: .3rem .75rem; border-radius: 6px; color: #191919; text-decoration: none; }
nav.period a[aria-current] { background: #191919; color: #fff; }
nav.period a:focus-visible, summary:focus-visible { outline: 2px solid #257de0; }
.alerts { list-style: none; padding: 0; margin: 1rem 0; }
.alerts li { background: #fff; border: 1px solid #f0c4c4; border-left: 4px solid #dc3c3d;
  border-radius: 6px; padding: .6rem .9rem; margin: .4rem 0; display: flex; gap: .75rem;
  align-items: center; flex-wrap: wrap; }
.alerts strong { min-width: 6.5rem; }
.alerts span { flex: 1 1 16rem; }
.alerts form button { margin: 0; padding: .25rem .6rem; }
.calm { color: #006c10; }
.brands { display: grid; gap: 1rem; grid-template-columns: repeat(auto-fit, minmax(20rem, 1fr)); }
.brand { background: #fff; border: 1px solid #e7e7e7; border-radius: 10px; padding: 1.1rem 1.2rem; }
.brand h2 { margin: 0 0 .75rem; font-size: 1.15rem; }
.brand h3 { margin: 1.25rem 0 .35rem; font-size: .9rem; font-weight: 600; }
.tiles { display: grid; grid-template-columns: 1fr 1fr; gap: 1rem 1.25rem; margin: 0; }
.tiles dt { color: #666; font-size: .85rem; }
.tiles dd { margin: 0; }
.value { font-size: 1.6rem; font-weight: 600; line-height: 1.25; }
.note { color: #666; font-size: .82rem; }
.meter { height: 8px; border-radius: 4px; margin: .3rem 0; overflow: hidden; background: #cce3fd; }
.meter i { display: block; height: 100%; background: #257de0; border-radius: 4px; }
.meter.near { background: #fdebc3; } .meter.near i { background: #fbb315; }
.meter.over { background: #f7d2d2; } .meter.over i { background: #dc3c3d; }
.brand table { width: 100%; border-collapse: collapse; font-size: .9rem; }
.brand td, .brand th { padding: .2rem 0; text-align: left; font-weight: 400; }
.brand :is(td, th):not(:first-child) { text-align: right; font-variant-numeric: tabular-nums; }
.brand thead th { color: #666; font-size: .8rem; }
.brand tr.zero { color: #767676; }
svg { display: block; width: 100%; height: auto; }
summary { cursor: pointer; color: #666; font-size: .82rem; margin-top: .3rem; }
</style>
"""


@router.get("/api/dashboard")
def dashboard_api(
    request: Request, period: Period = "day", who: dict = Depends(signed_in)
) -> dict[str, Any]:
    return _load(request, period, who)


def _load(request: Request, period: str, who: dict) -> dict[str, Any]:
    with request.app.state.db.staff(who["tenants"]) as conn:
        return {
            "period": period,
            "alerts": conn.execute(
                "SELECT alert_id, tenant, kind, message, created_at FROM alerts"
                " WHERE resolved_at IS NULL ORDER BY alert_id DESC LIMIT 50"
            ).fetchall(),
            "brands": [monitor.numbers(conn, tenant, period) for tenant in who["tenants"]],
        }


@router.post("/alerts/{alert_id}/resolve", include_in_schema=False)
def resolve(alert_id: int, request: Request, who: dict = Depends(signed_in)) -> RedirectResponse:
    with request.app.state.db.staff(who["tenants"]) as conn:
        conn.execute(
            "UPDATE alerts SET resolved_at = now(), resolved_by = %s"
            " WHERE alert_id = %s AND resolved_at IS NULL",
            (f"human:{who['approver_id']}", alert_id),
        )
    return RedirectResponse("/dashboard", status_code=303)


@router.get("/dashboard", include_in_schema=False)
def dashboard(
    request: Request, period: Period = "day", who: dict = Depends(signed_in)
) -> HTMLResponse:
    data = _load(request, period, who)
    names = request.app.state.brand_names
    links = "".join(
        f'<a href="/dashboard?period={key}"{" aria-current=page" if key == period else ""}>'
        f"{label}</a>"
        for key, label in NAMES.items()
    )
    return _page(
        "Dashboard",
        STYLE + '<h1>Dashboard</h1><p><a href="/approvals">Approvals</a> ·'
        ' <a href="/audit">Audit</a> · <a href="/policies">Policies</a></p>'
        + _alerts(data["alerts"], names)
        + f'<nav class="period" aria-label="Period">{links}</nav>'
        + '<div class="brands">'
        + "".join(_brand(brand, names[brand["tenant"]], period) for brand in data["brands"])
        + "</div>",
        head='<meta http-equiv="refresh" content="60">',
    )


def _alerts(alerts: list[dict], names: dict[str, str]) -> str:
    if not alerts:
        return '<p class="calm" role="status">✓ No alerts. Everything is within its limits.</p>'
    rows = "".join(
        f"<li><strong>⚠ {html.escape(names[a['tenant']])}</strong>"
        f"<span>{html.escape(a['message'])}</span>"
        # The monitor closes its own alerts. This one waits for a person.
        + (
            f'<form method="post" action="/alerts/{a["alert_id"]}/resolve">'
            "<button>Mark as handled</button></form>"
            if a["kind"] not in (*monitor.MANAGED, "refund_failed")
            else ""
        )
        + "</li>"
        for a in alerts
    )
    return f'<ul class="alerts" aria-label="Alerts">{rows}</ul>'


def _brand(b: dict[str, Any], name: str, period: str) -> str:
    cost, p95 = b["cost_per_message_usd"], b["p95_ms"]
    pending = str(b["pending_approvals"])
    oldest = b["oldest_pending_s"]
    late = oldest is not None and oldest > monitor.APPROVAL_WAIT_MINUTES * 60
    tiles = (
        _tile("Messages", f"{b['messages']:,}", f"{b['handovers']} handed to a person")
        + _tile(
            "Pending approvals",
            pending,
            f"{'⚠ ' if late else ''}oldest {monitor.age(oldest)}" if oldest is not None else "none",
        )
        + _limited(
            "Cost per message",
            None if cost is None else f"${cost:.4f}",
            cost,
            monitor.COST_LIMIT_USD,
            f"limit ${monitor.COST_LIMIT_USD}",
        )
        + _limited(
            "Slowest 5% of replies",
            None if p95 is None else f"{p95 / 1000:.1f} s",
            p95,
            monitor.SLOW_LIMIT_MS,
            f"limit 10 s, median {(b['median_ms'] or 0) / 1000:.1f} s",
        )
    )
    failures = "".join(
        f"<tr{'' if n else ' class=zero'}><td>{html.escape(kind)}</td><td>{n}</td></tr>"
        for kind, n in b["failures"].items()
    )
    refunds = "".join(
        f"<tr><td>{html.escape(STATES.get(r['state'], r['state']))}</td><td>{r['n']}</td>"
        f"<td>{r['amount_bdt']:,}</td></tr>"
        for r in b["refunds"]
    )
    return (
        f'<section class="brand" aria-label="{html.escape(name)}"><h2>{html.escape(name)}</h2>'
        f'<dl class="tiles">{tiles}</dl>'
        f"<h3>Messages per {COLUMN_NAMES[period]}</h3>{_columns(b['columns'], period)}"
        f"<h3>Failures</h3><table><tbody>{failures}</tbody></table>"
        "<h3>Refunds</h3>"
        + (
            "<table><thead><tr><th>State</th><th>Count</th><th>BDT</th></tr></thead>"
            f"<tbody>{refunds}</tbody></table>"
            if refunds
            else '<p class="note">None in this period.</p>'
        )
        + "</section>"
    )


def _tile(label: str, value: str, note: str) -> str:
    return (
        f'<div><dt>{label}</dt><dd><div class="value">{value}</div>'
        f'<div class="note">{html.escape(note)}</div></dd></div>'
    )


def _limited(label: str, shown: str | None, value: float | None, limit: float, note: str) -> str:
    """A number with a bar that is full when the limit is reached."""
    if shown is None or value is None:
        return _tile(label, "–", "no messages yet")
    share = value / limit
    level = "over" if share > 1 else "near" if share > 0.8 else ""
    word = {"over": "⚠ over the ", "near": "close to the ", "": ""}[level]
    return (
        f'<div><dt>{label}</dt><dd><div class="value">{shown}</div>'
        f'<div class="meter {level}" role="img" aria-label="{share:.0%} of the limit">'
        f'<i style="width:{min(share, 1):.0%}"></i></div>'
        f'<div class="note">{word}{html.escape(note)}</div></dd></div>'
    )


def _columns(counts: list[int], period: str) -> str:
    """One column per slice of the period, oldest on the left."""
    width, height, floor = 320, 84, 66
    top = max([*counts, 1])
    slot = (width - 26) / len(counts)
    thick = min(24.0, slot - 2)
    unit = {"hour": ("min", 5), "day": ("h", 1), "week": ("days", 1)}[period]
    marks = []
    for n, count in enumerate(counts):
        x = 26 + n * slot + (slot - thick) / 2
        back = (len(counts) - n) * unit[1]
        tall = count / top * (floor - 10)
        r = min(4.0, thick / 2, tall)
        bar = (
            f'<path fill="#257de0" d="M{x:.1f} {floor}V{floor - tall + r:.1f}'
            f"Q{x:.1f} {floor - tall:.1f} {x + r:.1f} {floor - tall:.1f}"
            f"H{x + thick - r:.1f}Q{x + thick:.1f} {floor - tall:.1f} {x + thick:.1f}"
            f' {floor - tall + r:.1f}V{floor}Z"/>'
            if count
            else ""
        )
        marks.append(
            f"<g><title>{count} message{'' if count == 1 else 's'},"
            f" {back} to {back - unit[1]} {unit[0]} ago</title>{bar}"
            f'<rect x="{26 + n * slot:.1f}" y="0" width="{slot:.1f}" height="{floor}"'
            ' fill="transparent"/></g>'
        )
    start = {"hour": "1 h ago", "day": "24 h ago", "week": "7 days ago"}[period]
    label = 'font-size="10" fill="#666"'
    rows = "".join(
        f"<tr><td>{(len(counts) - n) * unit[1]} {unit[0]} ago</td><td>{count}</td></tr>"
        for n, count in enumerate(counts)
        if count
    )
    return (
        f'<svg viewBox="0 0 {width} {height}" role="img"'
        f' aria-label="{sum(counts)} messages, at most {max(counts)} in one column">'
        f'<line x1="26" y1="10" x2="{width}" y2="10" stroke="#e7e7e7"/>{"".join(marks)}'
        f'<line x1="26" y1="{floor}" x2="{width}" y2="{floor}" stroke="#c2c2c2"/>'
        f'<text x="20" y="13" text-anchor="end" {label}>{top}</text>'
        f'<text x="20" y="{floor + 3}" text-anchor="end" {label}>0</text>'
        f'<text x="26" y="{height - 3}" {label}>{start}</text>'
        f'<text x="{width}" y="{height - 3}" text-anchor="end" {label}>now</text></svg>'
        + (
            f"<details><summary>Show the numbers</summary><table>{rows}</table></details>"
            if rows
            else ""
        )
    )
