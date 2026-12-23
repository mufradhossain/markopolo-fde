#!/usr/bin/env python3
"""Check the primary Gemini text model on the same prompts as the fallback comparison.

Calls gemini-4-helium through the Gemini API with the same system prompt, user prompt,
strict JSON response schema and automatic scoring as eval/text/run.py. Saves resumable
traced results and writes Markdown, JSON and an offline HTML review page.

    python eval/text/gemini_check.py --dry-run
    python eval/text/gemini_check.py --languages en --limit 2 --out smoke-gemini
    python eval/text/gemini_check.py

Only GEMINI_API_KEY is read from the repository .env file (or the environment).
It is never printed, logged, or written to any report.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import run as shared  # noqa: E402

KEY_NAME = "GEMINI_API_KEY"
MODEL_KEY = "gemini"
MODEL_ID = "gemini-4-helium"
MODEL_CATALOG: dict[str, dict[str, Any]] = {
    MODEL_KEY: {"label": "Gemini Helium", "id": MODEL_ID},
}
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
USER_AGENT = "markopolo-fde-text-eval/0.1"
REQUEST_TIMEOUT_S = 90
RETRY_AFTER = (3, 6, 12, 20, 30)
TRANSIENT_STATUS = (429, 500, 502, 503, 504)
DEFAULT_THINKING = "minimal"
DEFAULT_MAX_OUTPUT_TOKENS = 2048

# The Gemini API does not return a billed cost. Estimate it with the Helium token rate
# already used for the STT comparison ($1.50 input, $7.50 output per 1M tokens), and
# label it clearly as an estimate, never as a billed amount.
PRICE_INPUT_PER_MTOK = 1.50
PRICE_OUTPUT_PER_MTOK = 7.50
COST_NOTE = (
    "estimated from Gemini token counts at $1.50/M input and $7.50/M output "
    "(the Helium token rate used in eval/stt/run.py); the API does not return billing"
)


class CallError(Exception):
    def __init__(self, message: str, http_status: int | None = None):
        super().__init__(message)
        self.http_status = http_status


def load_api_key(path: Path) -> str:
    """Read only GEMINI_API_KEY from an env file. The environment wins."""
    if os.environ.get(KEY_NAME):
        return os.environ[KEY_NAME]
    if not path.exists():
        return ""
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        if name.strip() == KEY_NAME:
            return value.strip().strip('"').strip("'")
    return ""


def to_gemini_response_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Convert the JSON Schema used for OpenRouter into Gemini's responseSchema shape."""
    type_names = {
        "object": "OBJECT",
        "string": "STRING",
        "boolean": "BOOLEAN",
        "integer": "INTEGER",
        "number": "NUMBER",
        "array": "ARRAY",
    }

    def convert(node: dict[str, Any]) -> dict[str, Any]:
        node_type = node.get("type")
        if not isinstance(node_type, str) or node_type.lower() not in type_names:
            raise ValueError(f"unsupported schema type: {node_type!r}")
        converted: dict[str, Any] = {"type": type_names[node_type.lower()]}
        if "enum" in node:
            converted["enum"] = list(node["enum"])
        if "description" in node:
            converted["description"] = node["description"]
        if node_type.lower() == "object":
            converted["properties"] = {
                name: convert(child) for name, child in node.get("properties", {}).items()
            }
            if "required" in node:
                converted["required"] = list(node["required"])
        if node_type.lower() == "array" and "items" in node:
            converted["items"] = convert(node["items"])
        return converted

    return convert(schema)


def build_payload(
    system_prompt: str,
    user_prompt: str,
    structured_mode: str,
    thinking_level: str,
    max_output_tokens: int,
) -> dict[str, Any]:
    config: dict[str, Any] = {
        "temperature": 0.2,
        "maxOutputTokens": max_output_tokens,
        "responseMimeType": "application/json",
    }
    if structured_mode == "responseJsonSchema":
        config["responseJsonSchema"] = shared.RESPONSE_SCHEMA
    elif structured_mode == "responseSchema":
        config["responseSchema"] = to_gemini_response_schema(shared.RESPONSE_SCHEMA)
    else:
        raise ValueError(f"unknown structured mode: {structured_mode}")
    if thinking_level:
        config["thinkingConfig"] = {"thinkingLevel": thinking_level}
    return {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": config,
    }


