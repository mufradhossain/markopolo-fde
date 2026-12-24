# Gemini primary text-model check

Generated: 2026-12-24T07:56:11Z
Prompt version: v4
Prompt set: holdout_cases.json
Model: `gemini-4-helium` via Google Gemini API (`generateContent`, v1beta)
Thinking level: minimal | Max output tokens: 2048
Prompts selected: 27 | Calls recorded: 27 (27 ok, 0 failed)
Tokens: prompt 63635 | output 3825 | thoughts 0
Estimated cost: $0.12414 (estimated from Gemini token counts at $1.50/M input and $7.50/M output (the Helium token rate used in eval/stt/run.py); the API does not return billing)

The prompts, system prompt, user prompt, strict response JSON schema and automatic scoring are identical to `eval/text/run.py`. Every call's complete response is saved in `reports/<out>.jsonl` and `reports/<out>.json`.

Note: automatic script metrics are advisory only. Bangla and Banglish quality should be judged by a native speaker in the offline HTML review page.

## Overall metrics

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `gemini` | 27/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 2248 ms | - | - |

## Metrics by model (bn)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `gemini` | 9/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 2353 ms | - | - |

## Metrics by model (banglish)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `gemini` | 9/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 2348 ms | - | - |

## Metrics by model (en)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `gemini` | 9/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 2043 ms | - | - |

## Token use and estimated cost

| Model | Calls | Prompt tokens | Output tokens | Thought tokens | Estimated cost |
|---|---|---|---|---|---|
| `gemini` | 27 | 63635 | 3825 | 0 | $0.12414 |

The Gemini API does not return a billed amount. The estimate applies the Helium token rate $1.50/M input and $7.50/M output, counting thought tokens as output.

## Failed or invalid rows

No failed or invalid rows.

## Sample replies (one per language)

- `bn` (`greenleaf_cod_cancel_before_delivery__bn`): অর্ডারটা এখন আর দরকার নেই বুঝতে পেরেছি। যেহেতু আপনার GL-3021 অর্ডারটি ক্যাশ অন ডেলিভারিতে দেওয়া হয়েছে এবং এখনো ডেলিভারি হয়নি, তাই এটি বাতিল করা যাবে। আমি আপনার অর্ডারটি বাতিলের কাজ এখনই করছি।
- `banglish` (`greenleaf_cod_cancel_before_delivery__banglish`): Thik ache, bujhte perechi apnar ekhon ar order ta dorkar nei. Jehetu GL-3021 cash on delivery order ebong ekhono deliver hoyni, tai eta cancel kora jabe. Ami cancel korar kaj shuru kore dichhi.
- `en` (`greenleaf_cod_cancel_before_delivery__en`): I understand you no longer need your order. Since GL-3021 is a cash on delivery order and has not been delivered yet, we can cancel it for you. I am processing the cancellation now.

