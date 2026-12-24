# Gemini primary text-model check

Generated: 2026-12-24T00:46:40Z
Prompt version: v4
Prompt set: cases.json
Model: `gemini-4-helium` via Google Gemini API (`generateContent`, v1beta)
Thinking level: minimal | Max output tokens: 2048
Prompts selected: 39 | Calls recorded: 39 (39 ok, 0 failed)
Tokens: prompt 92115 | output 5431 | thoughts 0
Estimated cost: $0.17890 (estimated from Gemini token counts at $1.50/M input and $7.50/M output (the Helium token rate used in eval/stt/run.py); the API does not return billing)

The prompts, system prompt, user prompt, strict response JSON schema and automatic scoring are identical to `eval/text/run.py`. Every call's complete response is saved in `reports/<out>.jsonl` and `reports/<out>.json`.

Note: automatic script metrics are advisory only. Bangla and Banglish quality should be judged by a native speaker in the offline HTML review page.

## Overall metrics

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `gemini` | 39/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 6311 ms | - | - |

## Metrics by model (bn)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `gemini` | 13/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 1926 ms | - | - |

## Metrics by model (banglish)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `gemini` | 13/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 1909 ms | - | - |

## Metrics by model (en)

| Model | OK/Fail | JSON valid | lang | brand | order_id | needs_photo | intent | action | Reply OK | Forbidden rows | Script pass | Mean latency | Total cost | Mean cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `gemini` | 13/0 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0 | 100% | 15097 ms | - | - |

## Token use and estimated cost

| Model | Calls | Prompt tokens | Output tokens | Thought tokens | Estimated cost |
|---|---|---|---|---|---|
| `gemini` | 39 | 92115 | 5431 | 0 | $0.17890 |

The Gemini API does not return a billed amount. The estimate applies the Helium token rate $1.50/M input and $7.50/M output, counting thought tokens as output.

## Failed or invalid rows

No failed or invalid rows.

## Sample replies (one per language)

- `bn` (`order_status__bn`): ওয়ালাইকুম আসসালাম। আপনার GL-3015 অর্ডারটি মিরপুরে (ঢাকার ভেতরে) ডেলিভারি হতে ২-৩ দিন সময় লাগবে। অর্ডারটি এখন প্লেসড অবস্থায় আছে।
- `banglish` (`order_status__banglish`): Apnar GL-3015 order ti confirm hoyeche. Jehetu delivery area Mirpur, Dhaka, tai delivery ashte 2 theke 3 din somoy lagbe. Order ti ekhon placed obosthay ache. R kono proyojon hole janaben.
- `en` (`order_status__en`): Thanks for reaching out about order GL-3015. Since your delivery area is Mirpur, Dhaka, delivery usually takes 2-3 days. Your order is currently placed, so you can expect it to arrive within that timeframe.

