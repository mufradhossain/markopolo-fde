from __future__ import annotations

import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO / "eval" / "text" / "gemini_check.py"

spec = importlib.util.spec_from_file_location("text_gemini_check", SCRIPT_PATH)
assert spec and spec.loader
gemini_check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gemini_check)


def test_gemini_response_schema_conversion():
    schema = gemini_check.to_gemini_response_schema(gemini_check.shared.RESPONSE_SCHEMA)
    assert schema["type"] == "OBJECT"
    assert schema["required"] == list(gemini_check.shared.REQUIRED_KEYS)
    assert schema["properties"]["language"]["type"] == "STRING"
    assert schema["properties"]["language"]["enum"] == ["bn", "banglish", "en"]
    assert "description" in schema["properties"]["language"]
    assert schema["properties"]["needs_photo"]["type"] == "BOOLEAN"
    assert schema["properties"]["reply"]["type"] == "STRING"
    assert "none" not in schema["properties"]["proposed_action"]["enum"]
    assert schema["properties"]["proposed_action"]["enum"][0] == "info"
    assert "additionalProperties" not in schema


def test_build_payload_modes_and_thinking():
    payload = gemini_check.build_payload("sys", "user", "responseJsonSchema", "minimal", 2048)
    config = payload["generationConfig"]
    assert payload["systemInstruction"]["parts"][0]["text"] == "sys"
    assert payload["contents"][0]["parts"][0]["text"] == "user"
    assert config["responseMimeType"] == "application/json"
    assert config["responseJsonSchema"] == gemini_check.shared.RESPONSE_SCHEMA
    assert config["thinkingConfig"] == {"thinkingLevel": "minimal"}

    fallback = gemini_check.build_payload("s", "u", "responseSchema", "", 512)
    assert "responseSchema" in fallback["generationConfig"]
    assert "responseJsonSchema" not in fallback["generationConfig"]
    assert "thinkingConfig" not in fallback["generationConfig"]


def test_extract_content_skips_thought_parts():
    data = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {"text": "private reasoning", "thought": True},
                        {"text": '{"reply": "ok"}'},
                    ]
                }
            }
        ]
    }
    assert gemini_check.extract_content(data) == '{"reply": "ok"}'
    assert gemini_check.extract_content({"candidates": []}) == ""
    assert gemini_check.extract_content({}) == ""


def test_estimate_cost_counts_thoughts_as_output():
    assert gemini_check.estimate_cost({"promptTokenCount": 1_000_000}) == 1.5
    assert (
        gemini_check.estimate_cost(
            {"candidatesTokenCount": 1_000_000, "thoughtsTokenCount": 1_000_000}
        )
        == 15.0
    )
    assert gemini_check.estimate_cost({}) is None
