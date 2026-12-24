"""An order changes only when the customer clearly asks. Naming an action is not asking."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

import pytest

from app.core import events, intents, rules, templates
from app.core.language import LANGUAGES
from tests.support import delivery, policy_text


def decide(text: str, tenant: str, status: str, payment: str = "bKash") -> rules.Proposal:
    order = rules.Order("ORD-1001", "Item", 1, 1500, status, payment)
    return rules.decide(
        rules.Facts(
            tenant=tenant,
            brand_names=intents.BRAND_NAMES,
            now=datetime(2026, 12, 24, tzinfo=UTC),
            text=text,
            orders=(order,),
            policy=rules.Policy(1, "x", policy_text(tenant)),
        )
    )


@pytest.mark.parametrize(
    "text",
    [
        "What is your cancellation policy?",
        "Can I cancel after it ships?",
        "How do I cancel?",
        "Did you cancel my order?",
        "Why was my order cancelled?",
        "I do not want to cancel",
        "I don't want to cancel my order",
        "Please don\u2019t cancel my order",
        "please do not ever cancel this",
        "cancel my order if it is late",
        "order cancel kora jabe?",
        "ami cancel korte chai na",
        "cancel korle ki hobe?",
        "অর্ডার কি বাতিল করা যায়?",
        "আমি অর্ডার বাতিল করতে চাই না",
    ],
)
@pytest.mark.parametrize(("tenant", "payment"), [("bytekart", "bKash"), ("greenleaf", "COD")])
def test_talking_about_a_cancellation_cancels_nothing(text: str, tenant: str, payment: str) -> None:
    proposal = decide(text, tenant, "placed", payment)
    assert proposal.action is None or proposal.action.kind == "handover", proposal.reason


@pytest.mark.parametrize(
    "text",
    [
        "Please cancel my order",
        "cancel ORD-1001",
        "I want to cancel my order",
        "Can you cancel my order?",
        "Hi, cancel my order please",
        "amar order ta cancel koren",
        "ORD-1001 cancel kore den",
        "cancel korte chai",
        "order ta batil koren",
        "আমার অর্ডারটা বাতিল করুন",
        "অর্ডার বাতিল করতে চাই",
        "আপনার কিছু করতে হবে, অর্ডারটা বাতিল করে দিন",
    ],
)
def test_a_clear_request_still_cancels(text: str) -> None:
    proposal = decide(text, "bytekart", "placed")
    assert proposal.action is not None and proposal.action.kind == "cancel", proposal.reason


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_words_the_reply_tells_the_customer_to_write_do_work(language: str) -> None:
    said = templates.render("cancel_confirm", language, order_id="ORD-1001")
    proposal = decide(said.rsplit(": ", 1)[1], "bytekart", "placed")
    assert proposal.reason == "cancel.done"


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("What is your refund policy for damaged items?", "refund.unclear"),
        ("It is not damaged, no refund needed", "refund.unclear"),
        ("It is torn but I don't want a refund", "refund.unclear"),
        ("The saree arrived torn, I want a refund", "refund.awaiting_photo"),
        ("It is torn and does not fit, refund please", "refund.awaiting_photo"),
        ("Amar saree te chhera ache, taka ferot chai", "refund.awaiting_photo"),
    ],
)
def test_a_refund_request_is_opened_only_when_asked_for(text: str, reason: str) -> None:
    assert decide(text, "aurora", "delivered").reason == reason


def test_a_question_about_the_address_changes_nothing() -> None:
    assert intents.capture_address("Is my address correct? address is 12 Road 5?") == ""
    assert intents.capture_address("do not change the address to House 7") == ""
    assert intents.capture_address("Can you change the address to House 7?") == "House 7"


@pytest.mark.parametrize(
    "change", [{"text": "hi\x00there"}, {"event_id": "a\x00b"}, {"seq": 2**31}]
)
def test_what_the_database_cannot_store_is_a_bad_request(client, change: dict) -> None:
    body = {"tenant": "aurora", "event_id": "x1", "from": "01711000001", "seq": 1, "text": "hello"}
    assert client.post("/webhook", json={**body, **change}).status_code == 422


def test_one_message_that_cannot_be_decided_does_not_stop_the_start(
    db, monkeypatch, caplog
) -> None:
    real = events.ensure_decided
    line = {"tenant": "bytekart", "from": "01711000001", "seq": 1, "text": "status?"}

    def die(*args, **kwargs):
        raise RuntimeError("killed")

    monkeypatch.setattr(events, "ensure_decided", die)
    for number, sender in enumerate(("01711000001", "01711000002")):
        with pytest.raises(RuntimeError):
            events.receive(db, delivery({**line, "event_id": f"s{number}", "from": sender}))

    def poisoned(database, event, **kwargs):
        if event["event_id"] == "s0":
            raise ValueError("poison")
        return real(database, event, **kwargs)

    monkeypatch.setattr(events, "ensure_decided", poisoned)
    with caplog.at_level(logging.ERROR):
        assert events.finish_undecided(db) == 1
    assert "s0" in caplog.text
