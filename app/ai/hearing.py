"""Voice notes to text. After this step a voice note is handled exactly like typed text.

So an instruction that is spoken meets the same refusals as one that is typed. What is
different about a voice note is that it can be misheard. A cancellation or an address
change therefore needs a second model, from another company, to hear the same request;
otherwise the customer is asked to confirm it in writing. A misheard question costs one
odd answer, and a refund always goes to a person anyway.

Both models were measured on 70 Bangla recordings: reports/stt-comparison.md.
"""

from __future__ import annotations

import base64
import re
import unicodedata
from collections.abc import Collection
from dataclasses import asdict
from typing import Any

from app.ai import client
from app.config import get_settings
from app.core import intents

GEMINI_ID = "gemini-transcribe-1"
OPENAI_ID = "openai/gpt-4o-mini-transcribe"
GEMINI_INPUT, GEMINI_OUTPUT = 1.25, 7.50  # USD per million tokens
OPENAI_PER_MINUTE = 0.0018
MAX_SECONDS = 120
MAX_BYTES_OF_UNKNOWN_LENGTH = 1024 * 1024
FORMATS = {
    "audio/ogg": "ogg",
    "audio/mpeg": "mp3",
    "audio/wav": "wav",
    "audio/mp4": "m4a",
    "audio/webm": "webm",
}


def _gemini(data: bytes, mime: str, key: str, timeout: float) -> tuple[str, float]:
    audio = {"mimeType": mime, "data": base64.b64encode(data).decode("ascii")}
    answer = client.post_json(
        f"{get_settings().gemini_base_url}/v1beta/models/{GEMINI_ID}:generateContent",
        {
            "contents": [{"role": "user", "parts": [{"inlineData": audio}]}],
            "generationConfig": {
                "temperature": 0.0,
                "audioTranscriptionConfig": {"mode": "VERBATIM"},
            },
        },
        {"x-goog-api-key": key},
        timeout,
    )
    candidates = answer.get("candidates") or []
    if not candidates:
        raise client.ModelError("no_candidate")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    usage = answer.get("usageMetadata") or {}
    cost = (usage.get("promptTokenCount") or 0) * GEMINI_INPUT
    cost += (usage.get("candidatesTokenCount") or 0) * GEMINI_OUTPUT
    return "".join(part.get("text", "") for part in parts), cost / 1_000_000


def _openai(data: bytes, mime: str, key: str, timeout: float) -> tuple[str, float]:
    audio = {"data": base64.b64encode(data).decode("ascii"), "format": FORMATS[mime]}
    answer = client.post_json(
        f"{get_settings().openrouter_base_url}/api/v1/audio/transcriptions",
        {"model": OPENAI_ID, "input_audio": audio},
        {"Authorization": f"Bearer {key}"},
        timeout,
    )
    if not isinstance(answer.get("text"), str):
        raise client.ModelError("no_text")
    cost = (answer.get("usage") or {}).get("cost")
    # Without a billed amount: the measured price, at the bit rate of a voice note.
    return answer["text"], float(cost if cost is not None else len(data) / 180_000 * 0.0018)


PROVIDERS = [
    client.Provider(GEMINI_ID, lambda: get_settings().gemini_api_key, _gemini),
    client.Provider(OPENAI_ID, lambda: get_settings().openrouter_api_key, _openai),
]


def _text(content: str) -> str:
    """The words, or '' when there are none: some models write "..." for a silent note."""
    text = " ".join(unicodedata.normalize("NFC", content).split())
    return text if any(letter.isalpha() for letter in text) else ""


def listen(data: bytes, mime: str, sender: str, providers: list | None = None) -> dict[str, Any]:
    """What was heard. `text` is None when no model could listen, and '' for silence."""
    text, calls = client.first_answer(
        PROVIDERS if providers is None else providers,
        sender,
        (data, mime),
        _text,
        get_settings().voice_timeout_seconds,
    )
    return {
        "text": text,
        "model": next((call.model for call in calls if call.ok), ""),
        "calls": [asdict(call) for call in calls],
        "cost_usd": round(sum(call.cost_usd for call in calls), 8),
    }


