"""The staff pages: one menu everywhere, plain words for every code, and no script."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pytest

from app.ai import assist, vision
from app.api import staff, words
from app.core import intents
from app.core.policy import rules_on
from tests.support import policy_text
from tests.test_approver import E01, E07, login, password

ROOT = Path(__file__).resolve().parents[1]
PAGES = ("/approvals", "/dashboard", "/audit", "/policies")


@pytest.fixture
def desk(client):
    client.post("/webhook", json=E01)
    client.post("/webhook", json=E07)
    login(client, "approver@example.invalid", password())
    return client


@pytest.mark.parametrize("path", PAGES)
def test_every_page_has_the_menu_and_runs_nothing(desk, path: str) -> None:
    shown = desk.get(path)
    assert shown.status_code == 200
    for other in PAGES:
        assert f'href="{other}"' in shown.text
    assert f'href="{path}" aria-current=page' in shown.text
    assert "Sign out" in shown.text and "<script" not in shown.text
    policy = shown.headers["content-security-policy"]
    assert "default-src 'none'" in policy and "frame-ancestors 'none'" in policy


def test_every_reason_has_a_sentence() -> None:
    kinds = "cancel|refund|address|order|status|policy|photo|voice|handover|refused|event|reply"
    used: set[str] = set()
    for path in [*(ROOT / "app" / "core").glob("*.py"), *(ROOT / "app" / "ai").glob("*.py")]:
        text = path.read_text(encoding="utf-8")
        used |= set(re.findall(rf'"((?:{kinds}|action)\.[a-z_]+)"', text))
    assert len(used) > 40
    assert used - set(words.REASONS) == set()
    assert {kind for kind, _ in assist.UNCLEAR.values()} <= set(words.REASONS)


def test_every_state_and_verdict_has_words() -> None:
    schema = (ROOT / "app" / "db" / "schema" / "002_money.sql").parent / "001_init.sql"
    states = re.search(r"state IN \(\s*('awaiting_photo'.*?)\)", schema.read_text("utf-8"), re.S)
    assert set(re.findall(r"'(\w+)'", states[1])) == set(words.STATES)
    verdicts = {vision.DAMAGE_SEEN, vision.NO_DAMAGE, vision.OTHER_ITEM, vision.UNCLEAR}
    assert verdicts | {vision.WRITING} == set(staff.OPINIONS)


def test_the_audit_reads_like_a_story(desk) -> None:
    shown = desk.get("/audit").text
    assert "Someone tried to give the system orders" in shown and "Attack blocked" in shown
    assert "A refund request was opened for order ORD-2001." in shown
    assert "no AI used" in shown and "8801711000001" not in shown
    attacks = desk.get("/audit?show=attacks").text
    assert "Attack blocked" in attacks and "ORD-2001" not in attacks.split("Search</button>")[1]
    assert "Nothing was found" in desk.get("/audit?brand=bytekart").text
    # A brand that is not on the account, or a made-up filter, is not an error.
    assert desk.get("/audit?brand=nobody&show=whatever").status_code == 200


def test_what_customers_write_stays_text(client) -> None:
    client.post("/webhook", json={**E01, "text": "ORD-2001 torn <img src=x onerror=alert(1)>"})
    login(client, "approver@example.invalid", password())
    for path in PAGES:
        assert "<img src=x" not in client.get(path).text


def test_a_policy_is_explained_and_its_gaps_are_named() -> None:
    today = date(2026, 12, 25)
    follows, missing = words.policy(rules_on(policy_text("aurora"), today))
    assert "Returns: within 10 days of delivery." in follows
    assert "Sale items: within 3 days. Sarees count as sale items in December." in follows
    assert missing == ["Cancellations", "Address changes", "Warranty"]
    follows, missing = words.policy(rules_on(policy_text("bytekart"), today))
    assert "Orders can be cancelled until they ship." in follows and missing == []
    follows, _ = words.policy(rules_on(policy_text("greenleaf"), today))
    assert "Cash-on-delivery orders can be cancelled until they are delivered." in follows


def test_a_policy_is_checked_before_it_is_saved(desk) -> None:
    text = policy_text("bytekart").replace("7 days", "21 days")
    form = {"tenant": "bytekart", "effective_on": str(date(2030, 1, 5)), "text": text}
    checked = desk.post("/policies", data=form).text
    assert "within 21 days" in checked and "Nothing is saved yet" in checked
    assert "Save, in effect from 5 Jan 2030" in checked
    saved = desk.post("/policies", data={**form, "confirm": "true"}).text
    assert "Saved as version 2" in saved and "(not yet)" in saved
    assert "added by Group approver" in saved
    past = desk.post("/policies", data={**form, "effective_on": "2020-01-01"})
    assert past.status_code == 422 and "cannot be in the past" in past.text


def test_brand_names_are_the_policies_titles() -> None:
    assert set(intents.BRAND_NAMES) == {"aurora", "bytekart", "greenleaf"}
