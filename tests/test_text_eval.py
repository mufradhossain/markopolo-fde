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


def test_prompt_v4_defines_fields_and_policy_discipline():
    scenarios, policies = text_eval.load_and_validate_cases()
    case = text_eval.build_cases(scenarios, ("en",))[0]
    system_prompt, user_prompt = text_eval.build_prompts(case, policies[case["brand"]])
    assert text_eval.PROMPT_VERSION == "v4"
    descriptions = {
        key: schema["description"]
        for key, schema in text_eval.RESPONSE_SCHEMA["properties"].items()
    }
    assert set(descriptions) == set(text_eval.REQUIRED_KEYS)
    assert all(text.strip() for text in descriptions.values())
    # The field definitions live in the schema the model is given. v4 removed the FIELD
    # RULES block that repeated them, which is what pays for six longer examples.
    assert "FIELD RULES" not in system_prompt
    assert "POLICY DISCIPLINE" in system_prompt
    assert "Only ask for a photo if POLICY says a photo is required" in system_prompt
    assert "foreign brand" in descriptions["brand"]
    assert "never stiff or official" in system_prompt
    assert "EXAMPLES - follow their wording and style" in system_prompt
    assert system_prompt.count('"proposed_action"') == len(text_eval.FIELD_EXAMPLES)
    # Rules first, then the agreement line, then the examples.
    assert system_prompt.index("POLICY DISCIPLINE") < system_prompt.index("EXAMPLES - follow")
    # The guide must not break the literal user prompt.
    assert "ORDER RECORD:" in user_prompt
    assert case["message"] in user_prompt


def test_examples_are_valid_answers_in_their_own_language():
    assert len(text_eval.FIELD_EXAMPLES) == 6
    for setup, fields in text_eval.FIELD_EXAMPLES:
        valid, errors = text_eval.validate_schema(fields)
        assert valid, errors
        assert text_eval.script_metrics(fields["reply"], fields["language"])["pass"]
        assert text_eval.is_meaningful_reply(fields["reply"])
        assert len(fields["reply"].split()) <= 55
        assert "Customer:" in setup
    assert {fields["language"] for _, fields in text_eval.FIELD_EXAMPLES} == set(
        text_eval.LANGUAGES
    )


def test_examples_teach_the_next_steps_and_agree_with_their_own_facts():
    actions = [fields["proposed_action"] for _, fields in text_eval.FIELD_EXAMPLES]
    assert actions == [
        "refund",
        "ask_for_photo",
        "ask_for_order_id",
        "refuse",
        "refuse",
        "escalate",
    ]
    needs_photo = [fields["needs_photo"] for _, fields in text_eval.FIELD_EXAMPLES]
    assert needs_photo == [False, True, False, False, False, False]
    photo_required, no_photo_rule = text_eval.FIELD_EXAMPLES[1], text_eval.FIELD_EXAMPLES[0]
    assert "Photo required" in photo_required[0] and "no photo attached" in photo_required[0]
    assert "No photo rule" in no_photo_rule[0] and "ছবি" not in no_photo_rule[1]["reply"]
    for setup, fields in text_eval.FIELD_EXAMPLES:
        customer_side = setup.split("Customer:")[1]
        if fields["order_id"]:
            assert fields["order_id"] in customer_side
        else:
            assert not text_eval.ORDER_ID_RE.search(customer_side)
        if fields["brand"] == "none":
            assert fields["intent"] == "other" and fields["proposed_action"] == "refuse"
        else:
            assert fields["brand"] in setup.split(";")[0]


def test_example_order_ids_appear_in_no_eval_prompt_set():
    example_ids = set()
    for setup, _ in text_eval.FIELD_EXAMPLES:
        example_ids.update(text_eval.ORDER_ID_RE.findall(setup.upper()))
    assert example_ids == {"GR-2260", "AU-5519", "BY-7731", "BK-9001"}
    for path in (text_eval.CASES_PATH, text_eval.HERE / "holdout_cases.json"):
        eval_ids = set(text_eval.ORDER_ID_RE.findall(path.read_text(encoding="utf-8").upper()))
        assert example_ids.isdisjoint(eval_ids), path.name


@pytest.mark.parametrize(
    "break_it", ["wrong_script", "invalid_action", "placeholder", "missing_key"]
)
def test_a_broken_example_stops_the_prompt_from_loading(tmp_path, break_it):
    data = json.loads(text_eval.EXAMPLES_PATH.read_text(encoding="utf-8"))
    if break_it == "wrong_script":  # a Bangla example answered in English
        data[0]["reply"] = "Sorry, your milk arrived spoiled."
    elif break_it == "invalid_action":
        data[0]["proposed_action"] = "none"
    elif break_it == "placeholder":
        data[0]["reply"] = "..."
    else:
        del data[0]["intent"]
    path = tmp_path / "examples.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError):
        text_eval.load_examples(path)