def too_long(seconds: float | None, size: int) -> bool:
    if seconds is None:
        return size > MAX_BYTES_OF_UNKNOWN_LENGTH
    return seconds > MAX_SECONDS


def heard_the_same(kind: str, first: str, second: str | None, ids: Collection[str]) -> bool:
    """Did a second model hear the same change asked for? Only the request itself counts."""
    if not second:
        return False
    second = spell_order_ids(second, ids)
    named = set(intents.order_ids(first)), set(intents.order_ids(second))
    if named[1] and named[0] != named[1]:
        return False
    if kind == "cancel":
        # A "no" that only one of them heard is the difference that matters most.
        return (
            intents.words_a_cancel_request(second)
            and "negated_cancel" not in intents.signals_in(second)
            and intents.asks_to_cancel(second) == intents.asks_to_cancel(first)
        )
    given = [re.findall(r"\d+", intents.capture_address(text)) for text in (first, second)]
    return bool(given[0]) and given[0] == given[1]


# ------------------------------------------------------------------ order numbers

_DIGIT_WORDS = {
    "0": "জিরো শূন্য zero",
    "1": "ওয়ান এক one",
    "2": "টু দুই two",
    "3": "থ্রি তিন three",
    "4": "ফোর চার four",
    "5": "ফাইভ পাঁচ five",
    "6": "সিক্স ছয় six",
    "7": "সেভেন সাত seven",
    "8": "এইট আট eight",
    "9": "নাইন নয় nine",
}
_DIGIT = {
    unicodedata.normalize("NFC", word): digit
    for digit, words in _DIGIT_WORDS.items()
    for word in words.split()
}
_DIGIT |= {chr(0x09E6 + n): str(n) for n in range(10)} | {str(n): str(n) for n in range(10)}
_ONE_DIGIT = "|".join(sorted(map(re.escape, _DIGIT), key=len, reverse=True))
# Digits written together, or three to four said one by one. "ORD-2001 2 days" stays 2001.
_NUMBER = rf"(?:[0-9০-৯]{{2,5}}(?![0-9০-৯])|(?:(?:{_ONE_DIGIT})[\s,.\-–]*){{3,4}}(?![0-9০-৯]))"
# "ORD" as people say it, and as models write down what they said.
_ORD = r"(?<![A-Za-z])O\.?[\s\-]*R\.?[\s\-]*D\.?|ও[\s\-]*আর[\s\-]*ডি|অর্ড(?!া)"


def spell_order_ids(text: str, own_ids: Collection[str]) -> str:
    """ "ORD 2001", "ORD2001" and "ও আর ডি টু জিরো জিরো ওয়ান" all become "ORD-2001".

    A number with no letters before it is only taken for an order when it follows the word
    "number" and belongs to one of this customer's own orders.
    """
    text = unicodedata.normalize("NFC", text)

    def digits(spoken: str) -> str:
        return "".join(_DIGIT[part.lower()] for part in re.findall(_ONE_DIGIT, spoken, re.I))

    def with_space(match: re.Match[str], order_id: str) -> str:
        return order_id + (" " if match[0][-1].isspace() else "")

    others = {own.split("-")[0] for own in own_ids} - {"ORD"}
    for prefix, pattern in [("ORD", _ORD), *((p, rf"(?<![A-Za-z]){re.escape(p)}") for p in others)]:
        text = re.sub(
            rf"(?:{pattern})[\s,.:\-–]*({_NUMBER})",
            lambda m, prefix=prefix: with_space(m, f"{prefix}-{digits(m[1])}"),
            text,
            flags=re.IGNORECASE,
        )
    by_number = {own.split("-")[-1]: own for own in own_ids}

    def bare(match: re.Match[str]) -> str:
        own = by_number.get(digits(match[2]))
        return match[1] + with_space(match, own) if own else match[0]

    return re.sub(rf"((?:number|নম্বর|নাম্বার|nombor)[\s,:.]*)({_NUMBER})", bare, text, flags=re.I)