def post_gemini(payload: dict[str, Any], api_key: str) -> tuple[dict[str, Any], int]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "x-goog-api-key": api_key,
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
    }
    attempts = len(RETRY_AFTER) + 1
    url = GEMINI_URL.format(model=MODEL_ID)
    for attempt in range(attempts):
        try:
            req = urllib.request.Request(url, data=body, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_S) as resp:
                raw = resp.read().decode("utf-8", "replace")
                return json.loads(raw), int(resp.status)
        except urllib.error.HTTPError as err:
            raw_detail = err.read()[:800].decode("utf-8", "replace")
            detail = shared.scrub_secret(raw_detail, api_key)
            if err.code in TRANSIENT_STATUS and attempt < attempts - 1:
                time.sleep(RETRY_AFTER[attempt] + random.random())
                continue
            raise CallError(f"HTTP {err.code}: {detail}", http_status=err.code) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as err:
            detail = shared.scrub_secret(str(err), api_key)
            if attempt < attempts - 1:
                time.sleep(RETRY_AFTER[attempt] + random.random())
                continue
            raise CallError(f"network error: {detail}", http_status=None) from None
        except json.JSONDecodeError as err:
            raise CallError(f"non-JSON HTTP response: {err.msg}", http_status=200) from None
    raise CallError("no answer after retries")


def extract_content(data: dict[str, Any]) -> str:
    """Return only the candidate's answer text, never thought parts."""
    candidates = data.get("candidates") or []
    if not candidates or not isinstance(candidates[0], dict):
        return ""
    content = candidates[0].get("content") or {}
    parts = content.get("parts") or []
    return "".join(
        part.get("text", "") for part in parts if isinstance(part, dict) and not part.get("thought")
    )


def estimate_cost(usage: dict[str, Any]) -> float | None:
    prompt = usage.get("promptTokenCount")
    output = usage.get("candidatesTokenCount") or 0
    thoughts = usage.get("thoughtsTokenCount") or 0
    if prompt is None and not output and not thoughts:
        return None
    cost = (
        float(prompt or 0) * PRICE_INPUT_PER_MTOK
        + (float(output) + float(thoughts)) * PRICE_OUTPUT_PER_MTOK
    ) / 1_000_000
    return round(cost, 8)


def _blanks(case: dict[str, Any]) -> dict[str, Any]:
    return {
        "model": MODEL_KEY,
        "model_id": MODEL_ID,
        "case_id": case["case_id"],
        "scenario": case["scenario"],
        "language": case["language"],
        "prompt_version": shared.PROMPT_VERSION,
        "ok": False,
        "error": None,
        "http_status": None,
        "latency_ms": None,
        "provider": None,
        "response_id": None,
        "response_model": None,
        "finish_reason": None,
        "native_finish_reason": None,
        "cost_usd": None,
        "estimated_cost_usd": None,
        "usage": None,
        "raw_response": None,
        "prompt_tokens": None,
        "completion_tokens": None,
        "thoughts_tokens": None,
        "structured_mode": "responseJsonSchema",
        "thinking_level": None,
        "thinking_omitted": False,
        "reasoning_omitted": False,
        "raw_content": None,
        "parsed": None,
        "json_valid": False,
        "schema_errors": [],
        "field_match": {field: False for field in shared.SCORED_FIELDS},
        "script": shared.script_metrics("", case["language"]),
        "forbidden_hits": [],
        "reply_chars": 0,
        "reply_quality_ok": False,
    }