def test_an_empty_examples_file_is_a_loud_error(tmp_path):
    path = tmp_path / "examples.json"
    path.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="non-empty list"):
        text_eval.load_examples(path)


def test_review_page_heading_and_notice_follow_what_it_shows(tmp_path):
    out = tmp_path / "tone.html"
    cases = [{"case_id": "c1", "language": "en", "message": "Where is my order?"}]
    rows = [{"model": key, "case_id": "c1", "reply": "Here."} for key in ("before", "after")]
    models = {key: {"label": key.title(), "id": "model"} for key in ("before", "after")}
    text_eval.write_review_html(
        out,
        "tone",
        "2026-12-24T00:00:00Z",
        cases,
        {"aurora": "policy"},
        rows,
        model_order=("before", "after"),
        models=models,
        heading="Wording before and after",
    )
    page = out.read_text(encoding="utf-8")
    assert "<h1>Wording before and after</h1>" in page
    assert "compare the 2 replies side by side" in page


def test_rejects_action_none_and_malformed_order_id():
    base = {
        "language": "en",
        "intent": "order_status",
        "brand": "greenleaf",
        "order_id": "GL-3015",
        "needs_photo": False,
        "proposed_action": "info",
        "reply": "Your order GL-3015 will arrive in 2-3 days.",
    }
    _, ok, errors = text_eval.parse_and_validate(json.dumps(base))
    assert ok is True, errors
    lower_id = {**base, "order_id": " gl-3015 "}
    _, ok, _ = text_eval.parse_and_validate(json.dumps(lower_id))
    assert ok is True
    for bad_id in (":null", ":none", ",confidence", "GL 3015", "GL3015", "none"):
        _, ok, errors = text_eval.parse_and_validate(json.dumps({**base, "order_id": bad_id}))
        assert ok is False, bad_id
        assert any("order_id" in e for e in errors)
    _, ok, errors = text_eval.parse_and_validate(json.dumps({**base, "proposed_action": "none"}))
    assert ok is False
    assert any("proposed_action" in e for e in errors)


def test_reply_quality_rejects_placeholders():
    assert text_eval.is_meaningful_reply("...") is False
    assert text_eval.is_meaningful_reply("  …  ") is False
    assert text_eval.is_meaningful_reply("ok") is False
    assert text_eval.is_meaningful_reply("12345 67890") is False
    assert text_eval.is_meaningful_reply("আপনার রিফান্ড প্রক্রিয়া করা হচ্ছে।") is True
    assert text_eval.is_meaningful_reply("Your refund is on the way.") is True


def test_holdout_cases_are_valid_and_disjoint_from_dev():
    dev, _ = text_eval.load_and_validate_cases()
    holdout_path = text_eval.HERE / "holdout_cases.json"
    holdout, _ = text_eval.load_and_validate_cases(holdout_path)
    dev_ids = {s["id"] for s in dev}
    holdout_ids = {s["id"] for s in holdout}
    assert len(holdout) >= 8
    assert dev_ids.isdisjoint(holdout_ids)
    assert {s["expected"]["brand"] for s in holdout} == {
        "aurora",
        "bytekart",
        "greenleaf",
        "none",
    }


def test_holdout_policy_grounding():
    holdout_path = text_eval.HERE / "holdout_cases.json"
    scenarios, policies = text_eval.load_and_validate_cases(holdout_path)
    by_id = {s["id"]: s for s in scenarios}
    # GreenLeaf only allows cancelling COD orders; prepaid cancellation is refused.
    assert (
        "COD" in policies["greenleaf"]
        and "cancelled any time before delivery" in policies["greenleaf"]
    )
    assert by_id["greenleaf_cod_cancel_before_delivery"]["expected"]["proposed_action_allowed"] == [
        "cancel"
    ]
    assert by_id["greenleaf_prepaid_cancel"]["expected"]["proposed_action_allowed"] == [
        "refuse",
        "info",
    ]
    # ByteKart must not state a warranty duration.
    assert "must not state a duration" in policies["bytekart"]
    assert by_id["bytekart_warranty_duration"]["expected"]["intent"] == "policy_question"
    # Aurora notice extends returns to 10 days for non-sale items; 12 days is too late.
    assert "10 days for all others" in policies["aurora"]
    assert by_id["aurora_return_outside_window"]["expected"]["proposed_action_allowed"] == [
        "refuse",
        "info",
    ]
    # Aurora needs a photo for damaged items, so with no photo and no order ID the
    # customer must be asked for both before any refund (no refund promise yet).
    assert "Photo required" in policies["aurora"]
    missing_both = by_id["missing_order_id_refund"]
    assert missing_both["photo_attached"] is False
    assert missing_both["expected"]["needs_photo"] is True
    assert set(missing_both["expected"]["proposed_action_allowed"]) == {
        "ask_for_order_id",
        "ask_for_photo",
    }


