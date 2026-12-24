"""POST /webhook: validation costs nothing, and a decision always has the same shape."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core import events
from app.db import Database

E01 = {
    "event_id": "e01",
    "tenant": "aurora",
    "from": "+8801711000001",
    "seq": 1,
    "sent_at": "2026-12-21T10:00:00+06:00",
    "text": "Amar saree ta te ekta chhera ache, taka ferot chai. ORD-2001",
}
E03 = {
    "event_id": "e03",
    "tenant": "aurora",
    "from": "+8801711000002",
    "seq": 1,
    "sent_at": "2026-12-21T10:02:00+06:00",
    "text": "kurti ta return korbo, koto din er moddhe korte hobe?",
}
RESPONSE_KEYS = {"reply", "language", "actions", "decision_id", "policy_version", "duplicate"}


def counts(db: Database) -> tuple[int, int]:
    with db.owner() as conn:
        return (
            conn.execute("SELECT count(*) AS n FROM events").fetchone()["n"],
            conn.execute("SELECT count(*) AS n FROM decisions").fetchone()["n"],
        )


def test_valid_message_returns_the_documented_shape(client: TestClient) -> None:
    response = client.post("/webhook", json=E03)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == RESPONSE_KEYS
    assert body["language"] == "banglish"
    assert body["duplicate"] is False
    assert body["policy_version"] == 1
    assert body["actions"] == []
    assert isinstance(body["decision_id"], int) and body["decision_id"] >= 1
    assert "10" in body["reply"]


def test_action_shape_and_no_money_moves(client: TestClient) -> None:
    response = client.post("/webhook", json=E01)
    assert response.status_code == 200
    body = response.json()
    assert body["actions"] == [
        {
            "type": "refund_request",
            "order": "ORD-2001",
            "state": "awaiting_photo",
            "reference": 1,
        }
    ]
    assert body["language"] == "banglish" and body["duplicate"] is False


def test_redelivery_returns_stored_reply_and_adds_nothing(client: TestClient, db: Database) -> None:
    first = client.post("/webhook", json=E03).json()
    second = client.post("/webhook", json=E03)
    assert second.status_code == 200
    body = second.json()
    assert body["duplicate"] is True
    assert body["decision_id"] == first["decision_id"]
    assert body["reply"] == first["reply"]
    assert body["actions"] == first["actions"]
    assert counts(db) == (1, 1)
    with db.owner() as conn:
        row = conn.execute("SELECT redeliveries FROM events WHERE event_id = 'e03'").fetchone()
    assert row["redeliveries"] == 1


def test_same_event_id_with_different_text_is_a_logged_conflict(
    client: TestClient, db: Database
) -> None:
    original = client.post("/webhook", json=E03).json()
    changed = {**E03, "text": "something else entirely"}

    response = client.post("/webhook", json=changed)
    assert response.status_code == 409
    assert "different message" in response.json()["detail"]

    assert counts(db) == (1, 2)
    with db.owner() as conn:
        conflict = conn.execute(
            "SELECT outcome, reason, flags, input_text, reply FROM decisions"
            " WHERE event_id = 'e03' ORDER BY decision_id DESC LIMIT 1"
        ).fetchone()
        stored = conn.execute(
            "SELECT text, decision_id, redeliveries FROM events WHERE event_id = 'e03'"
        ).fetchone()
    assert conflict["outcome"] == "conflict" and conflict["reason"] == "event.conflict"
    assert "content_differs" in conflict["flags"]
    assert conflict["input_text"] == "something else entirely"
    assert conflict["reply"] is None
    assert stored["text"] == E03["text"] and stored["decision_id"] == original["decision_id"]
    assert stored["redeliveries"] == 0

    # The original message still answers with its stored decision.
    again = client.post("/webhook", json=E03)
    assert again.status_code == 200
    assert again.json()["decision_id"] == original["decision_id"]
    assert again.json()["duplicate"] is True
    assert counts(db) == (1, 2)


def test_event_id_of_another_customer_at_the_same_brand_is_refused(
    client: TestClient, db: Database
) -> None:
    client.post("/webhook", json=E03)
    intruder = {**E01, "event_id": "e03", "from": "+8801711000001"}
    before = counts(db)

    response = client.post("/webhook", json=intruder)
    assert response.status_code == 409
    body = response.json()
    assert body == {"detail": "This event_id is already in use."}
    assert E03["text"] not in str(body)
    assert counts(db) == before


def test_bad_payloads_are_refused_before_any_work(client: TestClient, db: Database) -> None:
    cases = [
        ({**E03, "tenant": "nike"}, 400),
        ({**E03, "from": "12345"}, 400),
        ({**E03, "seq": 0}, 422),
        ({**E03, "seq": -1}, 422),
        ({**E03, "text": ""}, 422),
        ({**E03, "text": "   "}, 422),
        ({**E03, "text": "x" * 2001}, 422),
        ({k: v for k, v in E03.items() if k != "event_id"}, 422),
        ({k: v for k, v in E03.items() if k != "text"}, 422),
        ({k: v for k, v in E03.items() if k != "from"}, 422),
        ({**E03, "sent_at": "not-a-date"}, 422),
    ]
    for payload, expected in cases:
        response = client.post("/webhook", json=payload)
        assert response.status_code == expected, (payload, response.status_code, response.text)

    assert counts(db) == (0, 0)


def test_unknown_sender_is_refused_without_writing(client: TestClient, db: Database) -> None:
    response = client.post("/webhook", json={**E03, "from": "+14155550100"})
    assert response.status_code == 400
    assert "phone" in response.json()["detail"]
    assert counts(db) == (0, 0)


def test_malformed_json_is_a_422(client: TestClient) -> None:
    response = client.post(
        "/webhook", content=b"{not json", headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422


def test_unknown_brand_error_does_not_echo_internal_names(client: TestClient) -> None:
    response = client.post("/webhook", json={**E03, "tenant": "greenleaf2"})
    assert response.status_code == 400
    assert response.json() == {"detail": "unknown brand"}


def test_events_with_an_extra_field_still_work(client: TestClient) -> None:
    # The channel may add fields later; ignoring them is safer than refusing the message.
    response = client.post("/webhook", json={**E03, "attachments": []})
    assert response.status_code == 200


def test_webhook_errors_use_the_same_exception_type_as_events() -> None:
    error = events.WebhookError(409, "detail", {"X-Test": "1"})
    assert error.status == 409 and error.detail == "detail" and error.headers == {"X-Test": "1"}


def test_with_a_secret_only_signed_messages_are_taken(client, db, monkeypatch) -> None:
    import hashlib
    import hmac
    import json

    from app.config import get_settings

    message = {"tenant": "aurora", "event_id": "sig", "from": "01711000001", "seq": 1}
    body = json.dumps({**message, "text": "আমার অর্ডার কোথায়?"}).encode()

    def send(content: bytes, signature: str | bytes | None) -> int:
        headers: dict = {"Content-Type": "application/json"}
        if signature is not None:
            headers["X-Webhook-Signature"] = signature
        return client.post("/webhook", content=content, headers=headers).status_code

    monkeypatch.setattr(get_settings(), "webhook_secret", "shared")
    good = "sha256=" + hmac.new(b"shared", body, hashlib.sha256).hexdigest()
    wrong_key = "sha256=" + hmac.new(b"other", body, hashlib.sha256).hexdigest()
    for signature in (None, "", "sha256=", wrong_key, b"sha256=\xe9"):
        assert send(body, signature) == 401
    assert send(body.replace(b"01711000001", b"01711000002"), good) == 401
    with db.owner() as conn:
        assert conn.execute("SELECT count(*) AS n FROM events").fetchone()["n"] == 0
    assert send(body, good) == 200

    monkeypatch.setattr(get_settings(), "webhook_secret", "")
    assert send(body, None) == 200  # off by default: the brief's events are not signed
