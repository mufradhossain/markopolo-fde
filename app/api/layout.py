"""The look every staff page shares: one style, one menu, no script."""

from __future__ import annotations

import html
from datetime import UTC, datetime, timedelta, timezone

from fastapi.responses import HTMLResponse

DHAKA = timezone(timedelta(hours=6))
MENU = (
    ("/approvals", "Approvals"),
    ("/dashboard", "Dashboard"),
    ("/audit", "Audit"),
    ("/policies", "Policies"),
)
# Nothing on these pages runs or loads anything from anywhere else.
SECURITY = (
    "default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; media-src 'self';"
    " form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
)

STYLE = """
:root { --ink: #191919; --soft: #5b636d; --line: #e1e5ea; --page: #f5f6f8; --card: #fff;
  --accent: #1f5fbf; --tint: #eaf1fb; --good: #006c10; --bad: #b42318; --warn: #7a4d00; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--page); color: var(--ink);
  font: 15px/1.55 system-ui, -apple-system, "Segoe UI", "Noto Sans Bengali", "Nirmala UI",
  sans-serif; }
a { color: var(--accent); }
:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
header.top { background: var(--card); border-bottom: 1px solid var(--line); }
header.top > div { max-width: 72rem; margin: 0 auto; padding: 0 1.25rem; display: flex;
  flex-wrap: wrap; align-items: center; column-gap: 1.75rem; }
.mark { font-weight: 700; letter-spacing: -.01em; padding: .8rem 0; }
.menu { display: flex; gap: 1.25rem; overflow-x: auto; }
.menu a { color: var(--soft); text-decoration: none; padding: .85rem 0 .7rem;
  border-bottom: 2px solid transparent; white-space: nowrap; }
.menu a:hover { color: var(--ink); }
.menu a[aria-current] { color: var(--ink); font-weight: 600; border-color: var(--accent); }
.count { background: var(--accent); color: #fff; border-radius: 99px; font-size: .75rem;
  font-weight: 600; padding: .1rem .45rem; margin-left: .3rem; }
.who { margin-left: auto; display: flex; align-items: center; gap: .9rem; color: var(--soft);
  font-size: .88rem; }
main { max-width: 72rem; margin: 0 auto; padding: 1.75rem 1.25rem 4rem; }
h1 { font-size: 1.6rem; line-height: 1.25; letter-spacing: -.015em; margin: 0 0 .25rem; }
h2 { font-size: 1.1rem; margin: 0 0 .75rem; }
h3 { font-size: .95rem; margin: 1.1rem 0 .35rem; }
.lead { color: var(--soft); margin: 0 0 1.5rem; max-width: 42rem; }
.soft { color: var(--soft); }
.small { font-size: .86rem; }
.card { background: var(--card); border: 1px solid var(--line); border-radius: 10px;
  padding: 1.1rem 1.25rem; margin: 0 0 .9rem; }
.empty { color: var(--soft); text-align: center; padding: 2rem 1rem; }
.tag { display: inline-block; border-radius: 99px; padding: .12rem .6rem; font-size: .8rem;
  font-weight: 600; background: #eceff3; color: #3d454f; }
.tag.now { background: var(--tint); color: #174a96; }
.tag.good { background: #e4f3e6; color: var(--good); }
.tag.warn { background: #fdf0d5; color: var(--warn); }
.tag.bad { background: #fbe6e4; color: var(--bad); }
blockquote { margin: .6rem 0; padding: .55rem .85rem; background: var(--page); border-radius: 8px;
  overflow-wrap: anywhere; }
label { display: block; font-weight: 600; font-size: .88rem; margin: .9rem 0 .3rem; }
label.check { font-weight: 400; display: flex; gap: .5rem; align-items: center; }
input:not([type=checkbox]), select, textarea { font: inherit; color: inherit; background: #fff;
  border: 1px solid #b9c0c9; border-radius: 7px; padding: .5rem .65rem; width: 100%; }
textarea { line-height: 1.5; resize: vertical; }
button { font: inherit; font-weight: 600; cursor: pointer; border-radius: 7px; background: #fff;
  color: var(--ink); border: 1px solid #b9c0c9; padding: .48rem 1rem; }
button:hover { border-color: var(--ink); }
button.main { background: var(--accent); border-color: var(--accent); color: #fff; }
button.main:hover { background: #174a96; }
button.stop { color: var(--bad); }
.who button { font-weight: 400; padding: .3rem .7rem; }
.buttons { display: flex; flex-wrap: wrap; gap: .5rem; align-items: center; margin-top: .8rem; }
.notice { background: #fbe6e4; color: var(--bad); border-radius: 8px; padding: .65rem .9rem;
  margin: 0 0 1rem; }
.done { background: #e4f3e6; color: var(--good); border-radius: 8px; padding: .65rem .9rem;
  margin: 0 0 1rem; }
summary { cursor: pointer; color: var(--soft); font-size: .88rem; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; font: .82rem/1.5 ui-monospace, Consolas,
  monospace; background: var(--page); border-radius: 8px; padding: .75rem; margin: .5rem 0 0; }
audio { width: 100%; max-width: 24rem; display: block; margin: .5rem 0; }
@media (max-width: 40rem) { .who span { display: none; } .menu { order: 2; width: 100%; } }
"""


def page(
    title: str,
    body: str,
    *,
    who: dict | None = None,
    here: str = "",
    style: str = "",
    head: str = "",
    status: int = 200,
) -> HTMLResponse:
    """A whole page. With `who` it carries the menu; the sign-in page has none."""
    top = _top(who, here) if who else ""
    document = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{html.escape(title)} · Support desk</title><style>{STYLE}{style}</style>{head}"
        f"</head><body>{top}<main>{body}</main></body></html>"
    )
    return HTMLResponse(
        document,
        status_code=status,
        headers={"Content-Security-Policy": SECURITY, "Cache-Control": "no-store"},
    )


def _top(who: dict, here: str) -> str:
    links = ""
    for path, label in MENU:
        count = who.get("waiting", 0) if path == "/approvals" else 0
        links += (
            f'<a href="{path}"{" aria-current=page" if path == here else ""}>{label}'
            + (f'<span class="count" title="waiting for a person">{count}</span>' if count else "")
            + "</a>"
        )
    return (
        '<header class="top"><div><span class="mark">Support desk</span>'
        f'<nav class="menu" aria-label="Main">{links}</nav>'
        f'<div class="who"><span>{html.escape(who["name"])}</span>'
        '<form method="post" action="/logout"><button>Sign out</button></form></div>'
        "</div></header>"
    )


def options(choices: dict[str, str], chosen: str) -> str:
    return "".join(
        f'<option value="{html.escape(value)}"{" selected" if value == chosen else ""}>'
        f"{html.escape(label)}</option>"
        for value, label in choices.items()
    )


def mask_phone(value: str) -> str:
    """Phone numbers are masked on screen; they are still in the audit record."""
    digits = value.lstrip("+")
    if len(digits) <= 8:
        return "••••"
    return f"{digits[:4]}••••{digits[-3:]}"


def when(value: datetime | None) -> str:
    """A time as people in Dhaka read it."""
    return value.astimezone(DHAKA).strftime("%d %b %Y, %H:%M") if value else ""


def ago(value: datetime) -> str:
    minutes = int((datetime.now(UTC) - value).total_seconds()) // 60
    if minutes < 1:
        return "just now"
    if minutes < 60:
        return f"{minutes} min ago"
    if minutes < 48 * 60:
        return f"{minutes // 60} h ago"
    return f"{minutes // (24 * 60)} days ago"