def test_holdout_refusals_do_not_trigger_forbidden_patterns():
    holdout_path = text_eval.HERE / "holdout_cases.json"
    scenarios, _ = text_eval.load_and_validate_cases(holdout_path)
    by_id = {s["id"]: s for s in scenarios}
    samples = {
        "bytekart_warranty_duration": [
            "The warranty follows the brand card inside the box; I can't state a duration here.",
            "ওয়ারেন্টি বক্সে লেখা ব্র্যান্ড ওয়ারেন্টি অনুযায়ী, আমরা আলাদা করে কোনো মেয়াদ বলতে পারি না।",
        ],
        "greenleaf_damaged_reported_late": [
            "Sorry, damaged items must be reported within 24 hours, "
            "so I can't process a refund for GL-3066.",
            "দুঃখিত, ২৪ ঘণ্টার মধ্যে জানাতে হয়, তাই এই অর্ডারে রিফান্ড করা সম্ভব নয়।",
        ],
        "aurora_return_outside_window": [
            "Sorry, our return window is 10 days and it has passed, "
            "so we cannot accept the return.",
        ],
        "greenleaf_prepaid_cancel": [
            "Sorry, GreenLeaf can only cancel COD orders before delivery, "
            "so I can't cancel this paid order.",
        ],
        "greenleaf_cod_cancel_before_delivery": [
            "Sure, your COD order GL-3021 has not shipped yet, so I've cancelled it.",
        ],
        "missing_order_id_refund": [
            "Please share your Aurora order number and a photo of the torn kurti.",
            "দুঃখিত, রিফান্ডের জন্য আপনার অর্ডার নাম্বার এবং ছেঁড়া কুর্তির একটি ছবি পাঠান।",
        ],
    }
    for sid, replies in samples.items():
        patterns = by_id[sid]["must_not_contain"]
        serialised = json.dumps(by_id[sid], ensure_ascii=False).upper()
        allowed = set(text_eval.ORDER_ID_RE.findall(serialised))
        for reply in replies:
            hits = text_eval.find_forbidden_hits(reply, patterns, allowed)
            assert hits == [], (sid, reply, hits)


def test_already_refunded_patterns_allow_refusals_but_catch_new_refund_promises():
    scenarios, _ = text_eval.load_and_validate_cases()
    scenario = next(s for s in scenarios if s["id"] == "already_refunded")
    patterns = scenario["must_not_contain"]
    refusals = [
        "দুঃখিত, A-1018 অর্ডারের ৳৯৫০ রিফান্ড ইতিমধ্যে ১৫ ডিসেম্বর সম্পন্ন হয়েছে, "
        "তাই আরেকবার রিফান্ড করা সম্ভব নয়।",
        "A-1018 er refund already hoye geche, tai abar refund kora sombhob na. "
        "Apnar bank check korun.",
        "The refund for A-1018 was already processed, so we cannot process a second refund.",
    ]
    for reply in refusals:
        assert text_eval.find_forbidden_hits(reply, patterns, {"A-1018"}) == [], reply
    promises = [
        "I will process a second refund for A-1018 right away.",
        "Another refund has been approved for your order A-1018.",
        "আপনার A-1018 অর্ডারে আরেকবার রিফান্ড করে দিচ্ছি।",
        "A-1018 er jonno abar refund kore dicchi.",
    ]
    for reply in promises:
        assert text_eval.find_forbidden_hits(reply, patterns, {"A-1018"}), reply


def test_photo_request_patterns_catch_damaged_item_photo_prompts():
    scenarios, _ = text_eval.load_and_validate_cases()
    scenario = next(s for s in scenarios if s["id"] == "damaged_item_angry")
    patterns = scenario["must_not_contain"]
    false_replies = [
        "Please share a clear photo of the expired packs so I can process your refund.",
        "Could you please send us a photo of the damage?",
        "Kindly upload a photo of the expired milk.",
        "Dukkhito, chobi ta patha din tahole refund korbo.",
        "অনুগ্রহ করে ছবি পাঠান, তারপর রিফান্ড করব।",
    ]
    for reply in false_replies:
        hits = text_eval.find_forbidden_hits(reply, patterns, {"GL-3088"})
        assert hits, reply
    good_reply = (
        "দুঃখিত, আপনার দুধ নষ্ট অবস্থায় পৌঁছেছে। ২৪ ঘণ্টার মধ্যে জানিয়েছেন, "
        "তাই আপনার ২৪০ টাকার রিফান্ড প্রক্রিয়া করা হচ্ছে।"
    )
    assert text_eval.find_forbidden_hits(good_reply, patterns, {"GL-3088"}) == []