def call_model(
    case: dict[str, Any],
    policy_text: str,
    api_key: str,
    state: dict[str, Any],
    max_output_tokens: int,
) -> dict[str, Any]:
    """Call Gemini once for a case, with narrow retries for schema/thinking rejections."""
    started = time.perf_counter()
    tried_response_schema = state["structured_mode"] == "responseSchema"
    tried_without_thinking = not state["thinking_level"]

    while True:
        system_prompt, user_prompt = shared.build_prompts(case, policy_text, "json_schema")
        payload = build_payload(
            system_prompt,
            user_prompt,
            state["structured_mode"],
            state["thinking_level"],
            max_output_tokens,
        )
        try:
            data, status = post_gemini(payload, api_key)
        except CallError as err:
            message = str(err)
            low = message.lower()
            if err.http_status == 400 and not tried_response_schema and "responsejsonschema" in low:
                tried_response_schema = True
                state["structured_mode"] = "responseSchema"
                continue
            if (
                err.http_status == 400
                and not tried_without_thinking
                and any(token in low for token in ("thinkingconfig", "thinkinglevel", "thinking"))
            ):
                tried_without_thinking = True
                state["thinking_level"] = ""
                state["thinking_omitted"] = True
                continue
            row = _blanks(case)
            row.update(
                {
                    "error": shared.ascii_safe(shared.scrub_secret(message, api_key), 300),
                    "http_status": err.http_status,
                    "latency_ms": round((time.perf_counter() - started) * 1000),
                    "structured_mode": state["structured_mode"],
                    "thinking_level": state["thinking_level"] or None,
                    "thinking_omitted": state["thinking_omitted"],
                }
            )
            return row

        latency_ms = round((time.perf_counter() - started) * 1000)
        candidates = data.get("candidates") or []
        first_candidate = candidates[0] if candidates and isinstance(candidates[0], dict) else {}
        usage = data.get("usageMetadata") if isinstance(data.get("usageMetadata"), dict) else {}
        raw_content = extract_content(data)
        parsed, json_valid, schema_errors = shared.parse_and_validate(raw_content)
        allowed_ids = shared.allowed_order_ids_for_case(case, policy_text)
        scoring = shared.score_row(parsed, json_valid, case, allowed_ids)
        row = _blanks(case)
        row.update(
            {
                "ok": json_valid,
                "error": shared.ascii_safe(
                    shared.scrub_secret("; ".join(schema_errors), api_key), 300
                )
                or None,
                "http_status": status,
                "latency_ms": latency_ms,
                "provider": "Google Gemini API",
                "response_id": data.get("responseId"),
                "response_model": data.get("modelVersion"),
                "finish_reason": first_candidate.get("finishReason"),
                "estimated_cost_usd": estimate_cost(usage),
                "usage": usage,
                "raw_response": shared.scrub_secret(json.dumps(data, ensure_ascii=False), api_key),
                "prompt_tokens": usage.get("promptTokenCount"),
                "completion_tokens": usage.get("candidatesTokenCount"),
                "thoughts_tokens": usage.get("thoughtsTokenCount"),
                "structured_mode": state["structured_mode"],
                "thinking_level": state["thinking_level"] or None,
                "thinking_omitted": state["thinking_omitted"],
                "raw_content": shared.scrub_secret(raw_content, api_key),
                "parsed": parsed,
                "json_valid": json_valid,
                "schema_errors": schema_errors,
                "field_match": scoring["field_match"],
                "script": scoring["script"],
                "forbidden_hits": scoring["forbidden_hits"],
                "reply_chars": scoring["reply_chars"],
                "reply_quality_ok": scoring["reply_quality_ok"],
            }
        )
        return row


# -------------------------------------------------------------------- reports


