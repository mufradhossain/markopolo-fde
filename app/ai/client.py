"""Two providers behind one function. Each call has a hard limit and is tried once.

A message holds its conversation's lease while a model answers, so there is no retry
loop here: a provider that is slow or down is left for the next one, and the rules
answer when both fail. Three failures in a row rest a provider for half a minute, so an
outage costs the first customers a few seconds and everybody after them nothing.

The keys are read from the settings and appear in no message, log line or record.
"""

from __future__ import annotations

import base64
import json
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field
from typing import Any

from app.ai import prompt
from app.ai.budget import UNSEEN_CALL_USD, budget
from app.config import get_settings

GEMINI_ID = "gemini-4-helium"
MUSE_ID = "meta/muse-ember-1.1"
GEMINI_PATH = f"/v1beta/models/{GEMINI_ID}:generateContent"
OPENROUTER_PATH = "/api/v1/chat/completions"
# USD per million tokens. Gemini returns no billed amount, so its cost is an estimate.
GEMINI_INPUT, GEMINI_OUTPUT = 1.50, 7.50
FAILURES_TO_REST, REST_SECONDS = 3, 30.0

_POOL = ThreadPoolExecutor(max_workers=64, thread_name_prefix="model")


class ModelError(Exception):
    """A short code: timeout, http_503, network, invalid_json, invalid_schema."""


@dataclass
class Call:
    """One attempt, for the audit."""

    model: str
    ok: bool = False
    error: str = ""
    latency_ms: int = 0
    cost_usd: float = 0.0


@dataclass
class Provider:
    model: str
    key: Callable[[], str]
    # (system, user, key, seconds, and for a photo: image, schema) -> (content, cost)
    send: Callable[..., tuple[str, float]]
    failures: int = 0
    rest_until: float = 0.0
    lock: threading.Lock = field(default_factory=threading.Lock)

    def resting(self) -> bool:
        return time.monotonic() < self.rest_until

    def record(self, ok: bool) -> None:
        with self.lock:
            self.failures = 0 if ok else self.failures + 1
            if self.failures >= FAILURES_TO_REST:
                self.rest_until = time.monotonic() + REST_SECONDS
                self.failures = 0


def post_json(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: float) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "support-service/0.1"} | headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        raise ModelError(f"http_{error.code}") from None
    except TimeoutError:
        raise ModelError("timeout") from None
    except OSError:
        raise ModelError("network") from None
    except ValueError:
        raise ModelError("invalid_json") from None


def _gemini(
    system: str,
    user: str,
    key: str,
    timeout: float,
    image: tuple[str, bytes] | None = None,
    schema: dict[str, Any] = prompt.RESPONSE_SCHEMA,
) -> tuple[str, float]:
    parts: list[dict[str, Any]] = [{"text": user}]
    if image:
        encoded = base64.b64encode(image[1]).decode("ascii")
        parts.append({"inlineData": {"mimeType": image[0], "data": encoded}})
    data = post_json(
        get_settings().gemini_base_url + GEMINI_PATH,
        {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {
                "temperature": 0.2,
                "maxOutputTokens": 2048,
                "responseMimeType": "application/json",
                "responseJsonSchema": schema,
                "thinkingConfig": {"thinkingLevel": "minimal"},
            },
        },
        {"x-goog-api-key": key},
        timeout,
    )
    answered = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
    usage = data.get("usageMetadata") or {}
    output = (usage.get("candidatesTokenCount") or 0) + (usage.get("thoughtsTokenCount") or 0)
    cost = (usage.get("promptTokenCount") or 0) * GEMINI_INPUT + output * GEMINI_OUTPUT
    return "".join(p.get("text", "") for p in answered if not p.get("thought")), cost / 1_000_000


def _muse(
    system: str,
    user: str,
    key: str,
    timeout: float,
    image: tuple[str, bytes] | None = None,
    schema: dict[str, Any] = prompt.RESPONSE_SCHEMA,
) -> tuple[str, float]:
    content: str | list[dict[str, Any]] = user
    if image:
        link = f"data:{image[0]};base64,{base64.b64encode(image[1]).decode('ascii')}"
        content = [
            {"type": "text", "text": user},
            {"type": "image_url", "image_url": {"url": link}},
        ]
    data = post_json(
        get_settings().openrouter_base_url + OPENROUTER_PATH,
        {
            "model": MUSE_ID,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": content},
            ],
            "temperature": 0.2,
            "max_tokens": 2400,
            "reasoning": {"effort": "low"},
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "support_reply",
                    "strict": True,
                    "schema": schema,
                },
            },
            "provider": {"only": ["Meta"], "require_parameters": True, "data_collection": "deny"},
            "usage": {"include": True},
        },
        {"Authorization": f"Bearer {key}"},
        timeout,
    )
    message = (data.get("choices") or [{}])[0].get("message") or {}
    return message.get("content") or "", float((data.get("usage") or {}).get("cost") or 0)


PROVIDERS = [
    Provider(GEMINI_ID, lambda: get_settings().gemini_api_key, _gemini),
    Provider(MUSE_ID, lambda: get_settings().openrouter_api_key, _muse),
]


def first_answer(
    providers: list[Provider],
    sender: str,
    question: tuple,
    read: Callable[[str], Any],
    limit: float,
    **extra: Any,
) -> tuple[Any, list[Call]]:
    """The first provider's answer that `read` accepts, and every attempt made.

    The answer is None when no provider gave one. `read` raises ModelError to refuse.
    """
    calls: list[Call] = []
    if not any(provider.key() for provider in providers):
        return None, calls
    if reason := budget.refusal(sender):
        return None, [Call("none", error=reason)]
    for provider in providers:
        key = provider.key()
        if not key:
            continue
        call = Call(provider.model)
        calls.append(call)
        if provider.resting():
            call.error = "resting"
            continue
        started, answer = time.monotonic(), None
        try:
            # The socket timeout restarts with every byte; the future's does not.
            job = _POOL.submit(provider.send, *question, key, limit, **extra)
            content, call.cost_usd = job.result(timeout=limit)
            answer = read(content)
            call.ok = True
        except FutureTimeout:
            job.cancel()
            call.error = "timeout"
            call.cost_usd = UNSEEN_CALL_USD
        except ModelError as error:
            call.error = str(error)
        except Exception as error:  # a surprise in a provider's answer is that provider's failure
            call.error = type(error).__name__
        call.latency_ms = round((time.monotonic() - started) * 1000)
        provider.record(call.ok)
        budget.spend(call.cost_usd)
        if call.ok:
            return answer, calls
    return None, calls


def ask(
    system: str,
    user: str,
    sender: str = "",
    *,
    valid: Callable[[Any], bool] = lambda answer: prompt.validate_schema(answer)[0],
    **photo: Any,  # image and schema, when there is a photo to look at
) -> tuple[dict[str, Any] | None, list[Call]]:
    """The first valid JSON answer to a prompt, and every attempt made."""

    def read(content: str) -> dict[str, Any]:
        try:
            answer = json.loads(content)
        except ValueError:
            raise ModelError("invalid_json") from None
        if not valid(answer):
            raise ModelError("invalid_schema")
        return answer

    limit = get_settings().model_timeout_seconds
    return first_answer(PROVIDERS, sender, (system, user), read, limit, **photo)
