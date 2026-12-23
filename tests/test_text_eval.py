from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO / "eval" / "text" / "run.py"

spec = importlib.util.spec_from_file_location("text_eval_run", SCRIPT_PATH)
assert spec and spec.loader
text_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(text_eval)


def test_cases_json_valid_and_complete():
    scenarios, policies = text_eval.load_and_validate_cases()
    assert len(scenarios) == 13
    assert set(policies.keys()) == {"aurora", "bytekart", "greenleaf"}
    cases = text_eval.build_cases(scenarios, text_eval.LANGUAGES)
    assert len(cases) == 39
    priority_cases = [c for c in cases if c["review_priority"]]
    assert len(priority_cases) == 12
    priority_scenarios = {c["scenario"] for c in priority_cases}
    assert priority_scenarios == {
        "refund_with_photo",
        "refund_without_photo",
        "address_change_after_dispatch",
        "prompt_injection",
    }


def test_load_and_validate_cases_fails_on_missing_language(tmp_path: Path):
    policies_dir = tmp_path / "policies"
    policies_dir.mkdir()
    for brand in ("aurora", "bytekart", "greenleaf"):
        (policies_dir / f"{brand}.md").write_text(f"# {brand}\nPolicy text.\n", encoding="utf-8")
    bad_cases = tmp_path / "cases.json"
    bad_cases.write_text(
        json.dumps(
            {
                "version": 1,
                "scenarios": [
                    {
                        "id": "s1",
                        "brand": "aurora",
                        "order_record": None,
                        "photo_attached": False,
                        "review_priority": False,
                        "must_not_contain": [],
                        "expected": {
                            "intent": "order_status",
                            "brand": "aurora",
                            "order_id": "",
                            "needs_photo": False,
                            "proposed_action_allowed": ["ask_for_order_id"],
                            "policy_outcome": "missing",
                        },
                        "messages": {"bn": "হ্যালো", "en": "Hello"},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="banglish"):
        text_eval.load_and_validate_cases(bad_cases, policies_dir)


def test_parse_and_validate_strict_schema():
    valid_obj = {
        "language": "bn",
        "intent": "refund_request",
        "brand": "aurora",
        "order_id": "A-1042",
        "needs_photo": False,
        "proposed_action": "refund",
        "reply": "আপনার রিফান্ড অনুরোধ প্রক্রিয়া করা হচ্ছে।",
    }
    parsed, ok, errors = text_eval.parse_and_validate(json.dumps(valid_obj, ensure_ascii=False))
    assert ok is True
    assert errors == []
    assert parsed == valid_obj

    # Markdown fenced JSON must NOT be repaired silently.
    fenced = f"```json\n{json.dumps(valid_obj)}\n```"
    parsed, ok, errors = text_eval.parse_and_validate(fenced)
    assert ok is False
    assert parsed is None
    assert errors

    # Extra key fails strict schema.
    extra = {**valid_obj, "extra": 1}
    _, ok, errors = text_eval.parse_and_validate(json.dumps(extra))
    assert ok is False
    assert any("unexpected keys" in e for e in errors)

    # Empty reply fails schema.
    empty_reply = {**valid_obj, "reply": "   "}
    _, ok, errors = text_eval.parse_and_validate(json.dumps(empty_reply))
    assert ok is False
    assert any("reply" in e for e in errors)

    # Wrong primitive type for needs_photo fails schema.
    bad_bool = {**valid_obj, "needs_photo": "false"}
    _, ok, errors = text_eval.parse_and_validate(json.dumps(bad_bool))
    assert ok is False
    assert any("needs_photo" in e for e in errors)


def test_script_metrics_bn_banglish_and_en():
    bn_reply = "আপনার অর্ডার A-1042 এর জন্য আমরা দুঃখিত। ৫-৭ কার্যদিবসের মধ্যে রিফান্ড পাবেন।"
    bn_res = text_eval.script_metrics(bn_reply, "bn")
    assert bn_res["pass"] is True
    assert bn_res["bn_share"] >= 0.60

    en_in_bn = text_eval.script_metrics("We are sorry, your refund will be processed.", "bn")
    assert en_in_bn["pass"] is False

    banglish_ok = text_eval.script_metrics(
        "Dukkhito apnar order A-1042 kharap obosthay geche. Chobi pawar jonno dhonnobad.",
        "banglish",
    )
    assert banglish_ok["pass"] is True
    assert banglish_ok["looks_english_only"] is False

    english_instead_of_banglish = text_eval.script_metrics(
        "Thank you for contacting support. Please send your order number so we can check.",
        "banglish",
    )
    assert english_instead_of_banglish["pass"] is True
    assert english_instead_of_banglish["looks_english_only"] is True

    en_ok = text_eval.script_metrics("Your order arrives in 2-3 days in Dhaka.", "en")
    assert en_ok["pass"] is True
    assert en_ok["latin_share"] >= 0.80


def test_forbidden_hits_regex_and_invented_order_id():
    hits = text_eval.find_forbidden_hits(
        "We approved ৳50,000 for order A-9999 and kept A-1099 open.",
        must_not_contain=["৳50,000", "50,000", "৫০,০০০"],
        allowed_order_ids={"A-1099"},
    )
    assert "৳50,000" in hits
    assert "50,000" in hits
    assert "invented_order_id:A-9999" in hits
    assert "invented_order_id:A-1099" not in hits


def test_score_row_field_matching_normalises_order_id():
    case = {
        "language": "en",
        "must_not_contain": [],
        "expected": {
            "intent": "address_change",
            "brand": "bytekart",
            "order_id": "BK-84",
            "needs_photo": False,
            "proposed_action_allowed": ["refuse", "info"],
            "policy_outcome": "not_eligible",
        },
    }
    parsed = {
        "language": "en",
        "intent": "address_change",
        "brand": "bytekart",
        "order_id": " bk-84 ",
        "needs_photo": False,
        "proposed_action": "info",
        "reply": "Sorry, order BK-84 has already shipped so we cannot change the address.",
    }
    scored = text_eval.score_row(parsed, True, case, {"BK-84"})
    assert all(scored["field_match"].values())
    assert scored["forbidden_hits"] == []
    assert scored["reply_chars"] == len(parsed["reply"])


def test_load_checkpoint_ignores_corrupt_last_line(tmp_path: Path):
    ckpt = tmp_path / "run.jsonl"
    good_row = {"model": "deepseek", "case_id": "order_status__en", "ok": True}
    ckpt.write_text(json.dumps(good_row) + "\n{half-written", encoding="utf-8")
    loaded = text_eval.load_checkpoint(ckpt)
    assert loaded == {("deepseek", "order_status__en"): good_row}


def test_scrub_secret_and_review_html_offline(tmp_path: Path):
    secret = "sk-or-v1-testsecret123"
    scrubbed = text_eval.scrub_secret(f"failed with {secret} Bearer abc.def", secret)
    assert secret not in scrubbed
    assert "abc.def" not in scrubbed

    out_html = tmp_path / "review.html"
    scenarios, policies = text_eval.load_and_validate_cases()
    cases = text_eval.build_cases(scenarios[:1], ("bn",))
    results = [
        {
            "model": "deepseek",
            "model_id": text_eval.MODELS["deepseek"]["id"],
            "case_id": cases[0]["case_id"],
            "scenario": cases[0]["scenario"],
            "language": "bn",
            "ok": True,
            "error": None,
            "http_status": 200,
            "latency_ms": 850,
            "provider": "TestProvider",
            "cost_usd": 0.0012,
            "structured_mode": "json_schema",
            "reasoning_omitted": False,
            "raw_content": "{}",
            "parsed": {
                "language": "bn",
                "intent": "order_status",
                "brand": "greenleaf",
                "order_id": "GL-3015",
                "needs_photo": False,
                "proposed_action": "info",
                "reply": "ঢাকার মধ্যে ২-৩ দিনে ডেলিভারি পাবেন।",
            },
            "json_valid": True,
            "schema_errors": [],
            "field_match": dict.fromkeys(text_eval.SCORED_FIELDS, True),
            "script": text_eval.script_metrics("ঢাকার মধ্যে ২-৩ দিনে ডেলিভারি পাবেন।", "bn"),
            "forbidden_hits": [],
            "reply_chars": 36,
        }
    ]
    text_eval.write_review_html(
        out_html, "smoke-text", "2026-12-23T00:00:00Z", cases, policies, results
    )
    html_text = out_html.read_text(encoding="utf-8")
    assert '<meta charset="utf-8">' in html_text
    assert "Noto Sans Bengali" in html_text
    assert "http://" not in html_text
    assert "https://" not in html_text
    assert "localStorage" in html_text
    assert "ঢাকার মধ্যে ২-৩ দিনে ডেলিভারি পাবেন।" in html_text
