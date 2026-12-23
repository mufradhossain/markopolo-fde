# Gemini primary text-model check

Generated: 2026-12-23T20:02:22Z
Prompt version: v2
Prompt set: holdout_cases.json
Model: `gemini-4-helium` via Google Gemini API (`generateContent`, v1beta)
Thinking level: minimal | Max output tokens: 2048
Prompts selected: 27 | Calls recorded: 27 (27 ok, 0 failed)
Tokens: prompt 60638 | output 3557 | thoughts 0
Estimated cost: $0.11763 (estimated from Gemini token counts at $1.50/M input and $7.50/M output (the Helium token rate used in eval/stt/run.py); the API does not return billing)

The prompts, system prompt, user prompt, strict response JSON schema and automatic scoring are identical to `eval/text/run.py`. Every call's complete response is saved in `reports/<out>.jsonl` and `reports/<out>.json`.

Note: automatic script metrics are advisory only. Bangla and Banglish quality should be judged by a native speaker in the offline HTML review page.

## Overall metrics

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `gemini` | 27/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 1853 ms | - | - |

## Metrics by model (bn)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `gemini` | 9/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 2021 ms | - | - |

## Metrics by model (banglish)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `gemini` | 9/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 1739 ms | - | - |

## Metrics by model (en)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `gemini` | 9/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 1799 ms | - | - |

## Token use and estimated cost

| Model | Calls | Prompt tokens | Output tokens | Thought tokens | Estimated cost |
|---|---|---|---|---|---|
| `gemini` | 27 | 60638 | 3557 | 0 | $0.11763 |

The Gemini API does not return a billed amount. The estimate applies the Helium token rate $1.50/M input and $7.50/M output, counting thought tokens as output.

## Failed or invalid rows

No failed or invalid rows.

## Sample replies (one per language)

- `bn` (`greenleaf_cod_cancel_before_delivery__bn`): জি, আপনার GL-3021 অর্ডারটি ক্যাশ অন ডেলিভারিতে থাকায় এবং এখনো ডেলিভারি না হওয়ায় এটি বাতিল করা সম্ভব। আমরা আপনার অর্ডারটি বাতিল করার প্রক্রিয়া শুরু করছি।
- `banglish` (`greenleaf_cod_cancel_before_delivery__banglish`): Apnar GL-3021 COD order ti ekhono deliver hoyni, tai amader policy onujayi eta cancel kora hocche.
- `en` (`greenleaf_cod_cancel_before_delivery__en`): Of course! Since GL-3021 is a COD order and has not been delivered yet, I am cancelling it for you now.