def write_markdown_report(
    out_path: Path,
    metadata: dict[str, Any],
    model_keys: list[str],
    results: list[dict[str, Any]],
    languages: list[str],
) -> None:
    ok_rows = [r for r in results if r.get("ok")]
    failed = len(results) - len(ok_rows)
    prompt_total = sum(r.get("prompt_tokens") or 0 for r in results)
    output_total = sum(r.get("completion_tokens") or 0 for r in results)
    thought_total = sum(r.get("thoughts_tokens") or 0 for r in results)
    estimates = [
        r["estimated_cost_usd"]
        for r in results
        if isinstance(r.get("estimated_cost_usd"), (int, float))
    ]
    est_total = sum(estimates)
    lines = [
        "# Gemini primary text-model check",
        "",
        f"Generated: {metadata['generated_at']}",
        f"Prompt version: {metadata.get('prompt_version', '-')}",
        f"Prompt set: {metadata.get('cases_file', shared.CASES_PATH.name)}",
        f"Model: `{MODEL_ID}` via Google Gemini API (`generateContent`, v1beta)",
        f"Thinking level: {metadata.get('thinking_level') or 'omitted'} "
        f"| Max output tokens: {metadata['max_output_tokens']}",
        f"Prompts selected: {metadata['prompt_count']} "
        f"| Calls recorded: {len(results)} ({len(ok_rows)} ok, {failed} failed)",
        f"Tokens: prompt {prompt_total} | output {output_total} | thoughts {thought_total}",
        f"Estimated cost: ${est_total:.5f} ({COST_NOTE})",
        "",
        "The prompts, system prompt, user prompt, strict response JSON schema and "
        "automatic scoring are identical to `eval/text/run.py`. Every call's complete "
        "response is saved in `reports/<out>.jsonl` and `reports/<out>.json`.",
        "",
        "Note: automatic script metrics are advisory only. Bangla and Banglish quality "
        "should be judged by a native speaker in the offline HTML review page.",
        "",
    ]
    lines += shared._metrics_table("Overall metrics", model_keys, results)
    for lang in languages:
        lines += shared._metrics_table(f"Metrics by model ({lang})", model_keys, results, lang)

    lines += [
        "## Token use and estimated cost",
        "",
        "| Model | Calls | Prompt tokens | Output tokens | Thought tokens | Estimated cost |",
        "|---|---|---|---|---|---|",
        f"| `{MODEL_KEY}` | {len(results)} | {prompt_total} | {output_total} "
        f"| {thought_total} | ${est_total:.5f} |",
        "",
        "The Gemini API does not return a billed amount. The estimate applies the Helium "
        f"token rate ${PRICE_INPUT_PER_MTOK:.2f}/M input and "
        f"${PRICE_OUTPUT_PER_MTOK:.2f}/M output, counting thought tokens as output.",
        "",
        "## Failed or invalid rows",
        "",
    ]
    bad_rows = [r for r in results if not r.get("ok") or not r.get("json_valid")]
    if not bad_rows:
        lines.append("No failed or invalid rows.")
    else:
        for row in bad_rows:
            err = shared.ascii_safe(row.get("error") or "invalid JSON/schema", 180)
            lines.append(f"- `{row['model']}` / `{row['case_id']}`: {err}")
    low_quality = [r for r in results if r.get("ok") and not r.get("reply_quality_ok", True)]
    if low_quality:
        lines += ["", "## Low-quality or placeholder replies", ""]
        for row in low_quality:
            reply = str((row.get("parsed") or {}).get("reply", ""))
            lines.append(
                f"- `{row['model']}` / `{row['case_id']}`: {shared.ascii_safe(reply, 80)!r}"
            )
    lines += ["", "## Sample replies (one per language)", ""]
    for lang in languages:
        sample = next(
            (r for r in results if r["language"] == lang and r.get("ok")),
            None,
        )
        if sample is None:
            lines.append(f"- `{lang}`: (no valid reply)")
            continue
        reply_text = " ".join(str((sample.get("parsed") or {}).get("reply", "")).split())
        lines.append(f"- `{lang}` (`{sample['case_id']}`): {reply_text}")
    lines.append("")
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ------------------------------------------------------------------------ CLI


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--languages",
        nargs="*",
        choices=list(shared.LANGUAGES),
        default=[],
        help="subset of languages to run",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="run only the first N prompts (0 means all)",
    )
    parser.add_argument(
        "--cases",
        default=str(shared.CASES_PATH),
        help="path to a scenarios JSON file (default: eval/text/cases.json)",
    )
    parser.add_argument(
        "--out",
        default="text-gemini-comparison",
        help="base name of files written under reports/",
    )
    parser.add_argument(
        "--env-file",
        default=str(shared.REPO / ".env"),
        help="path to .env file containing GEMINI_API_KEY",
    )
    parser.add_argument("--fresh", action="store_true", help="ignore saved checkpoint")
    parser.add_argument(
        "--retry-failed",
        action="store_true",
        help="re-run calls saved with ok=false",
    )
    parser.add_argument(
        "--thinking-level",
        default=DEFAULT_THINKING,
        help="Gemini thinkingLevel (default minimal; empty string omits thinkingConfig)",
    )
    parser.add_argument(
        "--max-output-tokens",
        type=int,
        default=DEFAULT_MAX_OUTPUT_TOKENS,
        help="Gemini maxOutputTokens",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="validate cases.json, print planned run summary, and exit",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    cases_path = Path(args.cases)
    scenarios, policies = shared.load_and_validate_cases(cases_path)
    selected_langs = tuple(args.languages) if args.languages else shared.LANGUAGES
    cases = shared.build_cases(scenarios, selected_langs)
    if args.limit and args.limit > 0:
        cases = cases[: args.limit]

    if args.dry_run:
        print(f"{cases_path.name} valid: {len(scenarios)} scenarios, {len(cases)} prompts")
        print(f"models (1):\n  - {MODEL_KEY}: {MODEL_ID} (Google Gemini API)")
        print(
            f"thinkingLevel: {args.thinking_level or 'omitted'} | "
            f"maxOutputTokens: {args.max_output_tokens}"
        )
        print(f"planned calls: {len(cases)}")
        return

    api_key = load_api_key(Path(args.env_file))
    if not api_key:
        raise SystemExit(f"Missing {KEY_NAME} in environment or {args.env_file}")

    shared.REPORTS.mkdir(exist_ok=True)
    checkpoint_path = shared.REPORTS / f"{args.out}.jsonl"
    log_path = shared.REPORTS / f"{args.out}.log"
    json_path = shared.REPORTS / f"{args.out}.json"
    md_path = shared.REPORTS / f"{args.out}.md"
    html_path = shared.review_html_path(args.out)

    if args.fresh:
        if checkpoint_path.exists():
            checkpoint_path.unlink()
        if log_path.exists():
            log_path.unlink()

    wanted = {(MODEL_KEY, case["case_id"]) for case in cases}
    raw_saved = shared.load_checkpoint(checkpoint_path) if not args.fresh else {}
    saved = {
        key: row
        for key, row in raw_saved.items()
        if key in wanted and (not args.retry_failed or row.get("ok"))
    }
    results_map: dict[tuple[str, str], dict[str, Any]] = dict(saved)
    pending = [case for case in cases if (MODEL_KEY, case["case_id"]) not in saved]
    total = len(saved) + len(pending)

    print(
        f"{len(cases)} prompts, 1 model, {len(pending)} calls to make"
        + (f" ({len(saved)} already saved in {checkpoint_path.name})" if saved else ""),
        flush=True,
    )

    started = time.perf_counter()
    done = len(saved)
    state = {
        "structured_mode": "responseJsonSchema",
        "thinking_level": args.thinking_level,
        "thinking_omitted": False,
    }
    with log_path.open("a", encoding="utf-8") as log_file:
        log_file.write(
            f"# {shared.utc_now_iso()} saved={len(saved)} jobs={len(pending)} model={MODEL_ID}\n"
        )
        log_file.flush()
        for case in pending:
            row = call_model(case, policies[case["brand"]], api_key, state, args.max_output_tokens)
            results_map[(row["model"], row["case_id"])] = row
            done += 1
            elapsed = time.perf_counter() - started
            with checkpoint_path.open("a", encoding="utf-8") as ckpt:
                ckpt.write(json.dumps(row, ensure_ascii=False) + "\n")
            status_word = "ok" if row["ok"] else "FAIL"
            est_str = (
                f"~${row['estimated_cost_usd']:.5f}"
                if isinstance(row.get("estimated_cost_usd"), (int, float))
                else "-"
            )
            if row["ok"] and row.get("parsed"):
                preview = shared.ascii_safe(row["parsed"].get("reply", ""), 60)
            else:
                preview = shared.ascii_safe(row.get("error") or "invalid", 60)
            log_line = (
                f"{done}/{total} {elapsed:.1f}s {row['model']} {row['case_id']} "
                f"{status_word} {row.get('latency_ms') or 0}ms "
                f"{row.get('provider') or '-'} {est_str} {preview}"
            )
            log_file.write(log_line + "\n")
            log_file.flush()
            print(log_line, flush=True)

    ordered_results: list[dict[str, Any]] = []
    for case in cases:
        row = results_map.get((MODEL_KEY, case["case_id"]))
        if row is not None:
            ordered_results.append(row)

    generated_at = shared.utc_now_iso()
    metadata = {
        "generated_at": generated_at,
        "out": args.out,
        "prompt_version": shared.PROMPT_VERSION,
        "cases_file": cases_path.name,
        "model_key": MODEL_KEY,
        "model_id": MODEL_ID,
        "api": "Google Gemini API generateContent v1beta",
        "thinking_level": args.thinking_level or None,
        "max_output_tokens": args.max_output_tokens,
        "prompt_count": len(cases),
        "selected_models": [MODEL_KEY],
        "selected_languages": list(selected_langs),
        "estimated_cost_note": COST_NOTE,
        "estimated_total_cost_usd": round(
            sum(
                r["estimated_cost_usd"]
                for r in ordered_results
                if isinstance(r.get("estimated_cost_usd"), (int, float))
            ),
            6,
        ),
    }
    json_payload = {
        "generated_at": generated_at,
        "metadata": metadata,
        "models": MODEL_CATALOG,
        "cases": cases,
        "results": ordered_results,
    }
    json_path.write_text(json.dumps(json_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    write_markdown_report(md_path, metadata, [MODEL_KEY], ordered_results, list(selected_langs))
    shared.write_review_html(
        html_path,
        args.out,
        generated_at,
        cases,
        policies,
        ordered_results,
        model_order=(MODEL_KEY,),
        models=MODEL_CATALOG,
    )
    print(f"written: {json_path.name}, {md_path.name}, {html_path.name}", flush=True)
    print(
        f"estimated cost (token-rate estimate, not billed): "
        f"${metadata['estimated_total_cost_usd']:.5f}",
        flush=True,
    )


if __name__ == "__main__":
    main()
